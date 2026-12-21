# The held-out scoring pass: how open details are settled

**Status: proposed on 2026-12-21, waiting for John's approval.** It was written before any hand label was seen and before any
held-out score was computed. If anything here changes, change it before scoring and commit it.

[design.md](design.md) section 7 and Amendment 1 fix what is scored. [score_heldout.py](../../scripts/score_heldout.py)
does it. The design leaves these details open, and the script settles them like this:

| Detail | What the script does |
|---|---|
| Which model per arm | Both, always: LightGBM and U-Net, v1 and v2. None is named as "the" result beforehand, so none can be picked afterwards. |
| Bootstrap tiles | 2 km squares counted from the west and south edges of the block. For the tip, the edges of its bounding rectangle. |
| What is resampled | Tiles that hold at least one labeled cell, separately for upland and wetland. All arms share the same draws, so the contrasts are paired. |
| Bootstrap seed | 2026 |
| A resample with only one class | It has no AUC or F1. It is dropped, and the number dropped is reported. |
| Contrasts | AUC and F1 for each, within the same model type and version, plus v2 − v1. |
| Stratum weights | Frame cells ÷ drawn cells, from labeling_sample.json. They aren't changed for cells marked Unsure. |
| Per-seed results | AUC, and F1 at the arm's frozen threshold. No threshold was frozen per seed. Unweighted, without intervals. |
| Agreement of the Sentinel-2 mask with John | Share of cells that agree, and F1 with the mask as the prediction, with the same weights and intervals as the arms. |
| U-Net context | Each block is predicted whole with 32 cells of context, as validation tiles were. |

Each cell's label and scores are saved to `data/models/heldout_cells.csv`, outside git, so that a later question doesn't need a
second pass. The pass stops, without printing a score, if a label is missing or invalid, if the key or a frozen model has changed, if the
code has uncommitted edits, or if a result file already exists.

## Steps

1. Finish labeling and save the file as `data/models/labels.csv`.
2. `python scripts/score_heldout.py --check`
3. `python scripts/score_heldout.py --run`, once. It writes `heldout_scores.json`. Commit it.
4. `python scripts/site_data.py`, and change `V` in `site/charts.js`. The results table on the site switches to the held-out scores.
5. Update the text around the table, the "Sealed" figure at the top of the page, and the README.
6. To show the held-out areas on the map, `scripts/site_layers.py` needs a change first: it always blanks them, and it reads
   `features_train.h5`, which is empty there. The data is in `features_heldout.h5` and `features_tip.h5`.
