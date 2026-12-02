#!/usr/bin/env python3
"""checker vstudio: WHERE does a variant differ from the base plan? Paints which thread is on top (the scorer's own
simulation, h2h/score.py paint) for two result folders in the scoring frame and compares them pixel by pixel.

    .venv/bin/python diag/h2h/vstudio/vdiff.py <case> <before> <after> [--top 6] [--flat]

Prints, per cluster of changed pixels (largest first): size in mm2, what it was and what it became (bare / thread
colour), whether the artwork has ink there, and the box as fractions of the design box, ready for
vrender.py --crop name=fx0,fy0,fx1,fy1.  Also the totals: thread gone to bare, bare gone to thread, colour changed.
Writes out/h2h/x-vstudio/pics/<case>__diff_<before>_<after>.png  (artwork | before | after | change map:
red = thread became bare, green = bare became thread, blue = other thread on top).
--flat: the folders are out/h2h/x-vstudio/flat/<variant> and the case comes from the flat-guard lists.
"""
import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
sys.path.insert(0, str(ROOT))
import common
import score

OUT = common.OUT / "x-vstudio"
PPM = score.PPM


def load(case, variant, flat):
    name = case["name"]
    if flat:
        d = OUT / "flat" / variant
        fr = json.loads((OUT / "flat_metrics.json").read_text())[variant][name]["frame"]
    else:
        d = OUT / variant
        fr = json.loads((OUT / "frames.json").read_text())[variant][name]
    seq = [c for c in json.loads((d / (name + "_stitches.json")).read_text())["colours"] if c["blocks"]]
    return seq, fr


def colour_map(shape, seq, fr, pal):
    top = score.paint(shape, seq, fr["scale"], np.array(fr["shift"]))
    idx = np.array([pal.index(tuple(c["rgb"])) for c in seq])
    return np.where(top >= 0, idx[np.clip(top, 0, None)], -1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("case")
    ap.add_argument("before")
    ap.add_argument("after")
    ap.add_argument("--top", type=int, default=6)
    ap.add_argument("--flat", action="store_true")
    ap.add_argument("--min", type=float, default=0.3, help="smallest cluster listed, mm2")
    a = ap.parse_args()
    if a.flat:
        import flat_guard
        case = next(c for c in flat_guard.cases() if c["name"] == a.case)
    else:
        case = common.cases(a.case, "ours")[0]
    rgb, ink, foot, fabric = score.target(case)
    sa, fa = load(case, a.before, a.flat)
    sb, fb = load(case, a.after, a.flat)
    pal = []
    for c in sa + sb:
        if tuple(c["rgb"]) not in pal:
            pal.append(tuple(c["rgb"]))
    A, B = colour_map(ink.shape, sa, fa, pal), colour_map(ink.shape, sb, fb, pal)
    gone, new, swap = (A >= 0) & (B < 0), (A < 0) & (B >= 0), (A >= 0) & (B >= 0) & (A != B)
    mm2 = lambda m: float(m.sum()) / PPM / PPM
    ys, xs = np.nonzero(ink)
    x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    print("%s: %s -> %s   thread became bare %.1f mm2 (%.1f mm2 of it on drawn artwork); bare became thread %.1f mm2 "
          "(%.1f on artwork); other thread on top %.1f mm2; design %.0f mm2" % (
              a.case, a.before, a.after, mm2(gone), mm2(gone & ink), mm2(new), mm2(new & ink), mm2(swap), mm2(ink)))
    changed = gone | new | swap
    # clusters: close gaps of 0.5 mm so one shape is one cluster, drop the hairline differences along edges first
    core = cv2.morphologyEx(changed.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)) > 0
    r = int(0.6 * PPM)
    blob = cv2.dilate(core.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))) > 0
    lab, n = ndi.label(blob)
    name_of = lambda k: "bare" if k < 0 else "#%02x%02x%02x" % pal[k]
    rows = []
    for i, sl in enumerate(ndi.find_objects(lab), 1):
        m = (lab[sl] == i) & core[sl]
        area = float(m.sum()) / PPM / PPM
        if area < a.min:
            continue
        was = np.bincount(A[sl][m] + 1).argmax() - 1
        now = np.bincount(B[sl][m] + 1).argmax() - 1
        pad = int(2.0 * PPM)
        bx0, bx1 = (sl[1].start - pad - x0) / (x1 - x0), (sl[1].stop + pad - x0) / (x1 - x0)
        by0, by1 = (sl[0].start - pad - y0) / (y1 - y0), (sl[0].stop + pad - y0) / (y1 - y0)
        rows.append((area, name_of(was), name_of(now), 100 * float(ink[sl][m].mean()),
                     "%.3f,%.3f,%.3f,%.3f" % (max(bx0, -0.02), max(by0, -0.02), min(bx1, 1.02), min(by1, 1.02)),
                     ((sl[1].start + sl[1].stop) / 2 / PPM, (sl[0].start + sl[0].stop) / 2 / PPM)))
    rows.sort(reverse=True)
    print("%d clusters of %.1f mm2 or more; the largest:" % (len(rows), a.min))
    for area, was, now, on_ink, box, at in rows[:a.top]:
        print("  %6.1f mm2  %-8s -> %-8s  artwork has ink on %3.0f %%  at (%.0f, %.0f) mm  --crop c=%s" % (area, was, now, on_ink, at[0], at[1], box))
    col = np.array([list(fabric)] + [list(p) for p in pal], np.uint8)
    diff = (0.35 * rgb + 0.65 * 255).astype(np.uint8)
    diff[swap] = (40, 80, 255)
    diff[new] = (0, 170, 60)
    diff[gone] = (230, 0, 0)
    tiles = [rgb, col[A + 1], col[B + 1], diff]
    pics = OUT / "pics"
    pics.mkdir(parents=True, exist_ok=True)
    pad = int(1.0 * PPM)
    crop = (slice(max(0, y0 - pad), y1 + pad), slice(max(0, x0 - pad), x1 + pad))
    sheet = np.hstack([np.pad(t[crop], ((0, 0), (0, 12), (0, 0)), constant_values=255) for t in tiles])
    im = Image.fromarray(sheet)
    if im.width > 5200:
        im = im.resize((5200, int(im.height * 5200 / im.width)), Image.LANCZOS)
    f = pics / ("%s__diff_%s_%s.png" % (a.case, a.before, a.after))
    im.save(f)
    print(f)


if __name__ == "__main__":
    main()
