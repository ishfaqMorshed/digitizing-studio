#!/usr/bin/env python3
"""eye3 experiment (scratch only, the Embroidery Digitizer package is imported read-only and
monkey-patched in memory): why are areas in the background colour INSIDE a design left unstitched,
and what happens with two alternative rules?

    PYTHONDONTWRITEBYTECODE=1 <ED>/.venv/bin/python diag/h2h/eye3/inner_bg_experiment.py <case> [variant]

variant:  log     (default) only print the decision the shipped rule takes for every enclosed area
          thread  the app's existing choice inner_background="thread" (stitch them all)
          colour  shipped rule PLUS: an enclosed area whose own artwork colour differs from the real
                  border background by more than DE Lab units is a drawn colour -> thread
For 'thread' and 'colour' the design is built and written to out/h2h/x-eye3/variants/<case>_<variant>_stitches.json
"""
import json
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common

sys.path.insert(0, str(common.ED))
import cv2
import numpy as np
from digitizer import prep, project, shapes, threads
from digitizer import pipeline

DE = 4.0
name = sys.argv[1]
variant = sys.argv[2] if len(sys.argv) > 2 else "log"
case = common.cases(name, "theirs")[0]
img = common.image_path(case)
frame = json.loads((ROOT / "out/h2h/frames" / (name + ".json")).read_text())
keep = {}

_quant = prep.quantize


def quantize(work, tmask, max_colors=8, **kw):
    keep["work"], keep["tmask"] = work, tmask
    return _quant(work, tmask, max_colors=max_colors, **kw)


_keep_bg = shapes.keep_enclosed_background


def lab_of(rgb):
    return cv2.cvtColor(np.uint8([[rgb]]), cv2.COLOR_RGB2LAB)[0, 0].astype(np.float32) * [100 / 255.0, 1, 1]


def keep_enclosed_background(regions, background, mode="auto"):
    out, stitched = _keep_bg(regions, background, mode)
    if background is None:
        print("no background colour (transparent or no dominant border colour)")
        return out, stitched
    work = keep["work"]
    H, W = work.shape[:2]
    ppm = W / max(max(r.poly.bounds[2] for r in regions), 1e-6)       # px per mm, estimated from the widest region
    ppm = round(ppm) if abs(ppm - round(ppm)) < 1.5 else ppm
    ppm = 10.0
    border = np.concatenate([work[0], work[-1], work[:, 0], work[:, -1]]).astype(np.float32)
    bg_rgb = np.median(border, axis=0)
    bg_lab = lab_of(bg_rgb)
    kept_ids = {id(r) for r in out}
    bgs = [r for r in regions if r.color == background]
    total = sum(r.poly.area for r in regions)
    rows, extra = [], []
    for r in bgs:
        m = np.zeros((H, W), np.uint8)
        pts = [np.round(np.array(r.poly.exterior.coords) * ppm).astype(np.int32)]
        cv2.fillPoly(m, pts, 1)
        for h in r.poly.interiors:
            cv2.fillPoly(m, [np.round(np.array(h.coords) * ppm).astype(np.int32)], 0)
        m = cv2.erode(m, np.ones((3, 3), np.uint8)) if m.sum() > 60 else m
        if m.sum() == 0:
            continue
        col = np.median(work[m > 0].astype(np.float32), axis=0)
        de = float(np.linalg.norm(lab_of(col) - bg_lab))
        cx, cy = r.poly.representative_point().coords[0]
        rows.append((r.poly.area, cx, cy, [int(v) for v in col], de, id(r) in kept_ids, r.kind, r.width))
        if variant == "colour" and id(r) not in kept_ids and de > DE and r.poly.area < 0.3 * total:
            extra.append(r)
    rows.sort(reverse=True)
    n_thr = sum(1 for x in rows if x[5])
    print("background label %s, real border colour %s; %d enclosed areas in that colour: %d thread, %d fabric (shipped rule)" % (
        background, [int(v) for v in bg_rgb], len(rows), n_thr, len(rows) - n_thr))
    a_thr = sum(x[0] for x in rows if x[5]); a_fab = sum(x[0] for x in rows if not x[5])
    print("   area stitched as thread %.0f mm2, left as fabric %.0f mm2" % (a_thr, a_fab))
    print("   fabric areas whose own colour differs from the border background by more than %.0f Lab: %d, %.1f mm2" % (
        DE, sum(1 for x in rows if not x[5] and x[4] > DE), sum(x[0] for x in rows if not x[5] and x[4] > DE)))
    for a, cx, cy, col, de, thr, kind, width in rows[:28]:
        print("   %7.1f mm2 at (%5.1f, %5.1f) mm  colour %-16s dE to background %5.1f  %-6s width %.1f  -> %s" % (
            a, cx, cy, col, de, kind, width, "THREAD" if thr else "fabric"))
    if extra:
        print("   colour variant: %d more areas become thread (%.1f mm2)" % (len(extra), sum(r.poly.area for r in extra)))
        out = out + extra
        stitched += len(extra)
    return out, stitched


prep.quantize = quantize
shapes.keep_enclosed_background = keep_enclosed_background

rgb, transparent = prep.load(img)
_, _, (ink_w, ink_h) = prep.crop_to_content(rgb, transparent)
w, h = case.get("width_mm"), case.get("height_mm")
mm = min(w / ink_w, h / ink_h) if (w and h) else (w / ink_w if w else h / ink_h)
t = case["theirs"]
t0 = time.time()
an = pipeline.analyse(img, t["placement"], t["machine"], t.get("fabric"), ink_w * mm, int(t.get("max_colors", 8)),
                      inner_background="thread" if variant == "thread" else "auto")
print("kinds after satinize:", {k: sum(1 for r in an.regions if r.kind == k) for k in sorted({r.kind for r in an.regions})})
if variant in ("thread", "colour"):
    out = ROOT / "out/h2h/x-eye3/variants"
    out.mkdir(parents=True, exist_ok=True)
    charts = threads.Charts(ROOT / "out/h2h/x-eye3/thread-charts")
    proj = project.from_analysis(an, img, charts)
    job = project.build(proj, project.Cache())
    art = {f"c{c}": [int(v) for v in an.palette[c]] for c in an.order}
    thread_of = {tuple(c["rgb"]): c for c in proj["colors"]}
    colours = []
    for (rgb_, sews), th in zip(job.blocks, job.block_threads):
        c = thread_of.get(tuple(rgb_), {})
        colours.append(dict(rgb=[int(v) for v in rgb_], art_rgb=art.get(c.get("id"), [int(v) for v in rgb_]),
                            name=(th or {}).get("name"),
                            blocks=[[[round(float(x), 3), round(float(y), 3)] for x, y in sw] for sw in sews]))
    (out / ("%s_%s_stitches.json" % (name, variant))).write_text(json.dumps(dict(colours=colours)))
    print("built %s/%s: %s  in %.1fs" % (name, variant, job.stats, time.time() - t0))
