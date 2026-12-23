# blowdown

Can satellite radar map forest blown down by a hurricane? This project compares NASA–ISRO NISAR L-band radar (GCOV) with
Sentinel-1 C-band radar over the forest Hurricane Isaias knocked down in October 2026 in Alabama and the Florida Panhandle (lon −87.60 to −86.60,
lat 30.40 to 31.80). A Sentinel-2 optical damage mask is the provisional reference, and the final test used
hand labels from aerial photos.

- **Site:** [blowdown.johnazer.com](https://blowdown.johnazer.com): the write-up and an interactive map of the damage
  mask and radar layers. The source is in [`site/`](site/), and deployment notes are in [`site/DEPLOY.md`](site/DEPLOY.md).
- **Companion project:** [hurricane.johnazer.com](https://hurricane.johnazer.com).

## Result

The test areas were sealed before training and scored once, on 23 December 2026. Scores are AUC: 0.5 is chance, 1.0 is perfect.

| Method, on 150 hand-labeled squares | Upland | Wetland |
|---|---|---|
| NISAR threshold | 0.85 | 0.55 |
| Sentinel-1 threshold | 0.71 | 0.58 |
| Neural networks, NISAR (v1, v2) | 0.92, 0.96 | 0.74, 0.65 |
| Neural networks, Sentinel-1 (v1, v2) | 0.88, 0.92 | 0.74, 0.72 |
| Neural networks, both radars (v1, v2) | 0.92, 0.95 | 0.68, 0.65 |

- Downed upland forest was mapped well, wetland poorly. NISAR against Sentinel-1 is undecided: no AUC difference between them was larger
  than its margin of error.
- Only 31 squares were labeled damaged, so most intervals are wide. No method was named as the main one beforehand, so don't
  quote the highest score alone.
- The hand labels are noisy: relabeling 40 squares matched on 29 (kappa 0.44, below the 0.6 bar set beforehand).
- A second test on 400 cells was labeled by Claude, an AI model, not by hand.

Every score, interval and contrast is in [heldout_scores.json](docs/models/heldout_scores.json). Who labeled what is in
[labels.json](docs/models/labels.json).

## The test areas

The held-out block (lat 31.14–31.32 plus a 2 km buffer) and the strip under NOAA's aerial photos were used only for the final score:

- No model, threshold or statistic was fit or tuned there.
- Every analysis, figure and map made after the block was chosen (10 November 2026) leaves them masked. The site still shows them
  hatched. The first reports, `docs/gate/` and `docs/pipeline/`, were made before that and cover the whole area; design.md
  section 8 lists the choices they informed.

The labeling key (which cell is which) is not in this repository, only its sha256 hash, in `docs/models/labeling_key.sha256`.
The label files and the frozen models aren't either. Their hashes are in `docs/models/labels.json` and
`docs/models/frozen_manifest*.json`.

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

These are kept locally, outside git:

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

The tests check that the test areas are blank in every published map image, that the site's numbers match the reports, and
that the scoring pass works, on made-up data. They need none of the files above.

## Scoring

[docs/models/scoring.md](docs/models/scoring.md) has the rules the one scoring pass followed, and the details the design left open.

## Labeling

The hand labels in the final test came from a separate page with 15 cm aerial photos, not this one (design.md, Amendment 2).

`labeling/` is the first, offline labeling page (open `labeling/index.html` in a browser, no server needed). It shows only
random cell ids and images, nothing about where a cell is or whether it falls inside the damage mask. Labels are kept by the
browser, so download `labels.csv` after each session. "Load labels.csv" brings them back, on this computer or another.
