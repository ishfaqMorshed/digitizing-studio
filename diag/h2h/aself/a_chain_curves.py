#!/usr/bin/env python3
"""Task a, part 1b: the same chain on the curved letters Q and S of fqs (no straight edges, so no per-edge split):
vector outline -> artwork edge, label-map outline -> vector, painted stitched edge -> label-map outline (local wobble
= distance from a 3 mm running median along the outline).   .venv/bin/python diag/h2h/aself/a_chain_curves.py"""
import json, sys
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from shapely.geometry import Polygon
from skimage import measure
sys.path.insert(0, str(Path(__file__).resolve().parent))
import a_chain as A
D, ROOT, common = A.D, A.ROOT, A.common

case = common.cases("fqs")[0]
vec = ROOT / "out" / "h2h" / "ours" / "fqs_vector.svg"
W_MM, H_MM = case.get("width_mm"), case.get("height_mm")
lab, pal, _ = D.read_svg(vec, W_MM, H_MM, set())
lab = D.clean_tails(lab, len(pal), pal)
ci = int(np.argmin([D.luminance(c) for c in pal]))
comps = sorted((c for c in D.analyse_colour(lab, ci) if not c["stroke"] and c["area"] > 100), key=lambda c: c["sl"][1].start)
shapes_f, to_plan, _ = A.svg_rings(vec, W_MM, H_MM, fine=True)
im = np.asarray(Image.open(common.image_path(case)).convert("RGB")).astype(np.float32)
lum = im @ np.array([0.299, 0.587, 0.114], np.float32)
navy = float(D.luminance(pal[ci])); white = float(np.median(np.concatenate([lum[0], lum[-1]])))
ink = np.clip((white - lum) / (white - navy), 0, 1)
o, sx, sy = A.px_to_svg_units(vec)
art_all = [to_plan(np.stack([(c[:, 1] + 0.5) * sx + o[0], (c[:, 0] + 0.5) * sy + o[1]], axis=1)) for c in measure.find_contours(ink, 0.5)]
plan = json.loads((ROOT / "out" / "h2h" / "ours" / "fqs_stitches.json").read_text())
blk = [c for c in plan["colours"] if tuple(c["rgb"]) == tuple(int(v) for v in pal[ci])][0]["blocks"]
fr = json.loads((ROOT / "out" / "h2h" / "frames" / "fqs.json").read_text())["sides"]
so, st = fr["ours"], fr["theirs"]
tplan = json.loads((ROOT / "out" / "h2h" / "theirs" / "fqs_stitches.json").read_text())
conv = lambda b: ((np.asarray(b, float) * st["scale"] + st["shift"]) - so["shift"]) / so["scale"]
tb = [conv(b) for c in tplan["colours"] for b in c["blocks"]]
print("source picture: %.1f px per mm" % (1.0 / (sx * 1.0)))
for name, F in zip("FQS", comps):
    off = (F["sl"][0].start, F["sl"][1].start)
    polys = D.mask_to_polys(F["m"], off)
    poly = max(polys, key=lambda p: p.area)
    bx = poly.bounds
    box = (bx[0] - 3, bx[1] - 3, bx[2] + 3, bx[3] + 3)
    inb = lambda r, pad=1.0: (r[:, 0].min() > bx[0] - pad and r[:, 0].max() < bx[2] + pad and r[:, 1].min() > bx[1] - pad and r[:, 1].max() < bx[3] + pad)
    vrings = [r for rgb, rings in shapes_f for r in rings if len(r) >= 3 and inb(r) and Polygon(r).area > 1.0]
    # this colour's rings inside the letter box: the biggest is the outline, the others (counters) are holes
    vrings.sort(key=lambda r: -Polygon(r).area)
    vpoly = Polygon(vrings[0], [r for r in vrings[1:] if Polygon(vrings[0]).contains(Polygon(r).representative_point())])
    arings = sorted((r for r in art_all if len(r) >= 20 and inb(r)), key=lambda r: -Polygon(r).area)
    apoly = Polygon(arings[0], [r for r in arings[1:] if Polygon(arings[0]).contains(Polygon(r).representative_point()) and Polygon(r).area > 1.0])
    phi_art, _ = A.signed_grid([apoly], box)
    phi_vec, _ = A.signed_grid([vpoly], box)
    phi_poly, _ = A.signed_grid([poly], box)
    dense = lambda g, step=0.03: np.array([g.interpolate(t).coords[0] for t in np.arange(0, g.length, step)])
    def stat(tag, ring_pts, grid):
        v = A.sample(grid, box, ring_pts)
        win = max(5, int(3.0 / 0.03) | 1)
        loc = ndi.median_filter(v, size=win, mode="wrap")
        r = A.robust(v)
        print("  %-52s median %+.3f  scatter %.3f  p95 %.3f   local wobble (3 mm window) mean %.3f p95 %.3f" % (tag, r["median"], r["scatter"], r["p95"], np.abs(v - loc).mean(), np.percentile(np.abs(v - loc), 95)))
    print("letter %s: area %.0f mm2" % (name, poly.area))
    stat("vector outline -> artwork edge", dense(vpoly.exterior), phi_art)
    stat("label-map outline -> vector outline", dense(poly.exterior), phi_vec)
    for who, bl in (("Studio", [np.array(b) for b in blk]), ("Digitizer", tb)):
        mine = [b for b in bl if bx[0] - 1.5 < b[:, 0].min() and b[:, 0].max() < bx[2] + 1.5 and bx[1] - 1.5 < b[:, 1].min() and b[:, 1].max() < bx[3] + 1.5]
        m, e = A.paint_edge(mine, box)
        # order the edge points along the outline: project on the artwork outline
        from shapely.geometry import Point
        ext = apoly.exterior
        d_ext = np.abs(A.sample(A.signed_grid([Polygon(ext)], box)[0], box, e))
        e2 = e[d_ext < 0.8]                                      # the outer edge only
        tpar = np.array([ext.project(Point(p)) for p in e2[::3]])
        v = A.sample(phi_art, box, e2[::3])[np.argsort(tpar)]
        win = max(5, int(len(v) * 3.0 / ext.length) | 1)
        loc = ndi.median_filter(v, size=win, mode="wrap")
        r = A.robust(v)
        print("  %-52s median %+.3f  scatter %.3f  p95 %.3f   local wobble (3 mm window) mean %.3f p95 %.3f" % (who + " painted outer edge -> artwork edge", r["median"], r["scatter"], r["p95"], np.abs(v - loc).mean(), np.percentile(np.abs(v - loc), 95)))
