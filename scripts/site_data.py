"""Numbers for the site's charts and results table, copied from the committed reports so that each one traces to a file:
  site/data/charts.json   from docs/site/site_numbers.json, docs/wind/wind.json and docs/wind/wind_both.json
  site/data/results.json  from docs/models/val_compare.json, plus docs/models/heldout_scores.json once the scoring pass has run
Run after any of those change. tests/test_site.py fails if the site's copies are out of date."""
import json
from pathlib import Path

DOC, OUT = Path("docs"), Path("site/data")
load = lambda p: json.loads((DOC / p).read_text(encoding="utf8"))
SENSOR = {"C": "NISAR", "D": "Sentinel-1", "E": "both radars"}


def charts():
    n, w, both = load("site/site_numbers.json"), load("wind/wind.json"), load("wind/wind_both.json")
    auc, p = n["storm_vs_control_HV"], n["persistence_30m"]
    line = lambda d, stem, days: [[day, p[d][f"{stem} post {day}"]] for day in days]
    return {
        "controls": [{"group": g, "storm": auc[f"storm | {k}"], "calm_2026": auc[f"nostorm_2026 | {k}"], "calm_2025": auc[f"nostorm_2025 | {k}"]}
                     for g, k in (("All forest, 100 m", "all forest | 100 m"), ("Upland forest, 100 m", "strict upland | 100 m"), ("All forest, 30 m", "all forest | 30 m"))],
        "persistence": [{"domain": t, "nisar_hv": line(d, "NISAR HV", ("10-17", "10-29")), "nisar_hh": line(d, "NISAR HH", ("10-17", "10-29")),
                         "s1_vh": line(d, "S1 VH o92", ("10-27", "11-08")), "calm": sorted((p[d]["NISAR HV no-storm 2025"], p[d]["NISAR HV no-storm 2026"]))}
                        for t, d in (("Upland forest", "upland"), ("Woody wetland", "woody_wetland"))],
        "wind": {"bins": [{"km": (a["from_km"] + a["to_km"]) / 2, "all": a["damaged_share"], "upland": u["damaged_share"], "wetland": t["damaged_share"]}
                          for a, u, t in zip(*(both["bins_signed_distance_5km"][k] for k in ("all", "upland", "wetland")), strict=True)],
                 "stations": [{"name": s["short"], "km": s["signed_distance_km"], "gust": s["gust_kt"], "sparse": (s.get("n_obs_22Z_to_06Z") or 99) < 10}
                              for s in w["stations"] if s.get("gust_kt") is not None]}}


def results():
    cuts = load("models/val_compare.json")["cuts"]
    arms = [("A", "A: NISAR HV", "Threshold"), ("A76", "A76: NISAR HV, track 76 only", "Threshold"), ("B", "B: Sentinel-1 VH", "Threshold")]
    arms += [(f"{v} {k} {a}", f"{a}: {SENSOR[a]}", f"{k} {v}") for k in ("U-Net", "GBM") for v in ("v2", "v1") for a in "CDE"]
    scored = DOC / "models/heldout_scores.json"
    held = json.loads(scored.read_text(encoding="utf8"))["results"] if scored.exists() else None
    rows = []
    for key, name, group in arms:
        r = {"key": key, "name": name, "group": group, "validation": {d: cuts[f"in-band | {d}"]["auc"][key] for d in ("upland", "wetland")}}
        if held:
            r["heldout"] = {d: (held[f"tip | {d}"].get("unweighted") or {"arms": {key: None}})["arms"][key]   # the primary result, John's hand labels (Amendment 2). None: only one class was labeled
                            for d in ("upland", "wetland")}
        rows.append(r)
    return {"scored": bool(held), "rows": rows}


if __name__ == "__main__":
    for name, d in (("charts", charts()), ("results", results())):
        (OUT / f"{name}.json").write_text(json.dumps(d, indent=1) + "\n", encoding="utf8")
        print("wrote", OUT / f"{name}.json")
