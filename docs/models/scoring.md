# The held-out scoring pass: how open details are settled

**Status: proposed on 2026-12-21, waiting for John's approval.** It was written before any hand label was seen and before any
held-out score was computed. If anything here changes, change it before scoring and commit it.

[design.md](design.md) section 7 and Amendment 1 fix what is scored. [score_heldout.py](../../scripts/score_heldout.py)
does it. The design leaves these details open, and the script settles them like this:

| Detail | What the script does |
|---|---|
| Which model per arm | Both, always: LightGBM and U-Net, v1 and v2. None is named as "the" result beforehand, so none can be picked afterwards. |
| Bootstrap tiles | 2 km squares counted from the west and south edges of the labeled cells in that region and domain. |
| What is resampled | Tiles that hold at least one labeled cell, separately for upland and wetland. All arms share the same draws, so the contrasts are paired. |
| Bootstrap seed | 2026 |
| A resample with only one class | It has no AUC or F1. It is dropped, and the number dropped is reported. |
| Contrasts | AUC and F1 for each, within the same model type and version, plus v2 − v1. |
| Stratum weights | Frame cells ÷ drawn cells, from labeling_sample.json. They aren't changed for cells marked Unsure. |
| U-Net context | Each block is predicted whole with 32 cells of context, as validation tiles were. |

The pass stops, without printing a score, if a label is missing or invalid, if the key or a frozen model has changed, if the
code has uncommitted edits, or if a result file already exists.

## Steps

1. Finish labeling and save the file as `data/models/labels.csv`.
2. `python scripts/score_heldout.py --check`
3. `python scripts/score_heldout.py`, once. It writes `heldout_scores.json`. Commit it.
4. `python scripts/site_data.py`. The results table on the site switches to the held-out scores.
5. Update the text around the table, the "Sealed" figure at the top of the page, and the README.
