# How blowdown.johnazer.com is deployed

Live since 11 November 2026. The site is static: no build step, about 7 MB. Vercel deploys every push to `main` of
`jazrs1/blowdown`; `vercel.json` turns off deployments of other branches. DNS for johnazer.com is at GoDaddy, with a CNAME for
`blowdown` pointing at the target Vercel shows under Settings, Domains.

To undo a bad deploy: Vercel, Deployments, the last good one, "Promote to Production".

## What the page loads from elsewhere

- **Google Fonts.** Georgia and the system monospace stand in if it is down.
- **The detailed basemap:** MapLibre GL 5.24.2 and maplibre-gl-leaflet 0.1.4 from jsDelivr, pinned with integrity hashes, and tiles,
  fonts and icons from `tiles.openfreemap.org`. If any of it fails, or the browser has no WebGL, the map keeps its own county
  lines and town names (`data/basemap_lines.json`). MapLibre 6 ships only as ES modules, which the Leaflet plugin can't use.

Leaflet 1.9.4 is in `vendor/leaflet`, unmodified.

## The OpenFreeMap basemap

- **Source:** the style is a muted copy of `https://tiles.openfreemap.org/styles/positron`, built by `scripts/basemap_style.py` and hosted with the site as `data/basemap_style.json`. OpenFreeMap's quick-start page says custom styles must be self-hosted.
- **What was changed:** park, land-use and land-cover layers removed (they drew a shade change at the Alabama–Florida line); colors muted; state and county lines shown from zoom 6.
- **Runtime loads:** tiles, fonts and icons still come from `tiles.openfreemap.org`. The style is drawn by MapLibre GL 5.24.0 through `@maplibre/maplibre-gl-leaflet` 0.1.4, both pinned on jsDelivr with integrity hashes. MapLibre 6 ships only as ES modules, which the Leaflet plugin can't use, so it stays on 5.24.0.
- **Terms** (OpenFreeMap terms of use, read 2026-11-11):
  - free, no API key, no stated view limits for normal map use;
  - provided "as-is", with no promise of availability, and it may be discontinued without notice;
  - bulk/offline downloads are capped at 3,000 tiles or 50 MB per download, at most 4 parallel requests, with a unique User-Agent;
  - governed by Hungarian law.
- **Attribution:** the map shows "OpenFreeMap © OpenMapTiles © OpenStreetMap contributors". OpenStreetMap's license (ODbL) and the OpenMapTiles schema require credit; OpenFreeMap's own credit is a courtesy.
- **Fallback if the public OpenFreeMap instance goes away:** self-host a Protomaps extract of the study region. This hasn't been tested.
  1. Install the `pmtiles` CLI and cut an extract from a Protomaps daily planet build:
     `pmtiles extract https://build.protomaps.com/<YYYYMMDD>.pmtiles site/data/basemap.pmtiles --bbox=-88.6,29.6,-85.4,32.7 --maxzoom=13`
     (check the size; keep it within what Vercel serves comfortably).
  2. Load MapLibre's `pmtiles` protocol plugin and point a style's vector source at `pmtiles://data/basemap.pmtiles`. A Protomaps "light" or "grayscale" basemap style, with its land-use layers removed the same way, fits the site.
  3. Change the attribution to "Protomaps © OpenStreetMap contributors".

## Until the scoring pass

The hatched blocks and blank pixels are deliberate, and `tests/test_site.py` checks them. After the pass, re-export the layers with
`scripts/site_layers.py` and follow the steps in `docs/models/scoring.md`.
