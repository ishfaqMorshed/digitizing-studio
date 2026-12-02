#!/usr/bin/env python3
"""Instrumented run of an engine: logs, per pass, what each solid piece became (blob satin or
tatami), the angle, sections per fill, and how much travel the Router laid on top of finished rows.
Usage: trace.py <engine dir> <case> [out json]"""
import importlib.util, json, sys, math
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
engine = Path(sys.argv[1]).resolve()
case_name = sys.argv[2]
spec = importlib.util.spec_from_file_location("digitize", engine / "digitize.py")
eng = importlib.util.module_from_spec(spec); spec.loader.exec_module(eng)

log = dict(passes=[], )
cur_pass = {}
state = dict(in_tatami=0, in_underlay=False)

orig_stitch_colour = eng.stitch_colour
orig_tatami = eng.tatami
orig_blob = eng.blob_satin
orig_fill_points = eng.fill_points
orig_route = eng.Router.route
orig_build_sections = eng.build_sections


def stitch_colour(comps, later, fab, angle, warnings, name, text_reset=False):
    global cur_pass
    cur_pass = dict(name=name, angle=angle, n_comps=len(comps), strokes=sum(1 for c in comps if c["stroke"]),
                    solids=sum(1 for c in comps if not c["stroke"]),
                    solid_area=round(sum(c["area"] for c in comps if not c["stroke"]), 1),
                    stroke_area=round(sum(c["area"] for c in comps if c["stroke"]), 1),
                    blob=[], tatami=[], fills=[], routes=[])
    log["passes"].append(cur_pass)
    return orig_stitch_colour(comps, later, fab, angle, warnings, name, text_reset)


def blob_satin(poly, fab):
    r = orig_blob(poly, fab)
    if r is not None:
        rect = poly.minimum_rotated_rectangle
        c = list(rect.exterior.coords)
        e1, e2 = eng.dist(c[0], c[1]), eng.dist(c[1], c[2])
        pts = np.array(r[0])
        L = np.hypot(*np.diff(pts, axis=0).T)
        cur_pass["blob"].append(dict(area=round(poly.area, 2), short=round(min(e1, e2), 2), long=round(max(e1, e2), 2),
                                     n=len(pts), maxstitch=round(float(L.max()), 2),
                                     over7=int((L > 7).sum()), cx=round(poly.centroid.x, 1), cy=round(poly.centroid.y, 1)))
    return r


def tatami(poly, angle, fab):
    state["in_tatami"] += 1
    r = orig_tatami(poly, angle, fab)
    state["in_tatami"] -= 1
    cur_pass["tatami"].append(dict(area=round(poly.area, 2), angle=angle, blocks=len(r), n=sum(len(b) for b in r),
                                   cx=round(poly.centroid.x, 1), cy=round(poly.centroid.y, 1)))
    return r


def fill_points(poly, angle, spacing, L, start, router, mark=False):
    rp = eng.affinity.rotate(poly, -angle, origin=(0, 0))
    secs = [s for s in orig_build_sections(eng.row_segments(rp, spacing)) if s]
    state["mark"] = mark
    r = orig_fill_points(poly, angle, spacing, L, start, router, mark)
    cur_pass["fills"].append(dict(top=bool(mark), area=round(poly.area, 2), angle=angle, sections=len(secs),
                                  rows=[len(s) for s in secs], blocks=len(r)))
    return r


def route(self, a, b):
    r = orig_route(self, a, b)
    d = eng.dist(a, b)
    if r is not None and d >= 0.5:
        pts = [a] + list(r)
        Lr = sum(eng.dist(p, q) for p, q in zip(pts, pts[1:]))
        # how much of this travel lies on rows already stitched (router.filled)
        px = self._px(np.array(pts))
        h, w = self.filled.shape
        on = 0.0
        for (p, q), (pp, qq) in zip(zip(pts, pts[1:]), zip(px, px[1:])):
            n = max(2, int(eng.dist(p, q) * 5))
            t = np.linspace(0, 1, n)
            xs = np.clip(np.round(pp[0] + (qq[0] - pp[0]) * t).astype(int), 0, w - 1)
            ys = np.clip(np.round(pp[1] + (qq[1] - pp[1]) * t).astype(int), 0, h - 1)
            on += eng.dist(p, q) * float(self.filled[ys, xs].mean())
        cur_pass["routes"].append(dict(straight=round(d, 2), length=round(Lr, 2), on_filled=round(on, 2),
                                       any_filled=bool(self.filled.any())))
    elif r is None:
        cur_pass["routes"].append(dict(straight=round(d, 2), length=None, on_filled=0, any_filled=bool(self.filled.any())))
    return r


eng.stitch_colour = stitch_colour
eng.tatami = tatami
eng.blob_satin = blob_satin
eng.fill_points = fill_points
eng.Router.route = route

cases = {c["name"]: c for c in json.loads((ROOT / "bench_ref" / "cases.json").read_text())}
case = cases[case_name]
outdir = ROOT / "diag" / "fills" / "trace_out"
outdir.mkdir(parents=True, exist_ok=True)
eng.digitize(str(ROOT / case["image"]), str(outdir / case_name), **case["args"])

for n, p in enumerate(log["passes"]):
    rt = [r for r in p["routes"] if r["length"]]
    tops = [f for f in p["fills"] if f["top"]]
    print("pass %d %-10s angle %4d  solids %3d (%.0f mm2) strokes %3d (%.0f mm2) | blob %3d  tatami %3d | top fills: sections %s | "
          "routes %d total %.0f mm, on finished rows %.0f mm, failed %d"
          % (n, p["name"], p["angle"], p["solids"], p["solid_area"], p["strokes"], p["stroke_area"], len(p["blob"]), len(p["tatami"]),
             sum(f["sections"] for f in tops), len(rt), sum(r["length"] for r in rt), sum(r["on_filled"] for r in rt),
             sum(1 for r in p["routes"] if r["length"] is None)))
if len(sys.argv) > 3:
    Path(sys.argv[3]).write_text(json.dumps(log))
