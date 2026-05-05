"""Adjustable demo inputs: base load and cloudiness."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfPower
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
    entities: list[NumberEntity] = []
    for coord in coords.values():
        entities.append(BaseLoadNumber(coord))
        entities.append(CloudinessNumber(coord))
    async_add_entities(entities)


class BaseLoadNumber(DemoEntity, NumberEntity):
    _PLATFORM = "number"
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_native_min_value = 100
    _attr_native_max_value = 2000
    _attr_native_step = 50
    _attr_mode = NumberMode.SLIDER
    _attr_icon = "mdi:home-lightning-bolt-outline"

    def __init__(self, coordinator: DemoCoordinator) -> None:
        super().__init__(coordinator, "base_load", "Grundverbrauch")

    @property
    def native_value(self) -> float:
        return self.coordinator.simulator.inputs.base_load_w

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_set_base_load(value)


class CloudinessNumber(DemoEntity, NumberEntity):
    _PLATFORM = "number"
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 5
    _attr_mode = NumberMode.SLIDER
    _attr_icon = "mdi:weather-cloudy"

    def __init__(self, coordinator: DemoCoordinator) -> None:
        super().__init__(coordinator, "cloudiness", "Bewölkung")

    @property
    def native_value(self) -> float:
        return round(self.coordinator.simulator.inputs.cloudiness * 100, 0)

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_set_cloudiness(value / 100.0)
