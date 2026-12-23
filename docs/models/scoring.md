# The held-out scoring pass: how open details are settled

**Status: approved by John on 2026-12-23 in the Claude Code session on his PC, before the pass ran at 17:20:47 Eastern.** It was first written before any hand label was seen.
Updated on 2026-12-23 for Amendment 2, after the labels were locked and before any held-out score was computed. If anything here
changes, change it before scoring and commit it.

[design.md](design.md) section 7 and Amendments 1 and 2 fix what is scored. [score_heldout.py](../../scripts/score_heldout.py)
does it. The design leaves these details open, and the script settles them like this:

| Detail | What the script does |
|---|---|
| Whose labels | Aerial tip: John's, from the 15 cm photos (primary). Held-out block: Claude Opus 5.6's (secondary), then Claude Opus 5.5's the same way. [labels.json](labels.json) has each file's hash and labeler. |
| Which model per arm | Both, always: LightGBM and U-Net, v1 and v2. None is named as "the" result beforehand, so none can be picked afterwards. |
| Bootstrap tiles | 2 km squares counted from the west and south edges of the block. For the tip, the edges of its bounding rectangle. |
| What is resampled | Tiles that hold at least one labeled cell, separately for upland and wetland. All arms share the same draws, so the contrasts are paired. |
| Bootstrap seed | 2026 |
| A resample with only one class | It has no AUC or F1. It is dropped, and the number dropped is reported. |
| Contrasts | AUC and F1 for each, within the same model type and version, plus v2 − v1. |
| Stratum weights | Frame cells ÷ drawn cells, from labeling_sample.json. They aren't changed for cells marked Unsure. |
| Per-seed results | AUC, and F1 at the arm's frozen threshold. No threshold was frozen per seed. Unweighted, without intervals. |
| Agreement of the Sentinel-2 mask with the labels | Share of cells that agree, and F1 with the mask as the prediction, with the same weights and intervals as the arms. |
| U-Net context | Each block is predicted whole with 32 cells of context, as validation tiles were. |

Each cell's label and scores are saved to `data/models/heldout_cells.csv`, outside git, so that a later question doesn't need a
second pass. The pass stops, without printing a score, if a label is missing or invalid, if a label file, the key or a frozen model has changed, if the
code has uncommitted edits, or if a result file already exists.

## Repeat check on John's labels

John relabels 40 of his 145 squares, drawn at random (seed 77), in a new order, without seeing his first answers. This is decided
before he does it:
- His first answers are the ones scored. The repeat never changes a label.
- His agreement with himself (share the same, and Cohen's kappa) is reported beside the results.
- If kappa is below 0.6, the pass waits until John decides what to do.

**Result, 2026-12-23.** He gave the same label on 29 of 40 squares (72.5%), kappa 0.44 (95% interval 0.18 to 0.69), below the bar.
Leaving out squares he marked Unsure either time, 28 of 33 matched (85%), kappa 0.60 (0.24 to 0.90). He took about 2 seconds per
square both times. He was offered a second look at all 145 squares and chose to score his first answers, before any held-out score
was computed. Every report of the aerial-tip results gives the kappa of 0.44. Noisy labels lower every arm's score and can hide
real differences between the arms.

## Steps

1. Put the two locked label files in `data/models/`: `labels.csv` and `labels_second.csv`. Their hashes are in `labels.json`.
2. `python scripts/score_heldout.py --check`
3. `python scripts/score_heldout.py --run`, once. It writes `heldout_scores.json`. Commit it.
4. `python scripts/site_data.py`, and change `V` in `site/charts.js`. The results table on the site switches to
   the aerial-tip scores, the ones against John's labels.
5. Update the text around the table, including who labeled what, the "Sealed" figure at the top of the page, and the README.
6. To show the held-out areas on the map, `scripts/site_layers.py` needs a change first: it always blanks them, and it reads
   `features_train.h5`, which is empty there. The data is in `features_heldout.h5` and `features_tip.h5`.
