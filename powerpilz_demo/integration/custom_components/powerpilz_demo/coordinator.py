"""Per-variant simulator coordinator with debounced persistence."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .const import (
    DOMAIN,
    HEAT_MODE_OFF,
    HEAT_MODE_ON,
    HEAT_MODE_TIMER,
    TICK_SECONDS,
    VariantConfig,
)
from .simulator import Simulator

_LOGGER = logging.getLogger(__name__)

STORAGE_VERSION = 1
PERSIST_DELAY_S = 30


class DemoCoordinator(DataUpdateCoordinator[None]):
    """Drives one ``Simulator`` instance and persists its state."""

    def __init__(self, hass: HomeAssistant, config: VariantConfig) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{config.variant}",
            update_interval=timedelta(seconds=TICK_SECONDS),
        )
        self.config = config
        self.simulator = Simulator(config)
        self._store: Store = Store(
            hass,
            STORAGE_VERSION,
            f"{DOMAIN}_{config.variant}",
        )
        self._persist_unsub = None

    async def async_load(self) -> None:
        data = await self._store.async_load()
        if data:
            self.simulator.load_dict(data)
            _LOGGER.debug("Restored simulator state for variant %s", self.config.variant)

    async def async_save(self) -> None:
        await self._store.async_save(self.simulator.to_dict())

    async def _async_update_data(self) -> None:
        self.simulator.tick(dt_util.utcnow())
        self._schedule_persist()

    @callback
    def _schedule_persist(self) -> None:
        if self._persist_unsub is not None:
            return

        async def _do_persist(_now: datetime) -> None:
            self._persist_unsub = None
            await self.async_save()

        self._persist_unsub = async_call_later(self.hass, PERSIST_DELAY_S, _do_persist)

    # --- Input setters (called from entity service handlers) -----------------

    async def async_set_cloudiness(self, value: float) -> None:
        self.simulator.inputs.cloudiness = max(0.0, min(1.0, value))
        await self.async_request_refresh()

    async def async_set_base_load(self, value: float) -> None:
        self.simulator.inputs.base_load_w = max(0.0, value)
        await self.async_request_refresh()

    async def async_set_wallbox_mode(self, mode: str) -> None:
        self.simulator.inputs.wallbox_mode = mode
        await self.async_request_refresh()

    async def async_set_heat_mode(self, mode: str) -> None:
        self.simulator.inputs.heat_mode = mode
        if mode == HEAT_MODE_ON:
            self.simulator.inputs.heat_on = True
        elif mode == HEAT_MODE_OFF:
            self.simulator.inputs.heat_on = False
        await self.async_request_refresh()

    async def async_set_heat_switch(self, on: bool) -> None:
        """Used by switch.turn_on/off (and companion timer/schedule).

        When the user is in ZEITSCHALTUHR mode we only flip ``heat_on`` so the
        external schedule can drive the load. Otherwise we also align the mode
        so the UI does not contradict the actual state.
        """
        sim = self.simulator
        if sim.inputs.heat_mode == HEAT_MODE_TIMER:
            sim.inputs.heat_on = on
        else:
            sim.inputs.heat_mode = HEAT_MODE_ON if on else HEAT_MODE_OFF
            sim.inputs.heat_on = on
        await self.async_request_refresh()

    @property
    def heat_is_on(self) -> bool:
        sim = self.simulator
        if sim.inputs.heat_mode == HEAT_MODE_ON:
            return True
        if sim.inputs.heat_mode == HEAT_MODE_OFF:
            return False
        return sim.inputs.heat_on
