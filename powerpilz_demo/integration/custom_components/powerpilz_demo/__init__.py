"""PowerPilz Demo: simulated entities for the PowerPilz Lovelace cards."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .backfill import async_backfill_statistics
from .companion_helpers import async_ensure_companion_helpers
from .const import DOMAIN, VARIANTS
from .coordinator import DemoCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SWITCH,
]

BACKFILL_DONE_KEY = "backfill_done"


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coordinators: dict[str, DemoCoordinator] = {}
    for variant in VARIANTS:
        coord = DemoCoordinator(hass, variant)
        await coord.async_load()
        await coord.async_config_entry_first_refresh()
        coordinators[variant.variant] = coord

    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = coordinators

    if not entry.data.get(BACKFILL_DONE_KEY):
        try:
            for variant in VARIANTS:
                await async_backfill_statistics(
                    hass, variant, coordinators[variant.variant]
                )
            hass.config_entries.async_update_entry(
                entry,
                data={**entry.data, BACKFILL_DONE_KEY: True},
            )
        except Exception:  # pragma: no cover - backfill is best-effort
            _LOGGER.exception("Statistics backfill failed; cards will start empty.")

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    # Companion helpers depend on switch.demo_*_heat existing — create them
    # after platforms are forwarded so the entity is already registered.
    for variant in VARIANTS:
        await async_ensure_companion_helpers(hass, variant)

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        coords: dict[str, DemoCoordinator] = hass.data[DOMAIN].pop(entry.entry_id, {})
        for coord in coords.values():
            await coord.async_save()
    return unloaded
