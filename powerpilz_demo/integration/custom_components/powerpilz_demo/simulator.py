"""Energy-flow simulator for one demo variant.

The simulator is intentionally pure-Python and side-effect free: callers create
a Simulator, set user inputs (cloudiness, wallbox mode, heat switch, etc.), then
repeatedly call ``tick(now)`` to advance state. The same code path is used for
the live 5-second tick and for the deterministic 24h backfill.

Every tick respects an exact energy balance:

    pv_total + battery_discharge + grid_import
        == consumption + battery_charge + grid_export
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from datetime import datetime

from .const import (
    HEAT_MODE_OFF,
    HEAT_MODE_ON,
    HEAT_MODE_TIMER,
    HEAT_MODES,
    VariantConfig,
    WALLBOX_MODE_BOOST,
    WALLBOX_MODE_OFF,
    WALLBOX_MODE_SURPLUS,
    WALLBOX_MODES,
    migrate_mode,
)


# Solar window — outside this no PV produces anything.
_SUNRISE = 6.0
_SUNSET = 20.0


def _clear_sky_w(hour_of_day: float, peak_kw: float, peak_hour: float) -> float:
    """Clear-sky output for a single PV string.

    Combines a *sun* term (zero at sunrise/sunset, max at solar noon — same for
    every panel) with an *alignment* term (a Gaussian centred on ``peak_hour``).
    Even an east-facing string therefore produces some afternoon yield and a
    west-facing one produces some morning yield, which is what you see on real
    installations.
    """
    if hour_of_day <= _SUNRISE or hour_of_day >= _SUNSET:
        return 0.0
    # 0 → 1 → 0 over the daylight window.
    sun = math.sin(math.pi * (hour_of_day - _SUNRISE) / (_SUNSET - _SUNRISE))
    # Gaussian alignment factor (sigma ≈ 3 h ⇒ FWHM ~7 h).
    align = math.exp(-((hour_of_day - peak_hour) ** 2) / (2 * 3.0 ** 2))
    # 30 % "diffuse" baseline + 70 % directional.
    factor = 0.30 + 0.70 * align
    return peak_kw * 1000.0 * sun * factor


def _hour_of_day(now: datetime) -> float:
    return now.hour + now.minute / 60.0 + now.second / 3600.0


@dataclass
class SimInputs:
    cloudiness: float = 0.2
    base_load_w: float = 350.0
    wallbox_mode: str = WALLBOX_MODE_OFF
    heat_mode: str = HEAT_MODE_OFF
    heat_on: bool = False  # set by timer/schedule when in TIMER mode


@dataclass
class SimState:
    """Mutable simulation state. Persisted across HA restarts."""

    pv_power_w: dict[str, float] = field(default_factory=dict)
    pv_total_w: float = 0.0
    base_power_w: float = 0.0
    heat_power_w: float = 0.0
    wallbox_power_w: float = 0.0
    consumption_total_w: float = 0.0

    battery_power_w: dict[str, float] = field(default_factory=dict)
    battery_soc: dict[str, float] = field(default_factory=dict)

    grid_power_w: float = 0.0

    # Energy counters (kWh, monotonic-increasing for state_class=total_increasing)
    solar_energy_kwh: dict[str, float] = field(default_factory=dict)
    solar_energy_total_kwh: float = 0.0
    grid_import_kwh: float = 0.0
    grid_export_kwh: float = 0.0
    battery_charge_kwh: dict[str, float] = field(default_factory=dict)
    battery_discharge_kwh: dict[str, float] = field(default_factory=dict)
    house_consumption_kwh: float = 0.0
    wallbox_kwh: float = 0.0
    heat_kwh: float = 0.0

    last_tick: datetime | None = None
    pv_noise_offset: dict[str, float] = field(default_factory=dict)


class Simulator:
    def __init__(self, config: VariantConfig, *, seed: int | None = None) -> None:
        self.config = config
        self.inputs = SimInputs(
            base_load_w=config.base_load_default_w,
            heat_mode=HEAT_MODE_TIMER if config.has_schedule else HEAT_MODE_OFF,
        )
        self.state = SimState()
        self._rng = random.Random(seed if seed is not None else hash(config.variant))
        self._init_state()

    def _init_state(self) -> None:
        s = self.state
        for pv in self.config.pv:
            s.pv_power_w.setdefault(pv.key, 0.0)
            s.solar_energy_kwh.setdefault(pv.key, 0.0)
            s.pv_noise_offset.setdefault(pv.key, 0.0)
        for b in self.config.batteries:
            s.battery_power_w.setdefault(b.key, 0.0)
            s.battery_soc.setdefault(b.key, 50.0)
            s.battery_charge_kwh.setdefault(b.key, 0.0)
            s.battery_discharge_kwh.setdefault(b.key, 0.0)

    # --- Persistence helpers --------------------------------------------------

    def to_dict(self) -> dict:
        s = self.state
        return {
            "pv_power_w": dict(s.pv_power_w),
            "battery_power_w": dict(s.battery_power_w),
            "battery_soc": dict(s.battery_soc),
            "grid_power_w": s.grid_power_w,
            "wallbox_power_w": s.wallbox_power_w,
            "solar_energy_kwh": dict(s.solar_energy_kwh),
            "solar_energy_total_kwh": s.solar_energy_total_kwh,
            "grid_import_kwh": s.grid_import_kwh,
            "grid_export_kwh": s.grid_export_kwh,
            "battery_charge_kwh": dict(s.battery_charge_kwh),
            "battery_discharge_kwh": dict(s.battery_discharge_kwh),
            "house_consumption_kwh": s.house_consumption_kwh,
            "wallbox_kwh": s.wallbox_kwh,
            "heat_kwh": s.heat_kwh,
            "last_tick": s.last_tick.isoformat() if s.last_tick else None,
            "inputs": {
                "cloudiness": self.inputs.cloudiness,
                "base_load_w": self.inputs.base_load_w,
                "wallbox_mode": self.inputs.wallbox_mode,
                "heat_mode": self.inputs.heat_mode,
                "heat_on": self.inputs.heat_on,
            },
        }

    def load_dict(self, data: dict) -> None:
        s = self.state
        for k in (
            "grid_power_w",
            "wallbox_power_w",
            "solar_energy_total_kwh",
            "grid_import_kwh",
            "grid_export_kwh",
            "house_consumption_kwh",
            "wallbox_kwh",
            "heat_kwh",
        ):
            if k in data:
                setattr(s, k, float(data[k]))
        for k in (
            "pv_power_w",
            "battery_power_w",
            "battery_soc",
            "solar_energy_kwh",
            "battery_charge_kwh",
            "battery_discharge_kwh",
        ):
            if k in data and isinstance(data[k], dict):
                getattr(s, k).update({kk: float(vv) for kk, vv in data[k].items()})
        if data.get("last_tick"):
            try:
                s.last_tick = datetime.fromisoformat(data["last_tick"])
            except ValueError:
                s.last_tick = None
        inp = data.get("inputs", {})
        if inp:
            self.inputs.cloudiness = float(inp.get("cloudiness", self.inputs.cloudiness))
            self.inputs.base_load_w = float(inp.get("base_load_w", self.inputs.base_load_w))
            self.inputs.wallbox_mode = migrate_mode(
                inp.get("wallbox_mode"), WALLBOX_MODES, self.inputs.wallbox_mode
            )
            self.inputs.heat_mode = migrate_mode(
                inp.get("heat_mode"), HEAT_MODES, self.inputs.heat_mode
            )
            self.inputs.heat_on = bool(inp.get("heat_on", self.inputs.heat_on))

    # --- Tick -----------------------------------------------------------------

    def tick(self, now: datetime, *, dt: float | None = None) -> None:
        s = self.state
        if dt is None:
            if s.last_tick is None:
                dt = 5.0
            else:
                delta = (now - s.last_tick).total_seconds()
                dt = max(1.0, min(delta, 600.0))
        s.last_tick = now

        # 1) PV with slow random walk + high-frequency noise + cloudiness
        h = _hour_of_day(now)
        cloud_factor = max(0.05, 1.0 - self.inputs.cloudiness * 0.85)
        pv_total = 0.0
        for pv in self.config.pv:
            walk = s.pv_noise_offset.get(pv.key, 0.0)
            walk += (self._rng.random() - 0.5) * 0.04
            walk = max(-0.10, min(0.10, walk))
            s.pv_noise_offset[pv.key] = walk
            high_freq = 1.0 + (self._rng.random() - 0.5) * 0.04
            base_w = _clear_sky_w(h, pv.peak_kw, pv.peak_hour)
            value = max(0.0, base_w * cloud_factor * (1.0 + walk) * high_freq)
            s.pv_power_w[pv.key] = value
            pv_total += value
        s.pv_total_w = pv_total

        # 2) Base household load (small noise)
        s.base_power_w = max(
            50.0,
            self.inputs.base_load_w * (0.85 + self._rng.random() * 0.30),
        )

        # 3) Heat load (heating element on/off, heat pump modulating)
        heat_active = self._heat_active()
        if heat_active:
            rated = self.config.heat.rated_kw * 1000.0
            if self.config.heat.variable:
                s.heat_power_w = rated * (0.45 + self._rng.random() * 0.55)
            else:
                s.heat_power_w = rated * (0.97 + self._rng.random() * 0.03)
        else:
            s.heat_power_w = 0.0

        # 4) Wallbox (computed against pv minus non-wallbox load for surplus mode)
        s.wallbox_power_w = self._wallbox_power(
            previous_w=s.wallbox_power_w,
            pv_total_w=pv_total,
            non_wb_load_w=s.base_power_w + s.heat_power_w,
            dt=dt,
        )

        # 5) Total consumption
        s.consumption_total_w = s.base_power_w + s.heat_power_w + s.wallbox_power_w

        # 6) Battery distribution
        net = pv_total - s.consumption_total_w  # >0 surplus, <0 deficit
        self._distribute_battery(net, dt)

        # 7) Grid balance (signed: + import, - export)
        battery_total = sum(s.battery_power_w.values())
        s.grid_power_w = s.consumption_total_w - pv_total + battery_total

        # 8) Energy counters
        dt_h = dt / 3600.0
        for pv in self.config.pv:
            s.solar_energy_kwh[pv.key] += s.pv_power_w[pv.key] / 1000.0 * dt_h
        s.solar_energy_total_kwh += pv_total / 1000.0 * dt_h
        if s.grid_power_w > 0:
            s.grid_import_kwh += s.grid_power_w / 1000.0 * dt_h
        else:
            s.grid_export_kwh += -s.grid_power_w / 1000.0 * dt_h
        for b in self.config.batteries:
            bp = s.battery_power_w[b.key]
            if bp > 0:
                s.battery_charge_kwh[b.key] += bp / 1000.0 * dt_h
            else:
                s.battery_discharge_kwh[b.key] += -bp / 1000.0 * dt_h
        s.house_consumption_kwh += s.consumption_total_w / 1000.0 * dt_h
        s.wallbox_kwh += s.wallbox_power_w / 1000.0 * dt_h
        s.heat_kwh += s.heat_power_w / 1000.0 * dt_h

    # --- Helpers --------------------------------------------------------------

    def _heat_active(self) -> bool:
        mode = self.inputs.heat_mode
        if mode == HEAT_MODE_ON:
            return True
        if mode == HEAT_MODE_OFF:
            return False
        if mode == HEAT_MODE_TIMER:
            return self.inputs.heat_on
        return False

    def _wallbox_power(
        self,
        *,
        previous_w: float,
        pv_total_w: float,
        non_wb_load_w: float,
        dt: float,
    ) -> float:
        """Wallbox load is driven entirely by ``wallbox_mode`` for the demo."""
        cfg = self.config.wallbox
        mode = self.inputs.wallbox_mode
        if mode == WALLBOX_MODE_OFF:
            return _ramp(previous_w, 0.0, dt, cfg.ramp_w_per_s)
        if mode == WALLBOX_MODE_BOOST:
            target = cfg.max_kw * 1000.0
            return _ramp(previous_w, target, dt, cfg.ramp_w_per_s)
        if mode == WALLBOX_MODE_SURPLUS:
            surplus = pv_total_w - non_wb_load_w
            target = max(0.0, min(surplus, cfg.max_kw * 1000.0))
            if target > 0 and target < cfg.min_kw * 1000.0:
                target = 0.0
            return _ramp(previous_w, target, dt, cfg.ramp_w_per_s)
        return 0.0

    def _distribute_battery(self, net_w: float, dt: float) -> None:
        s = self.state
        batteries = self.config.batteries
        # reset
        for b in batteries:
            s.battery_power_w[b.key] = 0.0
        if not batteries:
            return
        if net_w > 0:
            self._spread_charge(net_w, dt)
        elif net_w < 0:
            self._spread_discharge(-net_w, dt)

    def _spread_charge(self, surplus_w: float, dt: float) -> None:
        s = self.state
        remaining = surplus_w
        # Sort by lowest SOC first → fills emptier battery a bit faster
        ordered = sorted(self.config.batteries, key=lambda b: s.battery_soc[b.key])
        n = len(ordered)
        for idx, b in enumerate(ordered):
            if remaining <= 0:
                break
            cap_room_kwh = b.capacity_kwh * max(0.0, b.soc_max - s.battery_soc[b.key]) / 100.0
            max_by_capacity_w = cap_room_kwh * 3600.0 * 1000.0 / dt
            max_w = min(b.max_charge_kw * 1000.0, max_by_capacity_w)
            # Per-battery jitter so two identical batteries don't track exactly.
            jitter = 1.0 + (self._rng.random() - 0.5) * 0.10
            share_target = (remaining / (n - idx)) * jitter
            charge = max(0.0, min(share_target, max_w, remaining))
            s.battery_power_w[b.key] = charge
            remaining -= charge
        self._update_socs(dt)

    def _spread_discharge(self, deficit_w: float, dt: float) -> None:
        s = self.state
        remaining = deficit_w
        # Discharge highest-SOC battery first
        ordered = sorted(
            self.config.batteries,
            key=lambda b: s.battery_soc[b.key],
            reverse=True,
        )
        n = len(ordered)
        for idx, b in enumerate(ordered):
            if remaining <= 0:
                break
            cap_avail_kwh = b.capacity_kwh * max(0.0, s.battery_soc[b.key] - b.soc_min) / 100.0
            max_by_capacity_w = cap_avail_kwh * 3600.0 * 1000.0 / dt
            max_w = min(b.max_discharge_kw * 1000.0, max_by_capacity_w)
            jitter = 1.0 + (self._rng.random() - 0.5) * 0.10
            share_target = (remaining / (n - idx)) * jitter
            discharge = max(0.0, min(share_target, max_w, remaining))
            s.battery_power_w[b.key] = -discharge
            remaining -= discharge
        self._update_socs(dt)

    def _update_socs(self, dt: float) -> None:
        s = self.state
        dt_h = dt / 3600.0
        for b in self.config.batteries:
            delta_kwh = s.battery_power_w[b.key] / 1000.0 * dt_h
            new_soc = s.battery_soc[b.key] + delta_kwh / b.capacity_kwh * 100.0
            s.battery_soc[b.key] = max(b.soc_min, min(b.soc_max, new_soc))


def _ramp(current: float, target: float, dt: float, rate_w_per_s: float) -> float:
    diff = target - current
    step = rate_w_per_s * dt
    if abs(diff) <= step:
        return target
    return current + step * (1 if diff > 0 else -1)
