#!/usr/bin/env python3
"""Underlay audit of tatami fills, replaying the rules in tatami(): which fills get an edge run,
how much of their boundary (outer ring + holes) the edge run actually follows, which get no
underlay at all.  Usage: underlay.py <engine> <case>"""
import sys, pickle
from pathlib import Path
import numpy as np
from shapely import wkb
from shapely.geometry import Polygon
ROOT = Path(__file__).resolve().parents[2]
engine = sys.argv[1]
for case in sys.argv[2:]:
    cap = pickle.load(open(ROOT / "diag" / "fills" / ("cap_%s_%s.pkl" % (engine, case)), "rb"))
    T = dict(n=0, per=0.0, run=0.0, hole=0.0, none=0, noedge=0, lost=0.0, area=0.0, area_none=0.0, area_noedge=0.0, split=0)
    for n, p in enumerate(cap["passes"]):
        for o in p["objs"]:
            if o["kind"] != "tatami":
                continue
            poly = wkb.loads(o["poly"])
            for g in getattr(poly, "geoms", [poly]):
                T["n"] += 1; T["per"] += g.length; T["area"] += g.area
                T["hole"] += sum(r.length for r in g.interiors)
                if g.area <= 15:
                    T["none"] += 1; T["area_none"] += g.area
                if g.area > 40:
                    inner = [q for q in getattr(g.buffer(-0.5), "geoms", [g.buffer(-0.5)]) if isinstance(q, Polygon) and not q.is_empty]
                    if inner:
                        big = max(inner, key=lambda q: q.area)
                        T["run"] += big.exterior.length
                        if len(inner) > 1:
                            T["split"] += 1
                            T["lost"] += sum(q.exterior.length for q in inner if q is not big)
                else:
                    T["noedge"] += 1; T["area_noedge"] += g.area
    print("%s: %d tatami polygons, %.0f mm2, boundary %.0f mm (of which holes %.0f mm). Edge-run underlay follows %.0f mm (%.0f%% of boundary). "
          "No edge run at all on %d polygons (%.0f mm2, area<=40). No underlay of any kind on %d polygons (%.0f mm2, area<=15). "
          "%d polygons fall apart when inset 0.5 mm and only the largest part gets the run (%.0f mm of outline skipped)."
          % (case, T["n"], T["area"], T["per"], T["hole"], T["run"], 100 * T["run"] / max(T["per"], 1e-9), T["noedge"], T["area_noedge"], T["none"], T["area_none"], T["split"], T["lost"]))
