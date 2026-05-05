# Changelog

## 0.2.3

- Fix: auto-create Smart Schedule helper even when powerpilz_companion is installed but has no config entry yet (i.e. fresh install). Previously the demo skipped helper creation if companion's domain wasn't already in `hass.config.components`, which only happens after the first companion entry exists. Now it checks whether the integration is discoverable on disk via `async_get_integration`.


## 0.2.2

- Capitalize all user-facing mode strings: wallbox modes (`Aus / Sofortladen / Überschuss`), heat modes (`Aus / An / Zeitschaltuhr`), and wallbox status (`Aus / Bereit / Lädt`). Existing persisted state with the old lowercase values is migrated automatically on load.

## 0.2.1

- Fix: install integration to `/homeassistant/custom_components/` on modern Supervisor (HAOS / Supervised). The previous version wrote to `/config/`, which is no longer the HA config mount in current Supervisor versions, causing the integration to silently never appear in *Add Integration*.

## 0.2.0

- Backfill now also imports hourly mean/min/max statistics for every power sensor and SOC, so the PowerPilz Graph Card shows the full 24 h history right after install.
- Statistics metadata now carries the proper `unit_of_measurement` (kWh / W / %) and the `mean_type` field required from HA 2026.11.
- Auto-creates four PowerPilz Companion helpers on first setup (Smart Schedule + Smart Timer per variant) so the bundled dashboards' Schedule and Timer cards work without manual setup.
- Bundled dashboards (`examples/dashboard_variant_*.yaml`) extended with Schedule and Timer cards.

## 0.1.0

- Initial release.
- Two demo variants (Standardhaus, Großes Haus) with full energy-flow simulation.
- 24 h statistics backfill on first install.
- Live-reactive wallbox modes, heating element, heat pump, base load, cloudiness.
