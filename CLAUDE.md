# blowdown

Can NASA's NISAR radar map the forest Hurricane Isaias knocked down (October 2026), and does it beat Sentinel-1? John's
portfolio research project. The repo is public. `site/` is live at blowdown.johnazer.com; Vercel deploys every push to `main`.

**Where it stands:** models are trained, frozen and hashed. Next, John labels 550 cells by hand, then the held-out area is
scored once.

## Rules that protect the result

- **The held-out block and the aerial tip are sealed** until `docs/models/heldout_scores.json` exists. Don't compute, plot or
  look at anything inside them, and don't open `data/models/labeling_key.csv`.
- **`docs/models/design.md` is a pre-registration.** Never edit it. Changes go in a dated amendment that John approves.
- **Frozen files are never rewritten:** `data/models/v1`, `data/models/v2`, the key, and the reports they produced. The
  training and labeling scripts stop themselves; keep it that way.
- Don't change a reported number. If one looks wrong, tell John.
- Never look up whether a labeled cell is in the damage mask while helping with labeling.

## Layout

- `site/`: static, no build step. `index.html` (text), `styles.css`, `map.js`, `charts.js`, `data/`, `vendor/leaflet`.
- `scripts/`: one file per analysis step; the docstring gives inputs and outputs. The order is in the README. They are the
  record of what was run, so leave finished ones alone. Shared code: `grid.py`, `ee_common.py`, `heldout_mask.py`, `frozen.py`.
- `docs/`: reports and their JSON numbers. Every number on the site traces to one of these.
- `labeling/`: the offline labeling page, built from `scripts/labeling_template.html`. Edit both the same way (a test checks).
- `data/`: not in git, on John's Windows PC only. Most of it can be rebuilt; the README lists what can't.

## Commands

    pip install -r requirements.txt
    python -m pytest tests                        # 15 seconds; no data, GPU or accounts needed
    python -m http.server 8766 --directory site   # preview
    python scripts/site_shots.py                  # every screen and failure state at 1440 and 390 px
    python scripts/site_data.py                   # after a number in docs/ changes
    python scripts/backup_local.py <folder>       # copies what can't be remade
    python scripts/score_heldout.py --check       # docs/models/scoring.md has the steps

Run scripts from the repo root. Rebuilding data also needs `requirements-pipeline.txt`, Earth Engine and an Earthdata login.

## Site design

- Paper background, Newsreader for text, IBM Plex Mono for numbers and small labels. Rust is the storm and NISAR, blue is wetland
  and Sentinel-1, ochre is upland, violet is the damage mask. Colors are the variables at the top of `styles.css`.
- Hatching means sealed, on the map and in the results table.
- Plain on the surface, detail in `<details>`. Caveats stay visible.
- Data must be readable without hovering, at 390 px too. Charts redraw at the real width so text never shrinks.
- Motion runs once, explains something (bars grow from chance, layers cross-fade), and is off under reduced motion.
- American spelling.

## Traps

- The detailed basemap needs WebGL and someone else's server. It is loaded last and may fail; the data must never depend on it.
- After changing anything in `site/data`, change `DATA_VERSION` in `map.js` (and `V` in `charts.js`), or browsers keep old copies.
- `s2_open_land.py` runs a slice of `site_layers.py`, cut at `import grid as G` and `samp = lambda`. Keep those two lines.
- `scripts/labeling_build.py` draws the same cells every time but gives them new random ids. That is why it refuses to run
  without the original key.
- Early figures in `docs/gate` and `docs/pipeline` predate the held-out block and show it unmasked.
