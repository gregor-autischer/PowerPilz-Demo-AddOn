"""Base entity for powerpilz_demo. Each variant is exposed as one device."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, VariantConfig
from .coordinator import DemoCoordinator


class DemoEntity(CoordinatorEntity[DemoCoordinator]):
    """Per-variant entity. Subclasses must set ``_PLATFORM`` so we can build a
    short, predictable ``entity_id`` like ``sensor.demo_a_grid_power``."""

    _PLATFORM: str = ""

    def __init__(self, coordinator: DemoCoordinator, key: str, name: str) -> None:
        super().__init__(coordinator)
        if not self._PLATFORM:
            raise ValueError("DemoEntity subclass must set _PLATFORM")
        self._key = key
        self._attr_name = f"{coordinator.config.name} {name}"
        self._attr_unique_id = f"{DOMAIN}_{coordinator.config.variant}_{key}"
        self.entity_id = (
            f"{self._PLATFORM}.demo_{coordinator.config.variant}_{key}"
        )

    @property
    def variant(self) -> VariantConfig:
        return self.coordinator.config

    @property
    def device_info(self) -> DeviceInfo:
        cfg = self.variant
        return DeviceInfo(
            identifiers={(DOMAIN, cfg.variant)},
            name=f"PowerPilz Demo: {cfg.name}",
            manufacturer="PowerPilz",
            model=f"Variante {cfg.variant.upper()}",
        )
