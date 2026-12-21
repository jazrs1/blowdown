"""Checks on what the site publishes. Needs only numpy, scipy, Pillow and pytest; runs from a fresh clone in a few seconds."""
import json
import re
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw
from scipy.ndimage import binary_erosion

REPO = Path(__file__).parents[1]
DATA = REPO / "site/data"
sys.path.insert(0, str(REPO / "scripts"))
load = lambda p: json.loads((REPO / p).read_text(encoding="utf8"))


@pytest.mark.skipif((REPO / "docs/models/heldout_scores.json").exists(), reason="the held-out area was unsealed by the scoring pass")
@pytest.mark.parametrize("name", ["nisar_hv.png", "s1_vh.png", "s2_ndvi.png", "damage.png", "s2_before.jpg", "s2_after.jpg"])
def test_sealed_areas_are_blank(name):
    meta = load("site/data/layers.json")
    (south, west), (north, east) = meta["bounds"]
    im = Image.open(DATA / name)
    assert list(im.size) == meta["size"]
    merc = lambda lat: np.log(np.tan(np.pi / 4 + np.radians(lat) / 2))
    areas = load("site/data/heldout.geojson")["features"]
    assert len(areas) == 2
    for f in areas:
        lon, lat = np.array(f["geometry"]["coordinates"][0]).T
        px = np.c_[(lon - west) / (east - west) * im.width, (merc(north) - merc(lat)) / (merc(north) - merc(south)) * im.height]
        mask = Image.new("1", im.size)
        ImageDraw.Draw(mask).polygon([tuple(p) for p in px], fill=1)
        inside = binary_erosion(np.asarray(mask), iterations=2 if name.endswith("png") else 9)   # JPEG blocks blur the edge
        assert inside.sum() > 50_000
        if name.endswith("png"):
            assert not np.asarray(im.convert("RGBA"))[..., 3][inside].any()
        else:
            assert np.abs(np.asarray(im.convert("RGB")).astype(int)[inside] - 158).max() <= 8


def test_chart_and_result_numbers_match_the_reports(monkeypatch):
    monkeypatch.chdir(REPO)
    import site_data
    assert load("site/data/charts.json") == json.loads(json.dumps(site_data.charts()))
    assert load("site/data/results.json") == json.loads(json.dumps(site_data.results()))


def test_labeling_page_is_built_from_the_template_and_complete():
    page, template = ((REPO / p).read_text(encoding="utf8") for p in ("labeling/index.html", "scripts/labeling_template.html"))
    cells = re.search(r"const CELLS = (\[.*?\]);", page, re.S).group(1)
    assert template.replace("/*CELLS*/[]", cells) == page
    cells = json.loads(cells)
    assert len(cells) == len({c["id"] for c in cells}) == 550
    assert {c["img"] for c in cells} == {f"img/{p.name}" for p in (REPO / "labeling/img").iterdir()}
    assert all(set(c) == {"id", "img"} for c in cells)   # nothing that says where a cell is or whether it is in the mask


def test_outside_code_is_pinned():
    code = (REPO / "site/map.js").read_text(encoding="utf8")
    urls = re.findall(r'"(https://cdn[^"]+\.js)", "(sha384-[^"]+)"', code)
    assert len(urls) == 2 and all(re.search(r"@\d+\.\d+\.\d+/", u) for u, _ in urls)
    assert "<script src=\"http" not in (REPO / "site/index.html").read_text(encoding="utf8")
