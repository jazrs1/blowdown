"""Copy the files that can't be remade into one zip, and check the copy.
  python scripts/backup_local.py D:/backups        any folder outside this project: a USB drive, or a synced cloud folder
It holds everything the held-out scoring pass needs (frozen models, labeling key, the two region files, labels if present),
so the pass can also be run on another computer: unzip it at the root of a clone. The zip contains the labeling key, so keep
it private, and don't open the key before labeling is done."""
import hashlib
import sys
import zipfile
from datetime import datetime
from pathlib import Path

import frozen as Z


def files(root):
    out = list(Z.model_files(root)) + [Z.KEY, "data/models/features_heldout.h5", "data/models/features_tip.h5"]
    missing = [p for p in out if not (root / p).exists()]
    if missing:
        raise SystemExit(f"Stopped: {len(missing)} files are missing, first: {missing[0]}")
    return out + [p for p in ("data/models/labels.csv", "data/models/split.npz", "data/models/labels_v2.npz", "data/regions_30.npz") if (root / p).exists()]


def main(dest, root=Path(".")):
    if not dest.is_dir() or root.resolve() in (dest.resolve(), *dest.resolve().parents):
        raise SystemExit("Give an existing folder outside this project")
    if Z.check_labeling_key(root) is None:
        raise SystemExit("Stopped: no labeling key hash is committed")
    Z.verify_models(root)
    todo, out = files(root), dest / f"blowdown-backup-{datetime.now():%Y-%m-%d-%H%M}.zip"
    with zipfile.ZipFile(out, "x", zipfile.ZIP_DEFLATED) as z:
        for p in todo:
            z.write(root / p, p)
    with zipfile.ZipFile(out) as z:
        for p in todo:
            if hashlib.sha256(z.read(p)).hexdigest() != Z.sha256(root / p):
                raise SystemExit(f"Stopped: {p} does not match in the zip. Try again.")
    print(f"{out}: {len(todo)} files, {out.stat().st_size / 1e6:.0f} MB, all checked")
    return out


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]))
