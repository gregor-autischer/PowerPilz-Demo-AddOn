"""Power and energy sensors for powerpilz_demo."""

from __future__ import annotations

from collections.abc import Callable

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfEnergy, UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import DemoCoordinator
from .entity import DemoEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coords: dict[str, DemoCoordinator] = hass.data[DOMAIN][entry.entry_id]
    entities: list[SensorEntity] = []
    for coord in coords.values():
        entities.extend(_build_sensors(coord))
    async_add_entities(entities)


def _build_sensors(coord: DemoCoordinator) -> list[SensorEntity]:
    cfg = coord.config
    out: list[SensorEntity] = []

    # Grid
    out.append(
        DemoPowerSensor(
            coord,
            key="grid_power",
            name="Netzleistung",
            value_fn=lambda s: s.grid_power_w,
        )
    )

    # PV strings (per-string and total)
    for pv in cfg.pv:
        out.append(
            DemoPowerSensor(
                coord,
                key=f"solar_{pv.key}_power",
                name=f"{pv.name} Leistung",
                value_fn=lambda s, k=pv.key: s.pv_power_w.get(k, 0.0),
            )
        )
    if len(cfg.pv) > 1:
        out.append(
            DemoPowerSensor(
                coord,
                key="solar_total_power",
                name="PV Gesamt Leistung",
                value_fn=lambda s: s.pv_total_w,
            )
        )

    # Batteries
    for b in cfg.batteries:
        out.append(
            DemoPowerSensor(
                coord,
                key=f"battery_{b.key}_power",
                name=f"{b.name} Leistung",
                value_fn=lambda s, k=b.key: s.battery_power_w.get(k, 0.0),
            )
        )
        out.append(
            DemoSocSensor(
                coord,
                key=f"battery_{b.key}_soc",
                name=f"{b.name} Ladestand",
                value_fn=lambda s, k=b.key: s.battery_soc.get(k, 0.0),
            )
        )

    # Loads
    out.append(
        DemoPowerSensor(
            coord,
            key="house_consumption_power",
            name="Hausverbrauch",
            value_fn=lambda s: s.consumption_total_w,
        )
    )
    out.append(
        DemoPowerSensor(
            coord,
            key="wallbox_power",
            name="Wallbox Leistung",
            value_fn=lambda s: s.wallbox_power_w,
        )
    )
    out.append(
        DemoPowerSensor(
            coord,
            key="heat_power",
            name=f"{cfg.heat.name} Leistung",
            value_fn=lambda s: s.heat_power_w,
        )
    )
    out.append(WallboxStatusSensor(coord))

    # Energy counters
    for pv in cfg.pv:
        out.append(
            DemoEnergySensor(
                coord,
                key=f"solar_{pv.key}_energy",
                name=f"{pv.name} Erzeugung",
                value_fn=lambda s, k=pv.key: s.solar_energy_kwh.get(k, 0.0),
            )
        )
    out.append(
        DemoEnergySensor(
            coord,
            key="solar_total_energy",
            name="PV Erzeugung Gesamt",
            value_fn=lambda s: s.solar_energy_total_kwh,
        )
    )
    out.append(
        DemoEnergySensor(
            coord,
            key="grid_import_energy",
            name="Netzbezug",
            value_fn=lambda s: s.grid_import_kwh,
        )
    )
    out.append(
        DemoEnergySensor(
            coord,
            key="grid_export_energy",
            name="Netzeinspeisung",
            value_fn=lambda s: s.grid_export_kwh,
        )
    )
    for b in cfg.batteries:
        out.append(
            DemoEnergySensor(
                coord,
                key=f"battery_{b.key}_charge_energy",
                name=f"{b.name} Ladung",
                value_fn=lambda s, k=b.key: s.battery_charge_kwh.get(k, 0.0),
            )
        )
        out.append(
            DemoEnergySensor(
                coord,
                key=f"battery_{b.key}_discharge_energy",
                name=f"{b.name} Entladung",
                value_fn=lambda s, k=b.key: s.battery_discharge_kwh.get(k, 0.0),
            )
        )
    out.append(
        DemoEnergySensor(
            coord,
            key="house_consumption_energy",
            name="Hausverbrauch Energie",
            value_fn=lambda s: s.house_consumption_kwh,
        )
    )
    out.append(
        DemoEnergySensor(
            coord,
            key="wallbox_energy",
            name="Wallbox Energie",
            value_fn=lambda s: s.wallbox_kwh,
        )
    )
    out.append(
        DemoEnergySensor(
            coord,
            key="heat_energy",
            name=f"{cfg.heat.name} Energie",
            value_fn=lambda s: s.heat_kwh,
        )
    )

    return out


class _DemoSensorBase(DemoEntity, SensorEntity):
    _PLATFORM = "sensor"

    def __init__(
        self,
        coordinator: DemoCoordinator,
        *,
        key: str,
        name: str,
        value_fn: Callable[..., float],
    ) -> None:
        super().__init__(coordinator, key, name)
        self._value_fn = value_fn


class DemoPowerSensor(_DemoSensorBase):
    _attr_device_class = SensorDeviceClass.POWER
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_suggested_display_precision = 0

    @property
    def native_value(self) -> float:
        return round(self._value_fn(self.coordinator.simulator.state), 1)


class DemoSocSensor(_DemoSensorBase):
    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_suggested_display_precision = 1

    @property
    def native_value(self) -> float:
        return round(self._value_fn(self.coordinator.simulator.state), 2)


class DemoEnergySensor(_DemoSensorBase):
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    _attr_suggested_display_precision = 3

    @property
    def native_value(self) -> float:
        return round(self._value_fn(self.coordinator.simulator.state), 4)


class WallboxStatusSensor(DemoEntity, SensorEntity):
    """Human-readable charging status used by the wallbox card."""

    _PLATFORM = "sensor"
    _attr_options = ["aus", "bereit", "lädt"]
    _attr_device_class = SensorDeviceClass.ENUM

    def __init__(self, coordinator: DemoCoordinator) -> None:
        super().__init__(coordinator, "wallbox_status", "Wallbox Status")

    @property
    def native_value(self) -> str:
        sim = self.coordinator.simulator
        if sim.inputs.wallbox_mode == "aus":
            return "aus"
        if sim.state.wallbox_power_w > 50:
            return "lädt"
        return "bereit"
