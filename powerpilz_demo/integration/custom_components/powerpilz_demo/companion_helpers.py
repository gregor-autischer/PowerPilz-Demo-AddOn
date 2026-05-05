"""Auto-create the PowerPilz Companion Smart Schedule helper for variants
that opt in (``VariantConfig.has_schedule``), and seed it with a default
weekly block plan so the demo is useful on first install.

Idempotent: a matching config entry (by title) and pre-populated blocks
are skipped on subsequent setups.
"""

from __future__ import annotations

import logging

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.loader import IntegrationNotFound, async_get_integration

from .const import VariantConfig

_LOGGER = logging.getLogger(__name__)

COMPANION_DOMAIN = "powerpilz_companion"

# Default Heizstab plan: morning warm-up + evening warm-up, every weekday.
_DEFAULT_BLOCKS: dict[str, list[dict[str, str]]] = {
    day: [
        {"from": "06:00:00", "to": "08:00:00"},
        {"from": "17:00:00", "to": "20:00:00"},
    ]
    for day in (
        "monday",
        "tuesday",
        "wednesday",
        "thursday",
        "friday",
        "saturday",
        "sunday",
    )
}


def _schedule_title(variant: VariantConfig) -> str:
    return f"Demo {variant.variant.upper()} {variant.heat.name} Plan"


def _existing_titles(hass: HomeAssistant) -> set[str]:
    return {e.title for e in hass.config_entries.async_entries(COMPANION_DOMAIN)}


async def _walk_flow(hass: HomeAssistant, branch: str, payload: dict) -> None:
    init = await hass.config_entries.flow.async_init(
        COMPANION_DOMAIN, context={"source": SOURCE_USER}
    )
    if init.get("type") != "menu":
        raise RuntimeError(f"Unexpected init flow result: {init}")
    branch_step = await hass.config_entries.flow.async_configure(
        init["flow_id"], {"next_step_id": branch}
    )
    if branch_step.get("type") != "form":
        raise RuntimeError(f"Unexpected branch flow result: {branch_step}")
    final = await hass.config_entries.flow.async_configure(
        init["flow_id"], payload
    )
    if final.get("type") != "create_entry":
        raise RuntimeError(f"Helper creation did not finish: {final}")


async def async_ensure_companion_helpers(
    hass: HomeAssistant, variant: VariantConfig
) -> str | None:
    """Ensure a Smart Schedule helper exists for this variant if applicable.

    Returns the schedule helper's ``select`` entity id or ``None``.
    """
    if not variant.has_schedule:
        return None

    # Check if the companion integration is *discoverable* on disk —
    # ``hass.config.components`` only contains *loaded* integrations,
    # which happens lazily when their first config entry is created. The
    # initial flow_init below will trigger that load itself.
    try:
        await async_get_integration(hass, COMPANION_DOMAIN)
    except IntegrationNotFound:
        _LOGGER.warning(
            "powerpilz_companion not installed — skipping Smart Schedule creation."
        )
        return None

    title = _schedule_title(variant)
    if title not in _existing_titles(hass):
        try:
            await _walk_flow(
                hass,
                "schedule",
                {
                    "name": title,
                    "target_entity": f"switch.demo_{variant.variant}_heat",
                    "mode_off_name": "Aus",
                    "mode_off_icon": "mdi:power-off",
                    "mode_on_name": "An",
                    "mode_on_icon": "mdi:power",
                    "mode_auto_name": "Auto",
                    "mode_auto_icon": "mdi:auto-mode",
                    "restore_auto_on_boundary": True,
                },
            )
            _LOGGER.info("Created Smart Schedule for variant %s", variant.variant)
        except Exception:
            _LOGGER.exception(
                "Failed to auto-create Smart Schedule for variant %s", variant.variant
            )

    # Defer seeding: the freshly-loaded helper's ``week_blocks`` attribute
    # may not yet be populated, and the ``set_schedule_blocks`` service may
    # not yet be registered when ``async_setup_entry`` of powerpilz_demo
    # runs. Schedule a follow-up that retries until ready.
    hass.async_create_task(_seed_blocks_when_ready(hass, variant))
    return get_helper_entity_id(hass, variant)


async def _seed_blocks_when_ready(
    hass: HomeAssistant, variant: VariantConfig
) -> None:
    """Wait for the schedule helper to be ready, then seed default blocks."""
    import asyncio

    for attempt in range(60):  # up to ~30 s
        schedule_id = get_helper_entity_id(hass, variant)
        if schedule_id is None:
            await asyncio.sleep(0.5)
            continue

        state = hass.states.get(schedule_id)
        service_ready = hass.services.has_service(COMPANION_DOMAIN, "set_schedule_blocks")
        if state is None or not service_ready:
            await asyncio.sleep(0.5)
            continue

        existing = state.attributes.get("week_blocks") or {}
        if any(blocks for blocks in existing.values() if blocks):
            _LOGGER.info(
                "Schedule helper %s already has blocks — skipping seed", schedule_id
            )
            return

        try:
            await hass.services.async_call(
                COMPANION_DOMAIN,
                "set_schedule_blocks",
                {"entity_id": schedule_id, "blocks": _DEFAULT_BLOCKS},
                blocking=True,
            )
            _LOGGER.warning(
                "Seeded default weekly plan for %s (variant %s)",
                schedule_id,
                variant.variant,
            )
        except Exception:
            _LOGGER.exception("Failed to seed weekly plan for %s", schedule_id)
        return

    _LOGGER.warning(
        "Schedule helper for variant %s did not become ready in time",
        variant.variant,
    )


def get_helper_entity_id(
    hass: HomeAssistant, variant: VariantConfig
) -> str | None:
    """Resolve the schedule-select entity_id for this variant's helper."""
    title = _schedule_title(variant)
    ent_reg = er.async_get(hass)
    for entry in hass.config_entries.async_entries(COMPANION_DOMAIN):
        if entry.title != title:
            continue
        for entity in er.async_entries_for_config_entry(ent_reg, entry.entry_id):
            if entity.domain == "select":
                return entity.entity_id
    return None
