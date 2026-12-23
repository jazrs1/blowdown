"""The site's own small basemap (site/data/basemap_lines.json): land, state and county lines and town names. The map draws it
first and keeps it when the detailed OpenFreeMap basemap can't load (no WebGL, or their server is down).
Usage: python scripts/basemap_lines.py counties-10m.json
  counties-10m.json is from the us-atlas 3.0.1 npm package (US Census cartographic boundaries):
  https://cdn.jsdelivr.net/npm/us-atlas@3.0.1/counties-10m.json"""
import json
import sys
from collections import defaultdict

from shapely import box, set_precision
from shapely.geometry import LineString, mapping, shape
from shapely.ops import linemerge, unary_union

AREA, WIDE = box(-90.5, 28.9, -83.8, 33.2), box(-104, 24, -70, 40)   # lines; land
PLACES = {"Pensacola": (30.4213, -87.2169), "Crestview": (30.7621, -86.5705),
          "Andalusia": (31.3081, -86.4824), "Brewton": (31.1052, -87.0722), "Evergreen": (31.4335, -86.9569), "Monroeville": (31.5279, -87.3247),
          "Atmore": (31.0238, -87.4939)}   # GeoNames


def main(path):
    T = json.load(open(path))
    (sx, sy), (tx, ty) = T["transform"]["scale"], T["transform"]["translate"]

    def arc(a):
        x = y = 0
        out = []
        for dx, dy in a:
            x, y = x + dx, y + dy
            out.append((x * sx + tx, y * sy + ty))
        return LineString(out)

    arcs = [arc(a) for a in T["arcs"]]
    users = defaultdict(set)   # arc -> the counties on either side of it
    for g in T["objects"]["counties"]["geometries"]:
        for poly in ([g["arcs"]] if g["type"] == "Polygon" else g["arcs"]):
            for ring in poly:
                for i in ring:
                    users[i if i >= 0 else ~i].add(g["id"])
    near = {i for i in users if arcs[i].intersects(AREA)}
    if not near:
        raise SystemExit("no county lines in the study area: wrong file?")
    kinds = {"state": lambda u: len({c[:2] for c in u}) == 2, "county": lambda u: len(u) == 2 and len({c[:2] for c in u}) == 1}
    feats = [{"type": "Feature", "properties": {"kind": "land"}, "geometry": None}]
    for kind, test in kinds.items():
        lines = linemerge(unary_union([arcs[i] for i in near if test(users[i])])).intersection(AREA).simplify(0.002)
        feats.append({"type": "Feature", "properties": {"kind": kind}, "geometry": mapping(set_precision(lines, 0.0001))})
    own = [shape_of(g, arcs) for g in T["objects"]["states"]["geometries"] if any(arcs[i if i >= 0 else ~i].intersects(WIDE) for i in flat(g["arcs"]))]
    land = unary_union(own).intersection(WIDE).simplify(0.004)
    feats[0]["geometry"] = mapping(set_precision(land, 0.0001))
    feats += [{"type": "Feature", "properties": {"kind": "place", "name": n}, "geometry": {"type": "Point", "coordinates": [lo, la]}} for n, (la, lo) in PLACES.items()]
    json.dump({"type": "FeatureCollection", "features": feats}, open("site/data/basemap_lines.json", "w"), separators=(",", ":"))


def flat(a):
    return [i for x in a for i in flat(x)] if isinstance(a, list) else [a]


def shape_of(g, arcs):
    def ring(r):
        pts = []
        for i in r:
            c = list(arcs[i if i >= 0 else ~i].coords)
            pts += (c if i >= 0 else c[::-1])[1 if pts else 0:]
        return pts
    polys = [g["arcs"]] if g["type"] == "Polygon" else g["arcs"]
    return shape({"type": "MultiPolygon", "coordinates": [r for r in ([q for q in map(ring, p) if len(q) > 3] for p in polys) if r]}).buffer(0)


if __name__ == "__main__":
    main(sys.argv[1])
