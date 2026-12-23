"""Everything that touches the frozen models: file locations, hash checks, overwrite guards, and prediction code.

The models and the labeling key are not in git and cannot be remade (README, "Cannot be regenerated"), so:
  refuse_retrain()      call at the top of any script that writes a model file; stops if the frozen manifests exist
  refuse_overwrite()    call in any script that writes another file the manifests list; stops if that file is there
  check_labeling_key()  stops if the labeling key is missing or no longer matches its committed sha256
  verify_models()       stops unless every file in both manifests is present and unchanged
Prediction (gbm_scores, unet_scores) repeats what train_gbm*.py, train_unet*.py and val_compare.py do, for a region file
written by features.py. All paths are relative to `root`, the repository root, so the tests can run on a synthetic copy."""
import hashlib
import json
from pathlib import Path

import numpy as np

KEY = "data/models/labeling_key.csv"
KEY_SHA = "docs/models/labeling_key.sha256"
MANIFESTS = {"v1": "docs/models/frozen_manifest.json", "v2": "docs/models/frozen_manifest_v2.json"}
TRAIN_REPORT = {"v1": "docs/models/train_gbm.json", "v2": "docs/models/train_gbm_v2.json"}
ARMS = ("C", "D", "E")
SEEDS = range(5)
POLS = {"t76": ("HH", "HV"), "t55": ("HH", "HV"), "o19": ("VV", "VH"), "o92": ("VV", "VH")}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf8"))


# ---- guards
def refuse_retrain(version, root="."):
    """The frozen models are the pre-registered experiment. Rerunning a training script would replace them, and its report."""
    if (Path(root) / MANIFESTS[version]).exists():
        raise SystemExit(f"Stopped: the {version} models are frozen ({MANIFESTS[version]}) and this script would write over them and "
                         f"their training report. To train something new, copy the script and give it a new output folder and report.")


def refuse_overwrite(*paths, root="."):
    """The scoring pass needs these files byte for byte. Rebuilding a missing one is fine; the pass then checks its hash."""
    for p in paths:
        if (Path(root) / p).exists() and p in model_files(root):
            raise SystemExit(f"Stopped: {p} is hashed in the frozen manifests, and the scoring pass needs it unchanged. "
                             f"To rebuild it, move the old file somewhere safe first.")


def check_labeling_key(root="."):
    """Returns the committed hash, or None if no key has ever been committed (the only time a new key may be drawn)."""
    root = Path(root)
    if not (root / KEY_SHA).exists():
        return None
    want = (root / KEY_SHA).read_text().split()[0]
    if not (root / KEY).exists():
        raise SystemExit(f"Stopped: {KEY} is missing, but its hash is committed in {KEY_SHA}. Restore it from a backup. "
                         f"Drawing a new key would orphan the labeling images and every label made so far.")
    if sha256(root / KEY) != want:
        raise SystemExit(f"Stopped: {KEY} does not match the hash committed in {KEY_SHA}. Restore the original from a backup.")
    return want


def model_files(root="."):
    """{path on disk: sha256} for both versions. v1 was renamed from data/models/frozen/ after its manifest was written."""
    out = {}
    for v, m in MANIFESTS.items():
        for p, meta in load_json(Path(root) / m)["files"].items():
            out[p.replace("data/models/frozen/", f"data/models/{v}/")] = meta["sha256"]
    return out


def verify_models(root="."):
    files = model_files(root)
    bad = [p for p, h in files.items() if not (Path(root) / p).exists() or sha256(Path(root) / p) != h]
    if bad:
        raise SystemExit(f"Stopped: {len(bad)} of {len(files)} frozen model files are missing or changed, first: {bad[0]}")
    return len(files)


# ---- prediction on one region file (features_heldout.h5 or features_tip.h5)
def simple_scores(f):
    """Threshold arms, in dB: A and B are NaN-aware means of two orbits; A76 is track 76 alone (design.md section 6)."""
    g = lambda n: f[n][()]
    with np.errstate(invalid="ignore"):
        return {"A": np.nanmean(np.stack([g("t76_HV_diff"), g("t55_HV_diff")]), 0), "A76": g("t76_HV_diff"),
                "B": np.nanmean(np.stack([g("o19_VH_diff"), g("o92_VH_diff")]), 0)}


def gbm_scores(f, version, arm, rows, cols, root="."):
    """(5 seeds, cells) damage probabilities at the given cells of the region file."""
    import lightgbm as lgb
    feats = load_json(Path(root) / TRAIN_REPORT[version])["gbm"][arm]["features"]
    X = np.stack([f[n][()][rows, cols] for n in feats], 1).astype("float32")
    return np.stack([lgb.Booster(model_file=str(Path(root) / f"data/models/{version}/gbm_{arm}_seed{s}.txt")).predict(X) for s in SEEDS])


def make_unet(channels):
    """Same layers and parameter names as the U-Net in train_unet.py, so its saved weights load."""
    import torch
    import torch.nn as nn

    class Block(nn.Sequential):
        def __init__(self, i, o):
            super().__init__(nn.Conv2d(i, o, 3, padding=1), nn.BatchNorm2d(o), nn.ReLU(inplace=True),
                             nn.Conv2d(o, o, 3, padding=1), nn.BatchNorm2d(o), nn.ReLU(inplace=True))

    class UNet(nn.Module):
        def __init__(self, cin):
            super().__init__()
            self.e1, self.e2, self.e3, self.pool = Block(cin, 32), Block(32, 64), Block(64, 128), nn.MaxPool2d(2)
            self.u2, self.d2 = nn.ConvTranspose2d(128, 64, 2, 2), Block(128, 64)
            self.u1, self.d1 = nn.ConvTranspose2d(64, 32, 2, 2), Block(64, 32)
            self.out = nn.Conv2d(32, 1, 1)

        def forward(self, x):
            a = self.e1(x)
            b = self.e2(self.pool(a))
            y = self.d2(torch.cat([self.u2(self.e3(self.pool(b))), b], 1))
            return self.out(self.d1(torch.cat([self.u1(y), a], 1)))[:, 0]

    return UNet(channels)


def unet_input(f, norm):
    """Channel stack in training order: standardized layers (NaN -> 0), one validity channel per orbit, HAND, NLCD one-hot."""
    chans = []
    for n in norm["channels"]:
        if n.endswith("_valid"):
            g = n[:-len("_valid")]
            c = np.all([np.isfinite(f[f"{g}_{p}_{k}"][()]) for p in POLS[g] for k in ("pre", "post", "diff")], 0)
        elif n.startswith("nlcd_"):
            c = f["nlcd"][()] == int(n[-1])
        else:
            mu, sd = norm["norm"][n]
            c = np.nan_to_num((f[n][()] - mu) / sd, nan=0.0)
        chans.append(c.astype("float16"))
    return np.stack(chans).astype("float32")


def unet_scores(f, version, arm, rows, cols, root="."):
    """(5 seeds, cells). The block is predicted whole with 32 cells of context, as the validation tiles were."""
    import torch
    norm = load_json(Path(root) / f"data/models/{version}/unet_norm_{arm}.json")
    rr, cc = np.nonzero(f["block"][()])
    r0, c0 = max(0, rr.min() - 32), max(0, cc.min() - 32)
    x = unet_input(f, norm)[:, r0:rr.max() + 33, c0:cc.max() + 33]
    x = np.pad(x, ((0, 0), (0, -x.shape[1] % 4), (0, -x.shape[2] % 4)))
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    out = []
    for s in SEEDS:
        net = make_unet(x.shape[0])
        net.load_state_dict(torch.load(Path(root) / f"data/models/{version}/unet_{arm}_seed{s}.pt", map_location="cpu", weights_only=True))
        net.eval().to(dev)
        with torch.no_grad():
            out.append(torch.sigmoid(net(torch.from_numpy(x)[None].to(dev)))[0].cpu().numpy()[rows - r0, cols - c0])
    return np.stack(out)
