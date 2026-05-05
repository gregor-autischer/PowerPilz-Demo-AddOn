"""Mode selectors: wallbox mode and heat mode."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, HEAT_MODES, WALLBOX_MODES
from .coordinator import DemoCoordinator
from .entity import DemoEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coords: dict[str, DemoCoordinator] = hass.data[DOMAIN][entry.entry_id]
    entities: list[SelectEntity] = []
    for coord in coords.values():
        entities.append(WallboxModeSelect(coord))
        entities.append(HeatModeSelect(coord))
    async_add_entities(entities)


class WallboxModeSelect(DemoEntity, SelectEntity):
    _PLATFORM = "select"
    _attr_options = WALLBOX_MODES
    _attr_icon = "mdi:ev-station"

    def __init__(self, coordinator: DemoCoordinator) -> None:
        super().__init__(coordinator, "wallbox_mode", "Wallbox Modus")

    @property
    def current_option(self) -> str:
        return self.coordinator.simulator.inputs.wallbox_mode

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_set_wallbox_mode(option)


class HeatModeSelect(DemoEntity, SelectEntity):
    _PLATFORM = "select"
    _attr_options = HEAT_MODES

    def __init__(self, coordinator: DemoCoordinator) -> None:
        super().__init__(
            coordinator,
            "heat_mode",
            f"{coordinator.config.heat.name} Modus",
        )
        self._attr_icon = (
            "mdi:heat-pump"
            if coordinator.config.heat.variable
            else "mdi:radiator"
        )

    @property
    def current_option(self) -> str:
        return self.coordinator.simulator.inputs.heat_mode

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_set_heat_mode(option)
