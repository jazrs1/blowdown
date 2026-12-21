# blowdown

Can satellite radar map forest blown down by a hurricane? This project compares NASA–ISRO NISAR L-band radar (GCOV) with
Sentinel-1 C-band radar over the forest Hurricane Isaias knocked down in October 2026 in Alabama and the Florida Panhandle (lon −87.60 to −86.60,
lat 30.40 to 31.80). A Sentinel-2 optical damage mask is the provisional reference, and the final scoring uses hand
labels on a held-out block.

- **Site:** [blowdown.johnazer.com](https://blowdown.johnazer.com): the write-up and an interactive map of the damage
  mask and radar layers. The source is in [`site/`](site/), and deployment notes are in [`site/DEPLOY.md`](site/DEPLOY.md).
- **Companion project:** [hurricane.johnazer.com](https://hurricane.johnazer.com).

## Held-out block: sealed until hand labeling is done

The held-out block (lat 31.14–31.32 plus a 2 km buffer) and the NOAA aerial-imagery tip are used only for the final
score. Until hand labeling is done and the single scoring pass has run:

- No model, threshold or statistic is fit or tuned there.
- Every analysis, figure and map made after the block was chosen (10 November 2026) leaves them masked. The site shows them
  hatched. The first reports, `docs/gate/` and `docs/pipeline/`, were made before that and cover the whole area; design.md
  section 8 lists the choices they informed.

The labeling key (which cell is which) is not in this repository. Only its sha256 hash is, in
`docs/models/labeling_key.sha256`. Neither are the hand labels or the frozen models. The models' hashes are in
`docs/models/frozen_manifest*.json`, so the models can be checked against them before scoring.

## Reports

- [docs/gate/gate.md](docs/gate/gate.md): first look, NISAR vs Sentinel-1 on two boxes
- [docs/pipeline/pipeline.md](docs/pipeline/pipeline.md) and [docs/pipeline/controls.md](docs/pipeline/controls.md): full-area comparison and no-storm controls
- [docs/models/](docs/models/): model design (pre-registered), training and validation
- [docs/wind/](docs/wind/): damage against the storm track, the stations, NEXRAD and an artifact check

Branches: `gate`, `pipeline`, `models` and `site` hold each stage as it was finished. `main` is the full project and the site.

## Rebuilding the derived data

Nothing under `data/` is in git: the raw downloads, stacks and intermediate grids run to tens of GB. Everything in
`docs/` and `site/data/` can be regenerated from the scripts in `scripts/`, except the items listed under "Cannot be
regenerated" below. Each script's docstring states its inputs and outputs.

Setup:

- Python 3.12 or newer in a virtual environment: `python -m venv .venv`, activate it, then
  `pip install -r requirements-pipeline.txt`. The tests, the site and the scoring pass need only `requirements.txt`.
- Earth Engine access with a Cloud project. The scripts use project `blowdown`; change it in `scripts/ee_common.py`.
- A NASA Earthdata login in `~/.netrc` for `urs.earthdata.nasa.gov`, with the ASF data-access app authorized. It is
  read at run time and never stored in the repository.

Rough order (run from the repository root, e.g. `.venv/Scripts/python.exe scripts/stack_build.py`). It is drawn from
the scripts' docstrings, not from a fresh end-to-end run:

1. **Radar and optical stacks:** `stack_search.py`, `stack_build.py` (NISAR, downloads many GB), `s1_stack.py`,
   `s2_stack.py`, `stack_combine.py`, then `reference.py` (optical damage reference).
2. **Pipeline comparison:** `evaluate.py`, `sensitivity.py`, `matched_check.py`, `controls_*.py`, `pipeline_figures.py`.
3. **Models:** `regions.py`, `controls_ee.py`, `s1_vv_30.py`, `features.py`, `labels_v2.py`, `train_split.py`,
   `train_gbm*.py`, `train_unet*.py`, `train_diag.py`, `val_compare.py`.
4. **Wind and artifact checks:** `s2_stack_east.py`, `reference_east.py`, `east_layers.py`, `wind_link*.py`,
   `east_profiles.py`, `station_timing.py`, `nexrad_fetch.py`, `nexrad_maxvel.py`, `nexrad_fig.py`, `goes_wv.py`,
   `artifact_*.py`.
5. **Site:** `site_numbers.py`, `site_data.py` (chart and table numbers), `site_figures.py` (still charts), `site_layers.py`
   (map overlays in `site/data/`), `basemap_style.py` and `basemap_lines.py` (basemaps), `site_shots.py` (screenshots).

`data/layers.h5`, the 10 m pre/post/difference layers (about 36 GB), was deleted to free disk. Rebuild it with
`scripts/stack_combine.py`. Only `scripts/evaluate.py` reads it.

### Cannot be regenerated

These are kept locally, outside git, until the held-out scoring pass is done:

- `data/models/v1/` and `data/models/v2/`: the frozen models and thresholds.
- `data/models/features_*.h5`, `split.npz`, `labels_v2.npz` and `data/regions_30.npz`: scripts can rebuild these, but the scoring
  pass checks their hashes, and the large radar downloads behind them were deleted.
- `data/models/labeling_key.csv`. The labeling ids are random, so re-running `scripts/labeling_build.py` without the
  key would give the same cells new ids that no longer match the labeling images. The script stops itself if the key is gone.

They exist in one place, so keep a copy: `python scripts/backup_local.py <folder outside the project>` zips them with everything
the scoring pass needs and checks the copy.

## Site and tests

    python -m http.server 8766 --directory site    # then open http://localhost:8766
    pip install -r requirements.txt
    python -m pytest tests

The tests check that the sealed areas are blank in every published map image, that the site's numbers match the reports, and
that the scoring pass works, on made-up data. They need none of the files above.

## Scoring

[docs/models/scoring.md](docs/models/scoring.md) has the steps for the one scoring pass and the details the design left open.

## Labeling

`labeling/` is the offline labeling page (open `labeling/index.html` in a browser, no server needed). It shows only
random cell ids and images, nothing about where a cell is or whether it falls inside the damage mask. Labels are kept by the
browser, so download `labels.csv` after each session. "Load labels.csv" brings them back, on this computer or another.
