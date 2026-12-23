"""The held-out pass on a small synthetic copy of the repository. No real label, key, model or held-out pixel is read."""
import csv
import hashlib
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import frozen as Z
import score_heldout as S

REPO = Path(__file__).parents[1]
RADAR = [f"{g}_{p}_{k}" for g, ps in Z.POLS.items() for p in ps for k in ("pre", "post", "diff")]
LAYERS = {"C": RADAR[:12], "D": RADAR[12:], "E": RADAR}


def write(p, text):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf8")


def lock(root):
    write(root / S.LABEL_INFO, json.dumps({"files": {p: {"sha256": Z.sha256(root / p)} for p in (S.LABELS, S.SECOND)}}))


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    """Fake region files, tiny LightGBM models, untrained U-Nets, a key and labels, with manifests in the real format."""
    h5py, lgb, torch = pytest.importorskip("h5py"), pytest.importorskip("lightgbm"), pytest.importorskip("torch")
    root, rng = tmp_path_factory.mktemp("repo"), np.random.default_rng(0)
    (root / "data/models/v1").mkdir(parents=True), (root / "data/models/v2").mkdir()
    rows, sample = [], {}
    for reg, (row0, col0), n in (("heldout", (500, 300), 25), ("tip", (1200, 700), 12)):
        shape = (206, 238)   # 1-cell trim leaves multiples of 4, as the U-Net needs
        block = np.zeros(shape, bool)
        block[33:-33, 33:-33] = True
        damage = rng.random(shape) < 0.5
        with h5py.File(root / f"data/models/features_{reg}.h5", "w") as f:
            for nm in RADAR:
                a = rng.normal(size=shape) + (2.0 * damage if nm == "t76_HV_diff" else 0)
                a[:5] = np.nan
                for suffix in ("", "_m3", "_m7"):
                    f[nm + suffix] = a.astype("float32")
            f["hand"], f["nlcd"], f["block"] = rng.random(shape).astype("float32"), rng.integers(1, 5, shape).astype("float32"), block
            f.attrs.update(row0=row0, col0=col0)
        for d in S.DOMAINS:
            for m in (1, 0):
                pick = rng.choice(np.flatnonzero(block & (damage == bool(m))), n, replace=False)
                sample[f"{reg} {d} {'in' if m else 'out'}"] = {"frame_cells": 1000 if m else 3000, "drawn": n}
                for i in pick:
                    r, c = np.unravel_index(i, shape)
                    rows.append({"region": reg, "domain": d, "in_s2_mask": m, "row": r + row0, "col": c + col0, "x": 30.0 * c, "y": -30.0 * r, "id": f"{len(rows):08x}"})
    with open(root / Z.KEY, "w", newline="") as fh:
        w = csv.DictWriter(fh, list(rows[0])); w.writeheader(); w.writerows(rows)
    write(root / Z.KEY_SHA, Z.sha256(root / Z.KEY) + "  " + Z.KEY + "\n")
    write(root / "docs/models/labeling_sample.json", json.dumps(sample))
    write(root / S.LABELS, "id,label,labeled_at\n" + "".join(f"{r['id']},{'unsure' if i % 20 == 7 else 'damaged' if r['in_s2_mask'] else 'intact'},t\n" for i, r in enumerate(rows)))
    write(root / S.SECOND, "id,label,labeled_at\n" + "".join(f"{r['id']},{'intact' if r['in_s2_mask'] else 'damaged'},t\n" for r in rows if r["region"] == "heldout"))
    lock(root)
    for v in ("v1", "v2"):
        out, report = root / f"data/models/{v}", {}
        for a, base in LAYERS.items():
            feats = base + [f"{n}_m3" for n in base] + [f"{n}_m7" for n in base] + ["hand", "nlcd"]
            report[a] = {"features": feats}
            X, y = rng.normal(size=(300, len(feats))), rng.random(300) < 0.5
            names = [x for g in Z.POLS if any(n.startswith(g) for n in base) for x in [n for n in base if n.startswith(g)] + [f"{g}_valid"]] + ["hand"] + [f"nlcd_{k}" for k in (1, 2, 3, 4)]
            write(out / f"unet_norm_{a}.json", json.dumps({"channels": names, "norm": {n: [0.1, 1.5] for n in base + ["hand"]}}))
            for s in Z.SEEDS:
                lgb.train({"objective": "binary", "verbose": -1, "seed": s}, lgb.Dataset(X, y), 3).save_model(str(out / f"gbm_{a}_seed{s}.txt"))
                torch.manual_seed(s)
                torch.save(Z.make_unet(len(names)).state_dict(), out / f"unet_{a}_seed{s}.pt")
        for t in ("gbm", "unet"):
            write(out / f"thresholds_{t}.json", json.dumps(dict.fromkeys("CDE", 0.5)))
        write(root / Z.TRAIN_REPORT[v], json.dumps({"gbm": report}))
    write(root / "data/models/v1/thresholds_simple.json", json.dumps({k: {"threshold_dB": 1.0} for k in ("A", "A76", "B")}))
    for v, m in Z.MANIFESTS.items():
        named = "frozen" if v == "v1" else "v2"   # the real v1 manifest still uses the folder's old name
        files = {f"data/models/{named}/{p.name}": {"sha256": Z.sha256(p)} for p in (root / f"data/models/{v}").iterdir()}
        if v == "v1":   # as in the real one, which also covers the feature files
            files.update({p: {"sha256": Z.sha256(root / p)} for p in ("data/models/features_heldout.h5", "data/models/features_tip.h5")})
        write(root / m, json.dumps({"files": files}))
    return root


def test_pass_runs_once_and_is_complete(world):
    res = S.run(world, "test")
    assert set(res["results"]) == {"heldout | upland", "heldout | wetland", "tip | upland", "tip | wetland",
                                   "heldout | upland | second labeler", "heldout | wetland | second labeler"}
    assert list(res["results"])[0].startswith("tip")
    r = res["results"]["heldout | upland"]
    assert set(r["unweighted"]["arms"]) == {"A", "A76", "B"} | {f"{v} {k} {a}" for v in ("v1", "v2") for k in S.KINDS for a in "CDE"}
    assert len(r["unweighted"]["contrasts"]) == 4 * 5 + 1 + 6
    assert r["n_damaged"] + r["n_intact"] + r["n_unsure"] == 50 and r["n_unsure"] > 0
    assert r["unweighted"]["arms"]["A76"]["auc"]["value"] > 0.8      # the one layer that carries the fake signal
    assert abs(r["unweighted"]["arms"]["B"]["auc"]["value"] - 0.5) < 0.25
    assert r["unweighted"]["s2_mask_agreement"]["share_same"] == {"value": 1.0, "ci95": [1.0, 1.0]}
    second = res["results"]["heldout | upland | second labeler"]            # the fake second labeler says the opposite
    assert second["n_unsure"] == 0 and second["unweighted"]["s2_mask_agreement"]["share_same"]["value"] == 0.0
    assert second["unweighted"]["arms"]["A76"]["auc"]["value"] < 0.2
    assert {len(v) for s in r["per_seed"].values() for v in s.values()} == {5}
    cells = list(csv.DictReader(open(world / S.CELLS)))
    assert len(cells) == 148 and len(cells[0]) == 6 + 15 + 12 * 5 and {c["label_second"] for c in cells if c["region"] == "tip"} == {""}
    y = np.array([c["label"] == "damaged" for c in cells if c["region"] == "heldout" and c["domain"] == "upland" and c["label"] != "unsure"])
    s = np.array([float(c["A76"]) for c in cells if c["region"] == "heldout" and c["domain"] == "upland" and c["label"] != "unsure"])
    assert round(S.auc_many(s, y, np.ones((1, y.size)))[0], 4) == r["unweighted"]["arms"]["A76"]["auc"]["value"]
    with pytest.raises(SystemExit, match="run once"):
        S.run(world, "again")
    (world / S.OUT).unlink()


def test_stops_on_missing_or_bad_labels(world):
    p, good = world / S.LABELS, (world / S.LABELS).read_text()
    for text, msg in ((good.rsplit("\n", 2)[0] + "\n", "no label yet"), (good.replace("damaged", "dmg", 1), "unknown label"),
                      (good + "ffffffff,intact,t\n", "not cells it should cover"), (good + good.splitlines()[1] + "\n", "appears twice")):
        p.write_text(text)
        with pytest.raises(SystemExit, match=msg):
            S.check(world)
    p.write_text(good.replace("damaged", "intact", 1))   # a valid file, but not the one that was locked
    with pytest.raises(SystemExit, match="isn't the file that was locked"):
        S.check(world)
    p.write_text(good)
    q, second = world / S.SECOND, (world / S.SECOND).read_text()
    tip = next(r["id"] for r in csv.DictReader(open(world / Z.KEY)) if r["region"] == "tip")
    q.write_text(second + f"{tip},intact,t\n")          # the second labeler has no say in the tip
    with pytest.raises(SystemExit, match="not cells it should cover"):
        S.check(world)
    q.write_text(second)
    S.check(world)


def test_stops_when_key_or_model_changed(world):
    for path, msg in ((Z.KEY, "does not match the hash"), ("data/models/v2/gbm_C_seed0.txt", "missing or changed")):
        p = world / path
        good = p.read_bytes()
        p.write_bytes(good + b"\n")
        with pytest.raises(SystemExit, match=msg):
            S.check(world)
        p.write_bytes(good)


def test_check_finds_a_cell_without_a_score(world):
    import h5py
    p = world / "data/models/features_heldout.h5"
    good, manifest = p.read_bytes(), (world / Z.MANIFESTS["v1"]).read_text()
    old = Z.sha256(p)
    with h5py.File(p, "r+") as f:
        f["t76_HV_diff"][...] = np.nan
    (world / Z.MANIFESTS["v1"]).write_text(manifest.replace(old, Z.sha256(p)))
    with pytest.raises(SystemExit, match="A76 has no score"):
        S.check(world)
    p.write_bytes(good), (world / Z.MANIFESTS["v1"]).write_text(manifest)


def test_pass_needs_an_explicit_run():
    for args in ([], ["--chekc"], ["--check", "--run"]):
        r = subprocess.run([sys.executable, REPO / "scripts/score_heldout.py", *args], cwd=REPO, capture_output=True, text=True)
        assert r.returncode == 2 and "usage" in r.stderr


def test_one_class_resamples_have_no_score():
    y, s = np.array([True, True, False]), np.array([0.9, 0.8, 0.1])
    W = np.array([[1.0, 1, 0], [0, 0, 1], [1, 0, 1]])
    assert np.isnan(S.auc_many(s, y, W)).tolist() == np.isnan(S.f1_many(s, 0.5, y, W)).tolist() == [True, True, False]


def test_unet_scores_land_on_the_right_cells(world):
    """Predicting from a crop must give the same value at a cell as predicting the whole array: catches an offset error."""
    import h5py
    import torch
    with h5py.File(world / "data/models/features_heldout.h5", "r") as f:
        r, c = np.array([40, 100, 170]), np.array([35, 120, 200])
        got = Z.unet_scores(f, "v1", "E", r, c, world)[0]
        x = Z.unet_input(f, Z.load_json(world / "data/models/v1/unet_norm_E.json"))[:, 1:-1, 1:-1]
        net = Z.make_unet(x.shape[0])
        net.load_state_dict(torch.load(world / "data/models/v1/unet_E_seed0.pt", weights_only=True))
        with torch.no_grad():
            want = torch.sigmoid(net.eval()(torch.from_numpy(x)[None]))[0].numpy()[r - 1, c - 1]
    assert np.allclose(got, want, atol=1e-5)


def test_auc_and_f1_match_sklearn():
    m = pytest.importorskip("sklearn.metrics")
    rng = np.random.default_rng(1)
    y, s, w = rng.random(80) < 0.4, np.round(rng.random(80), 1), rng.integers(1, 5, 80).astype(float)
    assert np.isclose(S.auc_many(s, y, w[None])[0], m.roc_auc_score(y, s, sample_weight=w))
    assert np.isclose(S.f1_many(s, 0.45, y, w[None])[0], m.f1_score(y, s > 0.45, sample_weight=w))


def test_guards(tmp_path):
    Z.refuse_retrain("v2", tmp_path)                     # nothing frozen yet: allowed
    assert Z.check_labeling_key(tmp_path) is None        # no key committed yet: allowed
    write(tmp_path / Z.MANIFESTS["v2"], '{"files": {"data/x.npz": {"sha256": "0"}}}')
    write(tmp_path / Z.MANIFESTS["v1"], '{"files": {}}')
    Z.refuse_overwrite("data/x.npz", root=tmp_path)      # listed but missing: may be rebuilt
    write(tmp_path / "data/x.npz", "")
    with pytest.raises(SystemExit, match="hashed in the frozen"):
        Z.refuse_overwrite("data/x.npz", root=tmp_path)
    with pytest.raises(SystemExit, match="frozen"):
        Z.refuse_retrain("v2", tmp_path)
    write(tmp_path / Z.KEY_SHA, hashlib.sha256(b"key").hexdigest() + "  key\n")
    with pytest.raises(SystemExit, match="is missing"):
        Z.check_labeling_key(tmp_path)


def test_every_script_that_writes_models_is_guarded():
    for name in ("train_gbm", "train_unet", "train_gbm_v2", "train_unet_v2"):
        code = (REPO / f"scripts/{name}.py").read_text(encoding="utf8")
        assert 0 < code.find("refuse_retrain(") < code.find("import h5py"), name
    for name in ("features", "regions", "train_split", "labels_v2"):
        code = (REPO / f"scripts/{name}.py").read_text(encoding="utf8")
        assert 0 < code.find("refuse_overwrite(") < code.find("import h5py"), name
    code = (REPO / "scripts/labeling_build.py").read_text(encoding="utf8")
    assert 0 < code.find("check_labeling_key(") < code.find("import h5py")


def test_backup_holds_everything_the_pass_needs(world, tmp_path):
    import backup_local
    with pytest.raises(SystemExit, match="outside this project"):
        backup_local.main(world / "data", world)
    zipfile.ZipFile(backup_local.main(tmp_path, world)).extractall(tmp_path / "clone")
    shutil.copytree(world / "docs/models", tmp_path / "clone/docs/models")   # comes with git
    S.check(tmp_path / "clone")
