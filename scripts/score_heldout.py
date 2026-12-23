"""The single held-out scoring pass (docs/models/design.md section 7, Amendments 1 and 2).

  python scripts/score_heldout.py --check   test every precondition; prints no score and nothing about the labels
  python scripts/score_heldout.py --run     run the pass, once, and write docs/models/heldout_scores.json

Each cell's scores also go to data/models/heldout_cells.csv (not in git), so a later question doesn't need a second pass.

Two label files go in data/models/ (columns id, label, labeled_at). docs/models/labels.json holds their hashes and says who labeled what:
  labels.csv         all 550 cells: John's labels in the aerial tip (primary), Claude Opus 5.6's in the held-out block
  labels_second.csv  the 400 held-out cells again, by Claude Opus 5.5
The pass stops, without scoring, if a label is missing, an id or label is unknown, a label file, the key or any frozen model
has changed, the scoring code has uncommitted edits, a score is NaN, or the output file already exists.

Where the design leaves a detail open, docs/models/scoring.md says what this script does. Settle those before scoring."""
import argparse
import csv
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import frozen as Z

LABELS, SECOND, LABEL_INFO = "data/models/labels.csv", "data/models/labels_second.csv", "docs/models/labels.json"
OUT, CELLS = "docs/models/heldout_scores.json", "data/models/heldout_cells.csv"
REGIONS, DOMAINS = ("tip", "heldout"), ("upland", "wetland")   # the tip is primary (Amendment 2)
TILE_M, N_BOOT, BOOT_SEED = 2000.0, 2000, 2026
CONTRASTS = (("E", "C"), ("E", "D"), ("C", "A"), ("D", "B"), ("C", "D"), ("A", "B"))
KINDS = ("GBM", "U-Net")


# ---- statistics
def auc_many(score, y, W):
    """AUC under each row of weights W (resamples x cells); NaN where a resample has only one class. Ties count half."""
    pos, neg = score[y], score[~y]
    K = (pos[:, None] > neg[None]) + 0.5 * (pos[:, None] == neg[None])
    wp, wn = W[:, y], W[:, ~y]
    den = wp.sum(1) * wn.sum(1)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(den > 0, ((wp @ K) * wn).sum(1) / den, np.nan)


def f1_many(score, thr, y, W):
    p = score > thr
    den = W @ p + W @ y
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where((W @ y > 0) & (W @ ~y > 0), 2 * (W @ (p & y)) / den, np.nan)   # one class only: dropped, as for AUC


def tile_draws(east, north, n=N_BOOT, seed=BOOT_SEED):
    """How often each cell appears in each resample, drawing whole 2 km tiles with replacement. east and north are meters
    from the block's west and south edges."""
    tid = np.floor(east / TILE_M).astype(int) * 10_000 + np.floor(north / TILE_M).astype(int)
    _, inv = np.unique(tid, return_inverse=True)
    k = inv.max() + 1
    rng = np.random.default_rng(seed)
    return np.stack([np.bincount(rng.integers(0, k, k), minlength=k) for _ in range(n)])[:, inv].astype(float), int(k)


def ci(v):
    ok = v[np.isfinite(v)]
    return [round(float(q), 4) for q in np.percentile(ok, [2.5, 97.5])] if ok.size else None


# ---- inputs
def read_labels(root, path, ids):
    """{id: label} for exactly these ids, from a file that matches its committed hash."""
    if not (root / path).exists():
        raise SystemExit(f"Stopped: {path} is missing")
    labels = {}
    for r in csv.DictReader(open(root / path, newline="", encoding="utf-8-sig")):
        if r["label"] not in ("damaged", "intact", "unsure"):
            raise SystemExit(f"Stopped: unknown label '{r['label']}' for cell {r['id']}")
        if r["id"] in labels:
            raise SystemExit(f"Stopped: cell {r['id']} appears twice in {path}")
        labels[r["id"]] = r["label"]
    if set(labels) - ids:
        raise SystemExit(f"Stopped: {len(set(labels) - ids)} ids in {path} are not cells it should cover")
    if ids - set(labels):
        raise SystemExit(f"Stopped: {len(ids - set(labels))} of {len(ids)} cells have no label yet in {path}")
    if Z.sha256(root / path) != Z.load_json(root / LABEL_INFO)["files"][path]["sha256"]:
        raise SystemExit(f"Stopped: {path} does not match its hash in {LABEL_INFO}, so it isn't the file that was locked")
    return labels


def read_rows(root):
    """The key's rows with "label" (tip: John, held-out: Opus 5.6) and, in the held-out block, "label_second" (Opus 5.5)."""
    key = list(csv.DictReader(open(root / Z.KEY, newline="")))
    first = read_labels(root, LABELS, {r["id"] for r in key})
    second = read_labels(root, SECOND, {r["id"] for r in key if r["region"] == "heldout"})
    for r in key:
        r["label"], r["label_second"] = first[r["id"]], second.get(r["id"], "")
    return key


def check(root):
    import h5py
    import lightgbm  # noqa: F401  (needed by the pass, so find out now)
    import torch  # noqa: F401
    if (root / OUT).exists():
        raise SystemExit(f"Stopped: {OUT} exists, so the held-out pass has been run. It is run once.")
    if Z.check_labeling_key(root) is None:
        raise SystemExit(f"Stopped: {Z.KEY_SHA} is missing")
    n = Z.verify_models(root)
    sample = Z.load_json(root / "docs/models/labeling_sample.json")
    rows = read_rows(root)
    if set(thresholds(root)) != ARM_NAMES:
        raise SystemExit("Stopped: a frozen threshold is missing")
    for reg in REGIONS:
        with h5py.File(root / f"data/models/features_{reg}.h5", "r") as f:
            sel = [r for r in rows if r["region"] == reg]
            r_, c_ = (np.array([int(r[k]) for r in sel]) - int(f.attrs[a]) for k, a in (("row", "row0"), ("col", "col0")))
            if not f["block"][()][r_, c_].all():
                raise SystemExit(f"Stopped: some {reg} cells in the key fall outside the block of features_{reg}.h5")
            for k, v in Z.simple_scores(f).items():
                stop_on_nan(k, v[r_, c_])
        for d in DOMAINS:
            for m, nm in (("1", "in"), ("0", "out")):
                got = sum(r["region"] == reg and r["domain"] == d and r["in_s2_mask"] == m for r in rows)
                if got != sample[f"{reg} {d} {nm}"]["drawn"]:
                    raise SystemExit(f"Stopped: {reg} {d} {nm} has {got} cells in the key, not {sample[f'{reg} {d} {nm}']['drawn']}")
    return rows, sample, n


def commit(root):
    git = lambda *a: subprocess.run(["git", "-C", str(root), *a], capture_output=True, text=True, check=True).stdout.strip()
    if git("status", "--porcelain", "--", "scripts", "docs/models"):
        raise SystemExit("Stopped: commit the changes in scripts/ and docs/models/ first, so the scores trace to a commit.")
    return git("rev-parse", "HEAD")


def stop_on_nan(arm, s):
    # design.md section 2 says both blocks have full coverage, so a gap means a wrong or damaged file
    if not np.isfinite(s).all():
        raise SystemExit(f"Stopped: {arm} has no score for {int((~np.isfinite(s)).sum())} labeled cells")


# ---- the pass
ARM_NAMES = {"A", "A76", "B"} | {f"{v} {k} {a}" for v in Z.MANIFESTS for k in KINDS for a in Z.ARMS}


def thresholds(root):
    j = lambda p: Z.load_json(root / "data/models" / p)
    t = {k: v["threshold_dB"] for k, v in j("v1/thresholds_simple.json").items()}
    for v in Z.MANIFESTS:
        for kind, name in zip(KINDS, ("gbm", "unet")):
            t.update({f"{v} {kind} {a}": x for a, x in j(f"{v}/thresholds_{name}.json").items()})
    return t


def region_scores(f, rows, root):
    """{arm: score per cell} and {arm: per-seed scores}, at the labeled cells."""
    r, c = np.array([int(q["row"]) for q in rows]) - int(f.attrs["row0"]), np.array([int(q["col"]) for q in rows]) - int(f.attrs["col0"])
    S = {k: v[r, c] for k, v in Z.simple_scores(f).items()}
    seeds = {}
    for v in Z.MANIFESTS:
        for a in Z.ARMS:
            seeds[f"{v} GBM {a}"] = Z.gbm_scores(f, v, a, r, c, root)
            seeds[f"{v} U-Net {a}"] = Z.unet_scores(f, v, a, r, c, root)
    S.update({k: s.mean(0) for k, s in seeds.items()})
    for k, s in S.items():
        stop_on_nan(k, s)
    return S, seeds


def place(f, rows):
    """Meters east and north of the block's west and south edges, for each labeled cell."""
    rr, cc = np.nonzero(f["block"][()])
    r, c = np.array([int(q["row"]) for q in rows]) - int(f.attrs["row0"]), np.array([int(q["col"]) for q in rows]) - int(f.attrs["col0"])
    return (c - cc.min() + 0.5) * 30.0, (rr.max() - r + 0.5) * 30.0


def pairs():
    out = []
    for v in Z.MANIFESTS:
        for kind in KINDS:
            name = lambda a: a if a in "AB" else f"{v} {kind} {a}"
            out += [(name(a), name(b)) for a, b in CONTRASTS if (a, b) != ("A", "B")]
    return out + [("A", "B")] + [(f"v2 {k} {a}", f"v1 {k} {a}") for k in KINDS for a in Z.ARMS]


def summarize(rows, S, seeds, thr, weights, east, north, labels="label"):
    """One region and domain: every arm and contrast, unweighted and stratum-weighted."""
    lab = np.array([r[labels] for r in rows])
    keep = lab != "unsure"
    y, mask = lab[keep] == "damaged", np.array([r["in_s2_mask"] == "1" for r in rows])[keep]
    out = {"n_damaged": int(y.sum()), "n_intact": int((~y).sum()), "n_unsure": int((~keep).sum())}
    if not y.any() or y.all():
        return {**out, "note": "only one class was labeled, so no score is defined"}
    B, out["n_tiles"] = tile_draws(east[keep], north[keep])
    same = lambda W: W @ (mask == y) / W.sum(1)
    for wname, w in (("unweighted", np.ones(y.size)), ("stratum_weighted", weights[keep])):
        point, boot = {}, {}
        for k, s in S.items():
            for m, fn in (("auc", lambda W, s=s: auc_many(s[keep], y, W)), ("f1", lambda W, s=s, k=k: f1_many(s[keep], thr[k], y, W))):
                point[k, m], boot[k, m] = float(fn(w[None])[0]), fn(B * w)
        out[wname] = {
            "s2_mask_agreement": {m: {"value": round(float(fn(w[None])[0]), 4), "ci95": ci(fn(B * w))}
                                  for m, fn in (("share_same", same), ("f1", lambda W: f1_many(mask * 1.0, 0.5, y, W)))},
            "arms": {k: {m: {"value": round(point[k, m], 4), "ci95": ci(boot[k, m])} for m in ("auc", "f1")} for k in S},
            "contrasts": {f"{a} - {b}": {m: {"diff": round(point[a, m] - point[b, m], 4), "ci95": ci(boot[a, m] - boot[b, m])} for m in ("auc", "f1")}
                          for a, b in pairs()}}
        out["resamples_dropped_one_class"] = int(np.isnan(boot["A", "auc"]).sum())
    one = np.ones((1, y.size))
    out["per_seed"] = {k: {"auc": [round(float(auc_many(s[keep], y, one)[0]), 4) for s in v],
                           "f1_at_arm_threshold": [round(float(f1_many(s[keep], thr[k], y, one)[0]), 4) for s in v]} for k, v in seeds.items()}
    return out


def run(root, head=None):
    import h5py
    rows, sample, n_files = check(root)
    thr = thresholds(root)
    res = {"scored_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "commit": head, "labels": Z.load_json(root / LABEL_INFO), "primary": "tip, unweighted",
           "key_sha256": Z.sha256(root / Z.KEY), "model_files_verified": n_files, "thresholds": thr,
           "bootstrap": {"tile_m": TILE_M, "resamples": N_BOOT, "seed": BOOT_SEED, "interval": "percentile 95%"}, "results": {}}
    cells = []
    for reg in REGIONS:
        sel = [r for r in rows if r["region"] == reg]
        with h5py.File(root / f"data/models/features_{reg}.h5", "r") as f:
            S, seeds = region_scores(f, sel, root)
            east, north = place(f, sel)
        cells += [{**{k: r[k] for k in ("id", "region", "domain", "in_s2_mask", "label", "label_second")}, **{k: float(s[j]) for k, s in S.items()},
                   **{f"{k} seed{i}": float(v[i, j]) for k, v in seeds.items() for i in Z.SEEDS}} for j, r in enumerate(sel)]
        for d in DOMAINS:
            i = np.array([r["domain"] == d for r in sel])
            sub = [r for r in sel if r["domain"] == d]
            st = [sample[f"{reg} {d} {'in' if r['in_s2_mask'] == '1' else 'out'}"] for r in sub]
            args = (sub, {k: s[i] for k, s in S.items()}, {k: s[:, i] for k, s in seeds.items()}, thr,
                    np.array([q["frame_cells"] / q["drawn"] for q in st]), east[i], north[i])
            res["results"][f"{reg} | {d}"] = summarize(*args)
            if reg == "heldout":
                res["results"][f"{reg} | {d} | second labeler"] = summarize(*args, labels="label_second")
    with open(root / OUT, "x", encoding="utf8") as fh:   # "x": never overwrite an earlier pass
        json.dump(res, fh, indent=1)
    with open(root / CELLS, "w", newline="", encoding="utf8") as fh:
        w = csv.DictWriter(fh, list(cells[0]))
        w.writeheader()
        w.writerows(cells)
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="The single held-out scoring pass. See docs/models/scoring.md.", allow_abbrev=False)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--check", action="store_true", help="test every precondition; prints no score")
    g.add_argument("--run", action="store_true", help="run the pass. It can be run once")
    args, root = ap.parse_args(), Path(".")
    head = commit(root)
    if args.check:
        rows, _, n = check(root)
        print(f"Ready: {len(rows)} cells labeled, the key and both label files match their hashes, {n} model files match their hashes, both feature files line up with the key.")
    else:
        res = run(root, head)
        for k, v in res["results"].items():
            print(k, {a: r["auc"]["value"] for a, r in v.get("unweighted", {}).get("arms", {}).items()} or v["note"])
        print(f"Wrote {OUT}. Next: docs/models/scoring.md, step 4.")
