# PowerPilz Demo Add-on

Provides two simulated demo households (`Variante A` and `Variante B`) for showcasing every PowerPilz Lovelace card without any real hardware.

## How it works

When the add-on starts, it copies a custom integration (`powerpilz_demo`) into your Home Assistant `custom_components` folder. After a Home Assistant restart you add the integration via **Settings → Devices & Services → Add Integration → PowerPilz Demo**. Both variants are created automatically.

A simulator runs every 5 seconds. The energy balance (PV + battery discharge + grid import = consumption + battery charge + grid export) is exact at every tick. Toggling the heating element, switching the wallbox to surplus mode, or moving the cloudiness slider changes grid / battery / consumption values immediately — exactly as the cards expect from a real installation.

24 hours of long-term statistics are backfilled on first install so the Energy Dashboard and the PowerPilz graph cards have data right away.

## Entities (per variant)

Replace `X` with the variant letter (`a` = Standardhaus, `b` = Großes Haus).

### Power sensors (W)

| Entity | Description |
| --- | --- |
| `sensor.demo_X_grid_power` | Grid power (positive = import, negative = export) |
| `sensor.demo_X_solar_<key>_power` | PV string power. Variant A has `main`; Variant B has `east`, `south`, `west` |
| `sensor.demo_X_solar_total_power` | PV total (Variant B only) |
| `sensor.demo_X_battery_<key>_power` | Battery power (positive = charging, negative = discharging) |
| `sensor.demo_X_battery_<key>_soc` | Battery state of charge (%) |
| `sensor.demo_X_house_consumption_power` | Total household consumption |
| `sensor.demo_X_wallbox_power` | Wallbox charging power |
| `sensor.demo_X_heat_power` | Heating element / heat-pump power |
| `sensor.demo_X_wallbox_status` | Enum: `aus`, `bereit`, `lädt` |

### Energy counters (kWh, monotonic)

`solar_<key>_energy`, `solar_total_energy`, `grid_import_energy`, `grid_export_energy`, `battery_<key>_charge_energy`, `battery_<key>_discharge_energy`, `house_consumption_energy`, `wallbox_energy`, `heat_energy`.

### Controls

| Entity | Effect on simulation |
| --- | --- |
| `number.demo_X_base_load` | Adjusts household base load (W) |
| `number.demo_X_cloudiness` | 0–100 % cloud cover; shrinks PV output |
| `select.demo_X_wallbox_mode` | `aus` / `sofortladen` / `überschuss` |
| `switch.demo_X_wallbox_connected` | "Auto angesteckt" — only when on can the wallbox draw |
| `select.demo_X_heat_mode` | `aus` / `an` / `zeitschaltuhr` |
| `switch.demo_X_heat` | Effective on/off of the heater. Companion timer/schedule targets this. |

## Companion helpers (auto-created)

If the [PowerPilz Companion](https://github.com/gregor-autischer/PowerPilz-Companion) integration is installed, the demo integration creates four helpers on first setup:

| Helper | Entity |
|---|---|
| Demo A Heizstab Plan (Smart Schedule) | `select.demo_a_heizstab_plan` |
| Demo A Heizstab Timer | `switch.demo_a_heizstab_timer` |
| Demo B Wärmepumpe Plan (Smart Schedule) | `select.demo_b_warmepumpe_plan` |
| Demo B Wärmepumpe Timer | `switch.demo_b_warmepumpe_timer` |

All four target their variant's `switch.demo_X_heat`. The bundled dashboards reference these helpers in their Schedule and Timer cards. Setting `select.demo_X_heat_mode` to `zeitschaltuhr` lets the schedule/timer drive the load.

## Ready-made dashboards

Two complete dashboards (Standardhaus and Großes Haus) are shipped as YAML in the `examples/` folder of this repository:

- `examples/dashboard_variant_a.yaml`
- `examples/dashboard_variant_b.yaml`

Each has three views: **Übersicht** (Energy card + Wallbox card), **Steuerung** (mode switch cards + control tiles for cloudiness, base load, wallbox-connected, heater) and **Verlauf** (24h graph card).

### Importing into Home Assistant

Home Assistant has no native dashboard import button. Use the raw config editor:

1. **Settings → Dashboards → Add dashboard → New dashboard from scratch**, give it a title.
2. Open the new dashboard, click **⋮ (top right) → Edit dashboard**.
3. Click **⋮ again → Raw configuration editor**.
4. Paste the contents of `dashboard_variant_a.yaml` (or `_b.yaml`).
5. Save. The dashboard remains UI-editable afterwards.

This works across Home Assistant instances — the YAML is portable as long as the `powerpilz_demo` integration is set up on the target instance.

## Demo tips

- Move `number.demo_X_cloudiness` to 100 % → PV drops to ~15 %; grid takes over.
- Set `select.demo_X_wallbox_mode` = `überschuss` and turn on `switch.demo_X_wallbox_connected` at midday → wallbox follows whatever is left after base load + heat.
- Toggle `switch.demo_X_heat` → consumption jumps by 3 kW (Variant A) or up to 4 kW variable (Variant B).

## Troubleshooting

- After installing the add-on, **restart Home Assistant once** so the integration directory is picked up.
- The 24 h backfill only runs on first setup. Remove and re-add the integration to redo it.
- State is persisted across HA restarts, so SOC and energy counters survive reboots.
