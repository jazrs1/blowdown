# Model design (frozen before any model is trained)

Branch `models`. Grid, masks, Sentinel-2 damage mask and upland mask as in [controls.md](../pipeline/controls.md).

Region selection and features are in commit `74c1f162e93e450901c50064fa861ffa4a327e06`:
- [regions.py](../../scripts/regions.py) → [regions.json](regions.json)
- [features.py](../../scripts/features.py) → [feature_coverage.json](feature_coverage.json)

This file is committed on its own. Anything changed after this commit is listed as a deviation in `train.md` or the scoring report.

## 1. Prediction grid

The grid is 30 m in EPSG:32616 with origin x 442,360, y 3,518,430, and 5,100 × 3,200 cells (the pipeline's evaluation extent). Predictions cover forest cells only.

Cell classes are shares of the nine 10 m pixels in a 30 m cell:

| Class | Rule |
|---|---|
| Forest | reference forest share ≥ 0.5 |
| Damage | forest, and Sentinel-2 damage share ≥ 0.5 |
| Intact | forest, intact share ≥ 0.9, and not damage |
| Upland | forest, and upland-forest share ≥ 0.5 (NLCD evergreen or deciduous with MERIT HAND > 5 m) |
| Wetland | forest, and woody-wetland share ≥ 0.5 |

Mixed forest and low-HAND pine fall in neither the upland nor the wetland domain. They are predicted but not sampled for labels: 11.6 of the held-out block's 77.1 km² of damage (15%).

## 2. Regions

![regions](fig_regions.png)

**Held-out block.** Lat 31.1351–31.3158, lon −87.2489 to −87.0857. In UTM 16N that's easting 476,320–491,830 and northing 3,444,600–3,464,610 (20.0 × 15.5 km; grid rows 1794–2461, cols 1132–1649). It holds 223.1 km² of forest and 77.1 km² of damage, with an upland share of damage of 0.325 against the band-wide target of 0.324.

Nothing inside the block is used for training, tuning, normalisation statistics or checkpoint selection. The same applies to a 2 km buffer around it: easting 474,310–493,840, northing 3,442,590–3,466,620.

**How it was chosen.** A 20 km northing window slides along the band (pipeline extent mask) in 1 km steps. The block is the bounding rectangle of the band cells in the window, widened by 1 km east and west. The pick is the window whose upland share of all 10 m damage pixels in the block is closest to 0.324.

Conditions added to John's rule:
- the block plus buffer must not touch the tip exclusion;
- it must hold at least 100 cells each of damaged upland, intact upland, damaged wetland and non-damaged wetland, so the label sample can be drawn;
- the 1 km step and the 1 km widening.

John's literal rule (both damaged and intact upland present, closest share) picks the same window. 78 of 100 windows were eligible, with shares from 0.236 to 0.485.

**Aerial tip (secondary check).** The band cells inside the NOAA aerial footprint are at the band's southern end. The tip block is their bounding rectangle widened by 1 km east and west, intersected with the footprint: lat 30.4855–30.6502, lon −87.1695 to −86.9080.
- It holds 173.1 km² of forest, about 2.5 times the band forest there (67.7 km²), because the rectangle takes in forest beside the band.
- Its damage is 69.7 km², and it has only 212 intact upland cells.
- The tip plus a 2 km buffer is excluded from training: easting 481,750–510,820, northing 3,370,590–3,392,850.

**Training region.** The analysis extent minus both exclusions: 8,922 km² of forest.

**Radar coverage.** Every forest cell in the held-out block and in the tip has valid data from track 76, track 55, orbit 19 and orbit 92. In the training region, 96.8% of forest cells have at least one NISAR track and 100% have at least one S1 orbit; orbit 19 covers 74.6%.

## 3. Inputs (30 m, from features.py)

| Group | Layers |
|---|---|
| NISAR track 76 | HH and HV pre (mean of 09-23 and 10-05), post (mean of 10-17 and 10-29), diff |
| NISAR track 55 | HH and HV pre (09-22, 10-04), post (10-16, 10-28), diff |
| S1 orbit 19 | VV and VH pre (09-28), post (10-22), diff |
| S1 orbit 92 | VV and VH pre (mean of 09-21 and 10-03), post (10-27), diff |
| Context | HAND (MERIT, m); NLCD forest class (1 evergreen, 2 deciduous, 3 mixed, 4 woody wetland) |

How the layers are built:
- Each scene is averaged to 30 m in linear power, needing at least 5 of 9 valid 10 m pixels. Scenes are averaged across the stack in linear power, then converted to dB.
- diff = post − pre, re-centred on its median over all forest cells of the grid, as in pipeline.md. This is one label-free constant per layer computed over the whole scene, held-out block included.
- For the gradient-boosted models, 3×3 and 7×7 NaN-aware neighbourhood means of every radar layer are computed on the full grid before cropping.

## 4. Training labels

From the Sentinel-2 damage mask at 30 m: 1 = damage cell, 0 = intact cell. Other cells are unused. Removed:
- **Clearcut/salvage flag:** cells with any 10 m pixel in the reference flag (7,652 cells).
- **Clearing after 10-29:** cells flagged in controls.md (Sentinel-2 NDVI after 10-29 below 0.35 with a drop of more than 0.15), 2,340 cells.
- **Mask edge:** damage cells with any non-damage forest cell in their 3×3 window, and intact cells with any damage cell in their 3×3 window (331,794 cells). The 3×3 window was chosen over 5×5 before training because 5×5 kept only 22% of damage cells; 3×3 keeps 43%.

Result in the training region: 248,131 damage cells and 3,075,249 intact cells.

## 5. Spatial validation split (inside the training region)

- **Tiles:** 320 × 320 cells (9.6 km) from the grid origin. A tile is eligible if it has at least 500 labelled training cells.
- **Draw:** 20% of eligible tiles become validation, with `numpy.random.default_rng(s)`, starting at s = 0.
- **Redraw rule:** accept the first s for which the validation tiles hold at least 5,000 damage cells in upland, at least 5,000 in wetland, and at least 15% of all labelled damage cells. The s used is reported.
- **Guard band:** training cells within 4 cells (120 m) of a validation tile are not used for training.

Validation is used for tuning, checkpoint selection, thresholds and the reported validation numbers. Normalisation statistics (mean and sd per input) come from training tiles only.

## 6. Arms

**A: NISAR HV threshold.** Score = mean of the track 76 and track 55 HV diff (NaN-aware), as pipeline arm A.
- Pre-declared labelled variant **A76**: track 76 HV diff alone.

**B: Sentinel-1 VH threshold.** Score = NaN-aware mean of the orbit 19 and orbit 92 VH diff, October-only posts.

**C / D / E: models.** Inputs:
- C: NISAR layers only
- D: S1 layers only
- E: both

Every model arm also gets HAND and the NLCD class. Each model arm has two models:

- **Gradient boosting (LightGBM, binary):**
  - Features: per-pixel layers, their 3×3 and 7×7 means, HAND, and NLCD as a categorical.
  - Training sample: all labelled damage cells in training tiles, plus 4 times as many intact cells drawn at random (seeded).
  - Tuning on seed 0: num_leaves {31, 127} × min_data_in_leaf {100, 1000}. Fixed: learning rate 0.05, feature_fraction 0.8, bagging 0.8. Up to 3,000 rounds with early stopping (100) on validation AUC, using validation cells subsampled to at most 1M.
  - The best configuration by validation AUC is retrained with seeds 0–4, each with its own early stopping.
- **U-Net:**
  - Architecture: 3 levels (32, 64, 128 channels), two 2× poolings, BatchNorm and ReLU.
  - Inputs: per-pixel radar layers of the arm, standardised with training-tile statistics with NaN set to 0, plus one validity channel per geometry (track or orbit), standardised HAND, and NLCD one-hot (4).
  - Patches: 64 × 64 on a stride-32 lattice, kept only if wholly inside training tiles (guard band included) and containing a labelled cell.
  - Training: loss is BCE with pos_weight 4 on labelled cells only; AdamW with weight decay 1e-4, batch 32, 30 epochs, flips and 90° rotations.
  - Learning rate {1e-3, 3e-4}, chosen on seed 0 by validation AUC.
  - Checkpoint = epoch with best validation AUC. Validation tiles are predicted whole, since the network is fully convolutional.
  - Seeds 0–4.

**Score of a model arm** = mean predicted probability over its 5 seeds. Per-seed spread is reported.

**Thresholds (frozen):** for each arm, A76 included, the threshold maximising F1 for the damaged class on the validation labelled cells.

**Freezing:** all model files and thresholds are written to `data/models/frozen/`, and their sha256 hashes are committed in `docs/models/frozen_manifest.json` before any held-out scoring.

## 7. Hand labels and the one scoring pass

**Sample** (labeling_build.py, seed 2026). The frame is forest cells of the block where every arm can predict (at least one NISAR track and one S1 orbit valid), which is every forest cell in both blocks.
- Held-out: 400 cells, 100 per stratum: upland or wetland, crossed with inside or outside the Sentinel-2 damage mask.
- Tip: 150 cells: upland 37 inside and 38 outside, wetland 38 inside and 37 outside. A stratum with too few cells gives all it has, and that is recorded.

**Blinding:**
- Cell ids are random 8-hex strings, and the display order is a random permutation.
- The id-to-stratum key is `data/models/labeling_key.csv`. It is outside `labeling/`, the zip and git; only its sha256 is committed.
- The page shows imagery only.

**Scoring** (one pass, after John's labels are done):
- Labels: Damaged = 1, Intact = 0. Unsure cells are excluded and counted.
- **Primary:** AUC (continuous score) and F1 for the damaged class (frozen threshold), on John's labels in the held-out block, separately for upland and wetland, unweighted on the labelled sample.
  - The sample is about 50/50 by design, so F1 compares arms; it is not a map accuracy.
- **Secondary:**
  - stratum-weighted AUC and F1, each stratum weighted by frame cells per drawn cell;
  - the aerial tip, scored the same way;
  - A76;
  - per-seed results;
  - agreement of the Sentinel-2 mask itself with John's labels.
- **CIs:** block bootstrap over 2 km × 2 km tiles inside the block, 2,000 resamples, percentile 95% intervals.
- **Paired contrasts:** E−C, E−D, C−A, D−B, C−D, A−B, each per domain, with the same bootstrap.
- Everything computed is reported, including results that go against NISAR.

## 8. Known limits, stated before training

- **The earlier analyses covered the held-out area.** The gate's Alabama box overlaps it, and pipeline.md and controls.md scored the whole grid, held-out block included. Choices such as October-only S1 posts, the stack dates and the HV-first framing were informed by data that includes it. No model, threshold or statistic in this design is fit there.
- **Re-centring constants** come from the whole-scene forest median, held-out block included. They are label-free.
- **Shared imagery.** John labels from the same Sentinel-2 composites that define the training labels, plus aerial photos in the tip. Agreement between the models and John is therefore partly agreement with Sentinel-2.
- **The tip block** is much wider than the band there, and has few intact upland cells.

## Amendment 1, 2026-11-10

Decided and committed before any v2 training, before the held-out block has been scored, and before John has started labeling.

**Reason.** The v1 training labels dropped in-between and partly damaged cells: mask-edge cells, plus every cell that is neither a damage cell nor at least 90% intact. So roughly 93–95% of the out-of-mask cells in John's held-out sample are cell types v1 never saw as either class (upland 93.3%, wetland 95.3%).

Where that came from:
- The problem was found on validation tiles: `train_diag.py`, see train.md.
- The 93–95% figure was computed by counting Sentinel-2 mask classes (intact or not) among out-of-mask cells in the held-out sampling frame.
- That count used label masks only. No radar values, model outputs or hand labels from the held-out block were read, scored or plotted. The same kind of class count was already used to choose the block (section 2).

**v1 stays frozen and is scored unchanged.** Its models, thresholds and hashes are in `data/models/v1/`, renamed from `data/models/frozen/` with the files unchanged; all 41 hashes re-verified in [v1_hashcheck.json](v1_hashcheck.json).

**v2 changes only the training labels.** Inside the training region, every forest cell gets a label: 1 if it is a Sentinel-2 damage cell (damage share ≥ 0.5), 0 otherwise. There is no edge dropping and no intact-share condition. Cells with any 10 m pixel in the clearcut/salvage flag, and cells flagged as clearing after 10-29, are still excluded (as in section 4).

**v2 keeps everything else from v1:**
- arms C, D and E;
- the same features (section 3);
- the same two model types with the same settings (section 6), including the GBM training sample rule (all label-1 cells in training tiles plus 4 times as many label-0 cells at random), the U-Net patch rule, loss, epochs and learning-rate grid;
- 5 seeds each;
- the same spatial validation split and guard band (section 5, seed 0, as in `split.npz`).

**Selection metric for v2: in-band validation AUC.** The in-band cut is validation-tile forest cells inside the band (pipeline extent mask), damage-mask cells against all other forest cells, using v2 labels with flagged cells excluded. It mirrors the held-out sample. It's used for:
- the GBM grid choice;
- GBM early stopping (the in-band validation cells are the early-stopping set);
- the U-Net learning-rate choice and checkpoint epoch.

v2 thresholds are the F1-maximising thresholds of the 5-seed mean probability on the in-band validation cut.

**Freezing.** v2 models and thresholds go to `data/models/v2/`, with hashes committed in `docs/models/frozen_manifest_v2.json` before any held-out scoring.

**The single held-out scoring pass** (section 7) reports, side by side:
- v1 arms C, D and E (v1 thresholds);
- v2 arms C, D and E (v2 thresholds);
- arms A, A76 and B, unchanged.

The paired contrasts gain v2 − v1 for each arm and model type. Everything computed is reported.

## Amendment 2, 2026-12-23

Approved by John on 2026-12-23 at 16:54 Eastern, before he labeled from the sharp photos.

Written before any held-out score exists. No held-out score file has ever been committed. John labeled from the pages only, and Claude Opus 5.6 did not open the labeling key.
It was written after John labeled all 550 cells once and after two Claude models labeled them, so it says what was known by then.

**Reason.** The labels were to come from Sentinel-2 pictures with 10 m pixels, where a 30 m cell is 3 by 3 pixels.
- John found most cells too ambiguous to judge. His first round took a median of 0.6 s per cell on little sleep, and he reported misclicks. Cohen's kappa with Claude Opus 5.6 was 0.18, and with Claude Opus 5.5 it was 0.16.
- The two Claude models agreed with each other on 58% of the cells (kappa 0.35).
- NOAA photographed the aerial tip on 2026-10-10 to 10-13 at 15 cm per pixel. The labeling page had shown those photos at about 3.3 m per pixel, too coarse to show a fallen tree.

**What changes**
1. **The primary result is now the aerial tip:** John labels its cells by hand from the 15 cm photos, with an earlier USDA NAIP photo beside each one. Five of the 150 have no NOAA photo and are recorded as Unsure, which leaves 145 to judge. Upland and wetland stay separate, about 75 cells each. In the tip, the aerial photo decides, not Sentinel-2.
2. **The held-out block (400 cells) becomes secondary** and uses Claude Opus 5.6's labels, locked on 2026-12-22 (sha256 ba5daf52c91c545a85c3632ce072dd3ac8d1bb78d8e5803a7b3fdcd2f96986ef). Every place that reports it says "labeled by Claude". Opus 5.5's labels (sha256 7dd07a5b201ed0b8d858f2be47b33054fb3b22a456dae2b10ee1ea727c1ba7db) are scored the same way, to show how much the labeler matters.
3. **Rule for the sharp photos.** Judge only the 30 m square.
   - *Damaged:* fallen, snapped or stripped trees, or the gaps they left, cover about half of the square or more.
   - *Intact:* the trees are standing. A few down trees still count as intact.
   - *Unsure:* close to the line, mostly not forest, cleared by people, in deep shadow, or outside the photo.
4. **John's first round is not used for scoring.** It is kept (sha256 f718e80236017ecce413f118e08eec26bda668b694ed56b057038d993e127fe8) and its agreement numbers are reported.

**What stays the same:** the cells, the frozen models and thresholds, the metrics, the 2 km bootstrap, the contrasts, one scoring pass, and reporting everything computed.

**Known limits**
- 75 cells per forest type give roughly ±0.10 to ±0.12 on an AUC near 0.80, and the same on a difference between two radars. A close contest between NISAR and Sentinel-1 will probably stay undecided.
- The tip is at the southern end of the damage band and may not represent the rest of it.
- Claude helped build this project and had seen its maps, so its labels are not independent. They come from the same kind of Sentinel-2 imagery that defined the training labels.
- The NAIP photos are from 2022 and 2023 for 109 of the 150 cells and from November 2017 for 41, mostly because the newer one was too dark to use. Trees cut or grown in between could look like storm damage or hide it.
- The storm photos were taken in low sun and are dark. The page brightens every one by the same rule, and the original is one key away. Some squares are still in deep shadow.
- John was shown six example pictures chosen by Claude in each round. The new ones come from the same photos, outside the squares he labels.

## Note on Amendment 2, 2026-12-23

Added after the scoring pass. It changes no label, score or rule.

Amendment 2 says that Claude Opus 5.6 "did not open the labeling key". To be exact: earlier that day, scripts run by Claude Opus 5.6 to fetch and check the aerial photos did read the key file. They used only cell ids, regions and positions. The photo files are named by cell id, which is random; no cell's forest type or mask value was printed or saved. Claude Opus 5.6's own labels had been locked the day before, on 2026-12-22.
