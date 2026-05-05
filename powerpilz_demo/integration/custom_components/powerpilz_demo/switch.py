"""Switches: wallbox-connected and the heating element / heat pump."""

from __future__ import annotations

from homeassistant.components.switch import SwitchDeviceClass, SwitchEntity
from homeassistant.config_entries import ConfigEntry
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
    entities: list[SwitchEntity] = []
    for coord in coords.values():
        entities.append(HeatSwitch(coord))
    async_add_entities(entities)


class HeatSwitch(DemoEntity, SwitchEntity):
    """Effective on/off state of the heating element / heat pump.

    Companion Smart Timer / Smart Schedule helpers point at this switch. When
    in TIMER mode the switch is driven externally; otherwise it mirrors the
    mode select.
    """

    _PLATFORM = "switch"
    _attr_device_class = SwitchDeviceClass.SWITCH

    def __init__(self, coordinator: DemoCoordinator) -> None:
        super().__init__(coordinator, "heat", coordinator.config.heat.name)
        self._attr_icon = (
            "mdi:heat-pump"
            if coordinator.config.heat.variable
            else "mdi:radiator"
        )

    @property
    def is_on(self) -> bool:
        return self.coordinator.heat_is_on

    async def async_turn_on(self, **kwargs) -> None:
        await self.coordinator.async_set_heat_switch(True)

    async def async_turn_off(self, **kwargs) -> None:
        await self.coordinator.async_set_heat_switch(False)
