"""Hourly long-term-statistics backfill for the demo entities.

A fresh ``Simulator`` is run forward over the past ``BACKFILL_HOURS`` with a
deterministic random seed. We import two flavours of statistics:

* **Sum-style** for every monotonic energy counter (``state_class=
  total_increasing``). Powers the Energy Dashboard and any cumulative kWh
  card.
* **Mean-style** (mean / min / max per hour) for every power sensor
  (``state_class=measurement``) plus the battery SOC. Powers the PowerPilz
  Graph cards in their 24h "history" mode.

After the import we copy the final counter and SOC values into the live
coordinator's simulator so the live sensors continue smoothly from the same
point the statistics ended at.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.db_schema import (
    StatisticsMeta,
    StatisticsShortTerm,
)
from homeassistant.components.recorder.models import StatisticData, StatisticMetaData
from homeassistant.components.recorder.statistics import async_import_statistics
from homeassistant.components.recorder.util import session_scope
from homeassistant.const import PERCENTAGE, UnitOfEnergy, UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .const import (
    BACKFILL_HOURS,
    BACKFILL_TICK_SECONDS,
    HEAT_MODE_TIMER,
    VariantConfig,
    WALLBOX_MODE_BOOST,
    WALLBOX_MODE_OFF,
)
from .coordinator import DemoCoordinator
from .simulator import Simulator, SimState

_LOGGER = logging.getLogger(__name__)

# MeanType.NONE / MeanType.ARITHMETIC enum values, hard-coded so we don't
# depend on a recorder helper that only exists from HA 2026.11 onward.
_MEAN_NONE = 0
_MEAN_ARITHMETIC = 1


@dataclass
class _CounterSpec:
    """Energy counter (kWh) — exported as sum statistics."""

    statistic_id: str
    name: str
    accessor: Callable[[SimState], float]


@dataclass
class _MeanSpec:
    """Live measurement (W or %) — exported as hourly mean/min/max."""

    statistic_id: str
    name: str
    unit: str
    accessor: Callable[[SimState], float]


def _counter_specs(variant: VariantConfig) -> list[_CounterSpec]:
    prefix = variant.prefix
    out: list[_CounterSpec] = []
    for pv in variant.pv:
        out.append(
            _CounterSpec(
                statistic_id=f"sensor.{prefix}_solar_{pv.key}_energy",
                name=f"{pv.name} Erzeugung",
                accessor=lambda s, k=pv.key: s.solar_energy_kwh.get(k, 0.0),
            )
        )
    out.extend(
        [
            _CounterSpec(
                statistic_id=f"sensor.{prefix}_solar_total_energy",
                name="PV Erzeugung Gesamt",
                accessor=lambda s: s.solar_energy_total_kwh,
            ),
            _CounterSpec(
                statistic_id=f"sensor.{prefix}_grid_import_energy",
                name="Netzbezug",
                accessor=lambda s: s.grid_import_kwh,
            ),
            _CounterSpec(
                statistic_id=f"sensor.{prefix}_grid_export_energy",
                name="Netzeinspeisung",
                accessor=lambda s: s.grid_export_kwh,
            ),
        ]
    )
    for b in variant.batteries:
        out.append(
            _CounterSpec(
                statistic_id=f"sensor.{prefix}_battery_{b.key}_charge_energy",
                name=f"{b.name} Ladung",
                accessor=lambda s, k=b.key: s.battery_charge_kwh.get(k, 0.0),
            )
        )
        out.append(
            _CounterSpec(
                statistic_id=f"sensor.{prefix}_battery_{b.key}_discharge_energy",
                name=f"{b.name} Entladung",
                accessor=lambda s, k=b.key: s.battery_discharge_kwh.get(k, 0.0),
            )
        )
    out.extend(
        [
            _CounterSpec(
                statistic_id=f"sensor.{prefix}_house_consumption_energy",
                name="Hausverbrauch Energie",
                accessor=lambda s: s.house_consumption_kwh,
            ),
            _CounterSpec(
                statistic_id=f"sensor.{prefix}_wallbox_energy",
                name="Wallbox Energie",
                accessor=lambda s: s.wallbox_kwh,
            ),
            _CounterSpec(
                statistic_id=f"sensor.{prefix}_heat_energy",
                name=f"{variant.heat.name} Energie",
                accessor=lambda s: s.heat_kwh,
            ),
        ]
    )
    return out


def _mean_specs(variant: VariantConfig) -> list[_MeanSpec]:
    prefix = variant.prefix
    out: list[_MeanSpec] = [
        _MeanSpec(
            statistic_id=f"sensor.{prefix}_grid_power",
            name="Netzleistung",
            unit=UnitOfPower.WATT,
            accessor=lambda s: s.grid_power_w,
        ),
        _MeanSpec(
            statistic_id=f"sensor.{prefix}_house_consumption_power",
            name="Hausverbrauch",
            unit=UnitOfPower.WATT,
            accessor=lambda s: s.consumption_total_w,
        ),
        _MeanSpec(
            statistic_id=f"sensor.{prefix}_wallbox_power",
            name="Wallbox Leistung",
            unit=UnitOfPower.WATT,
            accessor=lambda s: s.wallbox_power_w,
        ),
        _MeanSpec(
            statistic_id=f"sensor.{prefix}_heat_power",
            name=f"{variant.heat.name} Leistung",
            unit=UnitOfPower.WATT,
            accessor=lambda s: s.heat_power_w,
        ),
    ]
    for pv in variant.pv:
        out.append(
            _MeanSpec(
                statistic_id=f"sensor.{prefix}_solar_{pv.key}_power",
                name=f"{pv.name} Leistung",
                unit=UnitOfPower.WATT,
                accessor=lambda s, k=pv.key: s.pv_power_w.get(k, 0.0),
            )
        )
    if len(variant.pv) > 1:
        out.append(
            _MeanSpec(
                statistic_id=f"sensor.{prefix}_solar_total_power",
                name="PV Gesamt Leistung",
                unit=UnitOfPower.WATT,
                accessor=lambda s: s.pv_total_w,
            )
        )
    for b in variant.batteries:
        out.append(
            _MeanSpec(
                statistic_id=f"sensor.{prefix}_battery_{b.key}_power",
                name=f"{b.name} Leistung",
                unit=UnitOfPower.WATT,
                accessor=lambda s, k=b.key: s.battery_power_w.get(k, 0.0),
            )
        )
        out.append(
            _MeanSpec(
                statistic_id=f"sensor.{prefix}_battery_{b.key}_soc",
                name=f"{b.name} Ladestand",
                unit=PERCENTAGE,
                accessor=lambda s, k=b.key: s.battery_soc.get(k, 0.0),
            )
        )
    return out


def _seed_backfill_inputs(sim: Simulator, t: datetime) -> None:
    h = t.hour + t.minute / 60.0
    sim.inputs.cloudiness = 0.25 + 0.15 * (1.0 if 11 <= h <= 14 else -1.0) * 0.5
    sim.inputs.heat_mode = HEAT_MODE_TIMER
    sim.inputs.heat_on = (6.5 <= h <= 7.5) or (18.0 <= h <= 19.0)
    if 19.0 <= h <= 21.0:
        sim.inputs.wallbox_connected = True
        sim.inputs.wallbox_mode = WALLBOX_MODE_BOOST
    else:
        sim.inputs.wallbox_connected = False
        sim.inputs.wallbox_mode = WALLBOX_MODE_OFF


async def async_backfill_statistics(
    hass: HomeAssistant,
    variant: VariantConfig,
    coord: DemoCoordinator | None = None,
) -> None:
    """Run a deterministic 24h sim and import statistics.

    Writes three flavours so every PowerPilz card has data:

    * Hourly **sum** stats for each kWh counter (Energy Dashboard).
    * Hourly **mean** stats for each W / % live sensor (Graph card).
    * 5-minute **short-term** mean stats for each W / % live sensor —
      this is what the Energy card's mini-trend curves query
      (``period: "5minute"``).
    """
    sim = Simulator(variant, seed=hash((variant.variant, "backfill", BACKFILL_HOURS)))
    for b in variant.batteries:
        sim.state.battery_soc[b.key] = 30.0

    now = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
    start = now - timedelta(hours=BACKFILL_HOURS)

    counters = _counter_specs(variant)
    means = _mean_specs(variant)

    sum_buckets: dict[str, list[StatisticData]] = {c.statistic_id: [] for c in counters}
    mean_buckets: dict[str, list[StatisticData]] = {m.statistic_id: [] for m in means}
    mean_acc_hour: dict[str, list[float]] = {m.statistic_id: [] for m in means}
    # Per-statistic 5-minute buckets: list of (start_ts, mean, min, max)
    short_term: dict[str, list[tuple[datetime, float, float, float]]] = {
        m.statistic_id: [] for m in means
    }
    mean_acc_5min: dict[str, list[float]] = {m.statistic_id: [] for m in means}

    t = start
    sim.state.last_tick = t
    dt = float(BACKFILL_TICK_SECONDS)
    next_hour_boundary = start + timedelta(hours=1)
    next_5min_boundary = start + timedelta(minutes=5)

    while t < now:
        _seed_backfill_inputs(sim, t)
        sim.tick(t, dt=dt)
        t += timedelta(seconds=dt)

        for m in means:
            value = m.accessor(sim.state)
            mean_acc_hour[m.statistic_id].append(value)
            mean_acc_5min[m.statistic_id].append(value)

        if t >= next_5min_boundary:
            slot_start = next_5min_boundary - timedelta(minutes=5)
            for m in means:
                samples = mean_acc_5min[m.statistic_id]
                if samples:
                    short_term[m.statistic_id].append(
                        (
                            slot_start,
                            round(sum(samples) / len(samples), 2),
                            round(min(samples), 2),
                            round(max(samples), 2),
                        )
                    )
                mean_acc_5min[m.statistic_id] = []
            next_5min_boundary += timedelta(minutes=5)

        if t >= next_hour_boundary:
            hour_start = next_hour_boundary - timedelta(hours=1)
            for c in counters:
                value = round(c.accessor(sim.state), 4)
                sum_buckets[c.statistic_id].append(
                    StatisticData(start=hour_start, sum=value, state=value)
                )
            for m in means:
                samples = mean_acc_hour[m.statistic_id]
                if samples:
                    mean_buckets[m.statistic_id].append(
                        StatisticData(
                            start=hour_start,
                            mean=round(sum(samples) / len(samples), 2),
                            min=round(min(samples), 2),
                            max=round(max(samples), 2),
                        )
                    )
                mean_acc_hour[m.statistic_id] = []
            next_hour_boundary += timedelta(hours=1)

    for c in counters:
        meta: StatisticMetaData = {
            "has_mean": False,
            "mean_type": _MEAN_NONE,
            "has_sum": True,
            "name": c.name,
            "source": "recorder",
            "statistic_id": c.statistic_id,
            "unit_of_measurement": UnitOfEnergy.KILO_WATT_HOUR,
        }
        async_import_statistics(hass, meta, sum_buckets[c.statistic_id])

    metadata_seed: dict[str, dict] = {}
    for m in means:
        meta = {
            "has_mean": True,
            "mean_type": _MEAN_ARITHMETIC,
            "has_sum": False,
            "name": m.name,
            "source": "recorder",
            "statistic_id": m.statistic_id,
            "unit_of_measurement": m.unit,
        }
        async_import_statistics(hass, meta, mean_buckets[m.statistic_id])
        metadata_seed[m.statistic_id] = meta

    # The long-term hourly mean rows above don't help the Energy card —
    # its trend curves query period="5minute". Write the 5-minute rows
    # straight into ``statistics_short_term``. The deferred writer
    # creates a metadata row itself if ``async_import_statistics``'s
    # queued metadata write hasn't landed yet (different recorder pipeline).
    hass.async_create_task(
        _async_write_short_term_stats_when_metadata_ready(
            hass, short_term, metadata_seed
        )
    )

    if coord is not None:
        _carry_state_into_live_simulator(coord.simulator, sim)
        await coord.async_save()

    _LOGGER.info(
        "Backfilled %d hours for variant %s: %d sum-counters, %d mean-sensors.",
        BACKFILL_HOURS,
        variant.variant,
        len(counters),
        len(means),
    )


async def _async_write_short_term_stats_when_metadata_ready(
    hass: HomeAssistant,
    rows: dict[str, list[tuple[datetime, float, float, float]]],
    metadata_seed: dict[str, dict],
) -> None:
    """Bulk-insert short-term rows in the recorder thread.

    ``async_import_statistics`` schedules its metadata writes via the
    recorder *queue*, but we run via the recorder's *executor pool* —
    two independent pipelines. Polling for metadata is racy, so we just
    create the rows ourselves if they're missing (idempotent, keyed by
    ``statistic_id``).
    """
    if not any(rows.values()):
        return
    instance = get_instance(hass)
    await instance.async_add_executor_job(
        _write_short_term_blocking, hass, rows, metadata_seed
    )


def _write_short_term_blocking(
    hass: HomeAssistant,
    rows: dict[str, list[tuple[datetime, float, float, float]]],
    metadata_seed: dict[str, dict],
) -> None:
    """Insert short-term statistics rows; create metadata rows if missing."""
    with session_scope(hass=hass) as session:
        meta_lookup: dict[str, int] = {
            m.statistic_id: m.id
            for m in session.query(StatisticsMeta)
            .filter(StatisticsMeta.statistic_id.in_(rows.keys()))
            .all()
        }
        for statistic_id in rows:
            if statistic_id in meta_lookup:
                continue
            seed = metadata_seed.get(statistic_id)
            if seed is None:
                continue
            new_meta = StatisticsMeta(
                statistic_id=statistic_id,
                source=seed["source"],
                unit_of_measurement=seed["unit_of_measurement"],
                has_mean=seed["has_mean"],
                has_sum=seed["has_sum"],
                name=seed["name"],
                mean_type=seed["mean_type"],
            )
            session.add(new_meta)
            session.flush()
            meta_lookup[statistic_id] = new_meta.id

        new_rows: list[StatisticsShortTerm] = []
        for statistic_id, points in rows.items():
            metadata_id = meta_lookup.get(statistic_id)
            if metadata_id is None:
                continue
            for slot_start, mean, min_v, max_v in points:
                ts = slot_start.timestamp()
                new_rows.append(
                    StatisticsShortTerm(
                        metadata_id=metadata_id,
                        start_ts=ts,
                        created_ts=ts,
                        mean=mean,
                        min=min_v,
                        max=max_v,
                    )
                )
        if new_rows:
            session.bulk_save_objects(new_rows)
            _LOGGER.info(
                "Inserted %d short-term-statistics rows for %d entities",
                len(new_rows),
                len(rows),
            )


def _carry_state_into_live_simulator(live: Simulator, finished: Simulator) -> None:
    live.state.solar_energy_kwh = dict(finished.state.solar_energy_kwh)
    live.state.solar_energy_total_kwh = finished.state.solar_energy_total_kwh
    live.state.grid_import_kwh = finished.state.grid_import_kwh
    live.state.grid_export_kwh = finished.state.grid_export_kwh
    live.state.battery_charge_kwh = dict(finished.state.battery_charge_kwh)
    live.state.battery_discharge_kwh = dict(finished.state.battery_discharge_kwh)
    live.state.house_consumption_kwh = finished.state.house_consumption_kwh
    live.state.wallbox_kwh = finished.state.wallbox_kwh
    live.state.heat_kwh = finished.state.heat_kwh
    live.state.battery_soc = dict(finished.state.battery_soc)
