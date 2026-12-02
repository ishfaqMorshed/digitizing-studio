#!/usr/bin/env python3
"""Judge A: where in the picture a machine would punish each stitch plan.

    python diag/paint/judgeA/machine_view.py <case> [fx0 fy0 fx1 fy1]

For the current engine and the four prototypes (my runs in out/paint/judgeA-*), three grids:
  mv_<case>_narrow.png   pale top-thread picture; RED = satin (zig-zag) stitches under 1.0 mm long,
                         BLUE = thin thread on top (single runs / columns under about 0.7 mm)
  mv_<case>_density.png  thread length per 1 mm cell: yellow over 12, orange over 16 (the bench's
                         "overbuilt"), red over 20 mm per mm2; and needle points over 10 per mm2 as black dots
  mv_<case>_bare.png     RED = design left without thread, BLUE = thread more than 0.3 mm outside the design
Same code for every engine; placement and top-thread simulation are paint_bench's own.
"""
import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import paint_bench as pb          # noqa: E402

PPM = pb.PPM
ENGINES = [("current engine (satin)", "satin"), ("paint-colour", "judgeA-paint-colour"), ("paint-flatten", "judgeA-paint-flatten"),
           ("paint-layers", "judgeA-paint-layers"), ("paint-lettering", "judgeA-paint-lettering")]


def disc(r_mm):
    r = max(1, int(round(r_mm * PPM)))
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))


def views(case, folder):
    rgb, design = pb.target(case)
    data = json.loads((ROOT / "out" / "paint" / folder / (case["name"] + "_stitches.json")).read_text())
    seq = [c for c in data["colours"] if c["blocks"]]
    shift, _ = pb.register(design, seq)
    shape = design.shape
    top = np.full(shape, -1, np.int32)
    thin_top = np.zeros(shape, bool)
    close, opn = disc(0.2), disc(0.3)
    thin_layers = []
    for i, c in enumerate(seq):
        layer = np.zeros(shape, np.uint8)
        for b in c["blocks"]:
            if len(b) > 1:
                cv2.polylines(layer, [np.round((np.array(b) + shift) * PPM).astype(np.int32)], False, 1, thickness=2)
        cl = cv2.morphologyEx(layer, cv2.MORPH_CLOSE, close) > 0
        solid = cv2.morphologyEx(cl.astype(np.uint8), cv2.MORPH_OPEN, opn) > 0
        thin_layers.append(cl & ~solid)
        top[cl] = i
    for i in range(len(seq)):
        thin_top |= thin_layers[i] & (top == i)
    threads = np.array([c["rgb"] for c in seq], np.uint8)
    sim = np.empty(rgb.shape, np.uint8)
    sim[:] = pb.FABRIC
    sim[top >= 0] = threads[top[top >= 0]]
    cover = top >= 0
    pale = (sim.astype(np.float32) * 0.35 + 255 * 0.65).astype(np.uint8)
    # narrow satin and thin runs
    nar = pale.copy()
    nar[thin_top] = (40, 90, 230)
    red = np.zeros(shape, np.uint8)
    for c in seq:
        for b in c["blocks"]:
            a = np.array(b, float)
            if len(a) < 4:
                continue
            v = np.diff(a, axis=0)
            L = np.hypot(v[:, 0], v[:, 1])
            ok = L > 1e-6
            u = np.zeros_like(v)
            u[ok] = v[ok] / L[ok, None]
            cos = (u[:-1] * u[1:]).sum(axis=1)
            rev = cos < -0.5
            mid = np.zeros(len(L), bool)
            mid[1:-1] = rev[:-1] & rev[1:]
            for k in np.nonzero(mid & (L >= 0.25) & (L < 1.0))[0]:
                p0 = tuple(np.round((a[k] + shift) * PPM).astype(int))
                p1 = tuple(np.round((a[k + 1] + shift) * PPM).astype(int))
                cv2.line(red, p0, p1, 1, thickness=3)
    nar[red > 0] = (230, 30, 30)
    # density
    hh, ww = int(math.ceil(shape[0] / PPM)), int(math.ceil(shape[1] / PPM))
    thread = np.zeros((hh, ww)); needle = np.zeros((hh, ww))
    for c in seq:
        for b in c["blocks"]:
            a = np.array(b) + shift
            np.add.at(needle, (np.clip(a[:, 1].astype(int), 0, hh - 1), np.clip(a[:, 0].astype(int), 0, ww - 1)), 1)
            seg = np.diff(a, axis=0)
            L = np.hypot(seg[:, 0], seg[:, 1])
            for i in np.nonzero(L > 0)[0]:
                n = max(1, int(L[i] / 0.25))
                t = (np.arange(n) + 0.5) / n
                px = a[i, 0] + seg[i, 0] * t; py = a[i, 1] + seg[i, 1] * t
                np.add.at(thread, (np.clip(py.astype(int), 0, hh - 1), np.clip(px.astype(int), 0, ww - 1)), L[i] / n)
    den = np.full((hh, ww, 3), 245, np.uint8)
    den[thread > 0.5] = (205, 215, 225)
    den[thread > 12] = (245, 215, 80)
    den[thread > 16] = (240, 140, 30)
    den[thread > 20] = (215, 30, 30)
    den = cv2.resize(den, (ww * PPM, hh * PPM), interpolation=cv2.INTER_NEAREST)[:shape[0], :shape[1]]
    ys, xs = np.nonzero(needle > 10)
    for y, x in zip(ys, xs):
        cv2.circle(den, (int((x + 0.5) * PPM), int((y + 0.5) * PPM)), 3, (0, 0, 0), -1)
    # bare and spill
    edge = ndi.distance_transform_edt(~design) / PPM
    bs = pale.copy()
    bs[cv2.dilate((design & ~cover).astype(np.uint8), disc(0.15)) > 0] = (225, 20, 20)
    bs[cover & (edge > 0.3)] = (30, 80, 230)
    return design, nar, den, bs


def grid(tiles, labels, cols, width, dest):
    scaled = [im.resize((width, int(round(im.height * width / im.width))), Image.LANCZOS) for im in tiles]
    H = scaled[0].height
    rows = (len(scaled) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * width + (cols + 1) * 8, rows * (H + 30) + 8), "white")
    dr = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=20)
    for i, (im, label) in enumerate(zip(scaled, labels)):
        x = 8 + (i % cols) * (width + 8)
        y = 4 + (i // cols) * (H + 30)
        dr.text((x + 2, y), label, fill="black", font=font)
        sheet.paste(im, (x, y + 26))
    sheet.save(dest)
    print(dest, sheet.size)


def main():
    name = sys.argv[1]
    box = [float(v) for v in sys.argv[2:6]] if len(sys.argv) >= 6 else [0, 0, 1, 1]
    tag = sys.argv[6] if len(sys.argv) > 6 else "whole"
    case = [c for c in json.loads((pb.REF / "cases_paint.json").read_text()) if c["name"] == name][0]
    out = {"narrow": [], "density": [], "bare": []}
    labels = []
    art = None
    for label, folder in ENGINES:
        if not (ROOT / "out" / "paint" / folder / (name + "_stitches.json")).exists():
            continue
        design, nar, den, bs = views(case, folder)
        ys, xs = np.nonzero(design)
        x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
        bb = (int(x0 + box[0] * (x1 - x0)) - 16, int(y0 + box[1] * (y1 - y0)) - 16, int(x0 + box[2] * (x1 - x0)) + 16, int(y0 + box[3] * (y1 - y0)) + 16)
        if art is None:
            rgb, _ = pb.target(case)
            art = Image.fromarray(rgb).crop(bb)
        for key, im in (("narrow", nar), ("density", den), ("bare", bs)):
            out[key].append(Image.fromarray(im).crop(bb))
        labels.append(label)
    here = Path(__file__).resolve().parent
    for key in out:
        grid([art] + out[key], ["artwork"] + labels, 3 if tag == "whole" else 2, 660 if tag == "whole" else 1000, here / ("mv_%s_%s_%s.png" % (name, tag, key)))


if __name__ == "__main__":
    main()
