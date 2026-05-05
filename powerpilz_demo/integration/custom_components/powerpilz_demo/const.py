"""Constants and variant configurations for powerpilz_demo."""

from __future__ import annotations

from dataclasses import dataclass, field

DOMAIN = "powerpilz_demo"

TICK_SECONDS = 5
BACKFILL_HOURS = 24
BACKFILL_TICK_SECONDS = 60

WALLBOX_MODE_OFF = "Aus"
WALLBOX_MODE_BOOST = "Sofortladen"
WALLBOX_MODE_SURPLUS = "Überschuss"
WALLBOX_MODES = [WALLBOX_MODE_OFF, WALLBOX_MODE_BOOST, WALLBOX_MODE_SURPLUS]

HEAT_MODE_OFF = "Aus"
HEAT_MODE_ON = "An"
HEAT_MODE_TIMER = "Zeitschaltuhr"
HEAT_MODES = [HEAT_MODE_OFF, HEAT_MODE_ON, HEAT_MODE_TIMER]

# Migration map for state restored from a pre-v0.2.2 store (lowercase keys).
_LEGACY_MODE_MAP: dict[str, str] = {
    "aus": WALLBOX_MODE_OFF,
    "sofortladen": WALLBOX_MODE_BOOST,
    "überschuss": WALLBOX_MODE_SURPLUS,
    "an": HEAT_MODE_ON,
    "zeitschaltuhr": HEAT_MODE_TIMER,
}


def migrate_mode(value: str | None, valid: list[str], fallback: str) -> str:
    """Return ``value`` if it is in ``valid``, else map known legacy keys, else ``fallback``."""
    if value in valid:
        return value
    mapped = _LEGACY_MODE_MAP.get((value or "").lower())
    if mapped in valid:
        return mapped
    return fallback


@dataclass(frozen=True)
class PVConfig:
    key: str
    name: str
    peak_kw: float
    peak_hour: float


@dataclass(frozen=True)
class BatteryConfig:
    key: str
    name: str
    capacity_kwh: float
    max_charge_kw: float
    max_discharge_kw: float
    soc_min: float = 10.0
    soc_max: float = 95.0


@dataclass(frozen=True)
class WallboxConfig:
    max_kw: float
    min_kw: float
    ramp_w_per_s: float = 1500.0


@dataclass(frozen=True)
class HeatLoadConfig:
    name: str
    rated_kw: float
    variable: bool = False


@dataclass(frozen=True)
class VariantConfig:
    variant: str
    name: str
    pv: tuple[PVConfig, ...]
    batteries: tuple[BatteryConfig, ...]
    wallbox: WallboxConfig
    heat: HeatLoadConfig
    base_load_default_w: float
    # Whether the demo auto-creates a Smart Schedule helper for this variant.
    # The Schedule card in the dashboard is rendered only when this is True.
    has_schedule: bool = False

    @property
    def prefix(self) -> str:
        return f"demo_{self.variant}"


VARIANT_A = VariantConfig(
    variant="a",
    name="Standardhaus",
    pv=(
        PVConfig(key="main", name="PV", peak_kw=8.0, peak_hour=12.5),
    ),
    batteries=(
        BatteryConfig(
            key="main",
            name="Akku",
            capacity_kwh=10.0,
            max_charge_kw=5.0,
            max_discharge_kw=5.0,
        ),
    ),
    wallbox=WallboxConfig(max_kw=11.0, min_kw=1.4),
    heat=HeatLoadConfig(name="Heizstab", rated_kw=3.0, variable=False),
    base_load_default_w=350.0,
    has_schedule=True,
)

VARIANT_B = VariantConfig(
    variant="b",
    name="Großes Haus",
    pv=(
        PVConfig(key="east", name="PV Ost", peak_kw=5.0, peak_hour=9.5),
        PVConfig(key="south", name="PV Süd", peak_kw=5.0, peak_hour=12.5),
        PVConfig(key="west", name="PV West", peak_kw=5.0, peak_hour=15.5),
    ),
    batteries=(
        BatteryConfig(
            key="main",
            name="Akku 1",
            capacity_kwh=10.0,
            max_charge_kw=5.0,
            max_discharge_kw=5.0,
        ),
        # Akku 2 is intentionally a slightly different unit so the two SOCs
        # diverge naturally even when both see the same load.
        BatteryConfig(
            key="secondary",
            name="Akku 2",
            capacity_kwh=9.5,
            max_charge_kw=4.7,
            max_discharge_kw=4.7,
        ),
    ),
    wallbox=WallboxConfig(max_kw=11.0, min_kw=1.4),
    heat=HeatLoadConfig(name="Wärmepumpe", rated_kw=4.0, variable=True),
    base_load_default_w=500.0,
)

VARIANTS: tuple[VariantConfig, ...] = (VARIANT_A, VARIANT_B)
