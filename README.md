# PowerPilz Demo Add-on

> ⚠️ **Demo-only.** This add-on creates **purely simulated** entities and writes 24 hours of synthetic history into your Home Assistant database on first install. Do **not** install it on a production instance you care about — point it at a sandbox or a fresh `ha-local-dev` instance instead.

A Home Assistant add-on that ships a custom integration (`powerpilz_demo`) which creates two parallel, fully simulated demo households so you can showcase the [PowerPilz](https://github.com/gregor-autischer/PowerPilz) Lovelace cards without any real hardware.

Both households share one Home Assistant instance:

| Variant | PV | Battery | Grid | Wallbox | Heat |
|---|---|---|---|---|---|
| **A — Standardhaus** | 1 × 8 kWp | 1 × 10 kWh | 1 | 1 × 11 kW | Heizstab 3 kW |
| **B — Großes Haus** | 3 × 5 kWp (East / South / West) | 2 × 10 kWh / 9.5 kWh | 1 | 1 × 11 kW | Wärmepumpe (variable) |

A live energy-flow simulation runs every 5 seconds. The energy balance is **mathematically consistent at every tick** (sources = sinks). Toggling the heating element, picking a wallbox mode, or changing the cloudiness slider changes grid, battery and consumption values immediately — exactly the way the PowerPilz cards expect a real installation to behave.

24 hours of synthetic history are written to long-term statistics + 5-minute short-term statistics on first install so the Energy dashboard, the graph card and the energy card's mini-trends all have data right away.

## What the add-on does, technically

1. The add-on container's only real job is to copy a custom integration (`powerpilz_demo`) into your Home Assistant `custom_components/` folder on first start.
2. After a Home Assistant restart you add the integration via *Settings → Devices & Services → Add Integration*. The integration:
   - Creates ~55 entities (sensors, numbers, selects, switches) with predictable IDs (`sensor.demo_a_grid_power`, `select.demo_b_wallbox_mode`, …).
   - Backfills 24h of plausible history.
   - Auto-creates one PowerPilz Companion *Smart Schedule* helper for the Heizstab and seeds a default weekly plan.
3. Both demo dashboards (Standardhaus, Großes Haus) are *not* shipped with the add-on — instead, two ready-to-paste YAML files are in [`examples/`](examples/) so you can drop them into HA's Raw configuration editor.

## Prerequisites

The Schedule card on the Standardhaus dashboard needs the [PowerPilz Companion](https://github.com/gregor-autischer/PowerPilz-Companion) integration installed (the demo creates the Smart Schedule helper through it). You also need the [PowerPilz](https://github.com/gregor-autischer/PowerPilz) frontend card bundle for the dashboards themselves (HACS does this).

## Installation on a live Home Assistant instance

1. Install [PowerPilz](https://github.com/gregor-autischer/PowerPilz) (frontend cards, via HACS) and [PowerPilz Companion](https://github.com/gregor-autischer/PowerPilz-Companion) (integration, via HACS).
2. **Settings → Add-ons → Add-on Store → ⋮ → Repositories**.
3. Add this repo: `https://github.com/gregor-autischer/PowerPilz-Demo-AddOn`
4. Install the **PowerPilz Demo** add-on and start it. The container deploys the integration to `/config/custom_components/powerpilz_demo` and idles.
5. **Restart Home Assistant once** so the integration is picked up.
6. **Settings → Devices & Services → Add Integration → PowerPilz Demo → Submit**.
   - Both variants get created. ~55 entities appear under two devices.
   - Smart Schedule helper for Variant A's Heizstab is auto-created with default morning + evening blocks.
   - 24h of statistics get backfilled (takes a few seconds).
7. Build the dashboards:
   - **Settings → Dashboards → Add dashboard → New dashboard from scratch**, give it a name (eg "PowerPilz Demo: Standardhaus").
   - Open the new dashboard → ⋮ → **Edit dashboard** → ⋮ → **Raw configuration editor**.
   - Paste the contents of [`examples/dashboard_variant_a.yaml`](examples/dashboard_variant_a.yaml) (or `_b.yaml`). Save.
   - Repeat for the other variant.

Done. Both demo dashboards are now in your sidebar and the simulator is ticking.

## Removing the demo

1. **Settings → Devices & Services → PowerPilz Demo → ⋮ → Delete**.
2. **Settings → Add-ons → PowerPilz Demo → Uninstall**.
3. Manually delete `/config/custom_components/powerpilz_demo` if you want it gone for good.
4. Clean up the Smart Schedule helper from PowerPilz Companion (Settings → Devices & Services → PowerPilz Companion → "Demo A Heizstab Plan" → Delete).
5. Long-term statistics and any backfilled rows can be deleted via *Developer Tools → Statistics*.

## Detailed entity reference

See [`powerpilz_demo/DOCS.md`](powerpilz_demo/DOCS.md) for the full list of entities each variant exposes (power sensors, energy counters, numbers, selects, switches) and how the simulator reacts to them.

## License

[PolyForm Noncommercial 1.0.0](LICENSE).
