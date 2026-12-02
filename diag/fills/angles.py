#!/usr/bin/env python3
"""For every tatami polygon: number of sections, and length of boundary lying within 20 degrees of
the stitch rows, for the angle the engine used (FILL_ANGLES by pass index) versus other angles.
Usage: angles.py <engine> <case>"""
import sys, pickle, math, importlib.util
from pathlib import Path
import numpy as np
from shapely import wkb, affinity
ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("eng", ROOT / "engines" / "baseline" / "digitize.py")
eng = importlib.util.module_from_spec(spec); spec.loader.exec_module(eng)
engine, case = sys.argv[1], sys.argv[2]
cap = pickle.load(open(ROOT / "diag" / "fills" / ("cap_%s_%s.pkl" % (engine, case)), "rb"))
CAND = list(range(-75, 91, 15))


def nsec(poly, ang, spacing=0.4):
    rp = affinity.rotate(poly, -ang, origin=(0, 0))
    return len([s for s in eng.build_sections(eng.row_segments(rp, spacing)) if s])


def par_len(poly, ang, tol=20):
    tot = 0.0
    for g in getattr(poly, "geoms", [poly]):
        for ring in [g.exterior] + list(g.interiors):
            c = np.array(ring.coords)
            d = np.diff(c, axis=0)
            L = np.hypot(d[:, 0], d[:, 1])
            a = (np.degrees(np.arctan2(d[:, 1], d[:, 0])) - ang) % 180
            rel = np.minimum(a, 180 - a)
            tot += L[rel < tol].sum()
    return tot


for n, p in enumerate(cap["passes"]):
    objs = [o for o in p["objs"] if o["kind"] == "tatami" and o["area"] > 5]
    if not objs:
        continue
    used = p["angle"]
    S = {a: 0 for a in CAND}; P = {a: 0.0 for a in CAND}
    bs = bp = 0; per = 0.0; us = 0; up = 0.0
    for o in objs:
        poly = wkb.loads(o["poly"])
        s = {a: nsec(poly, a) for a in CAND}
        q = {a: par_len(poly, a) for a in CAND}
        ua = o["angle"]
        us += nsec(poly, ua); up += par_len(poly, ua)
        for a in CAND:
            S[a] += s[a]; P[a] += q[a]
        best = min(CAND, key=lambda a: s[a] + 0.15 * q[a])
        bs += s[best]; bp += q[best]; per += poly.length
    ga = min(CAND, key=lambda a: S[a] + 0.15 * P[a])
    print("pass %d %-8s %2d fills, perimeter %5.0f mm | used angle %4d: sections %3d, edge within 20deg of rows %4.0f mm (%2.0f%%) | "
          "best single angle %4d: %3d, %4.0f mm | best angle per shape: %3d, %4.0f mm (%2.0f%%)"
          % (n, p["name"], len(objs), per, used, us, up, 100 * up / per, ga, S[ga], P[ga], bs, bp, 100 * bp / per))
    print("      sections by angle:", " ".join("%d:%d" % (a, S[a]) for a in CAND))
