#!/usr/bin/env python3
"""Eye review: machine views and stitch-order views of the merged engine, written to diag/paint/review-eye/.

    python diag/paint/review-eye/mv.py machine <case>            narrow / density / bare for satin, paint-layers, merged
    python diag/paint/review-eye/mv.py passes  <case> [folder]   one tile per colour pass in stitch order (what is laid when)
    python diag/paint/review-eye/mv.py under   <case> [folder]   the plan as it lies BEFORE the last dark passes, and a map of
                                                                 where a light top thread has a darker thread under it

The machine views use reviewer A's own code (diag/paint/judgeA/machine_view.py: views, grid), only the engine list and
the output folder differ. Nothing is written outside diag/paint/review-eye/.
"""
import importlib.util
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
import paint_bench as pb          # noqa: E402

spec = importlib.util.spec_from_file_location("machine_view", ROOT / "diag" / "paint" / "judgeA" / "machine_view.py")
mvA = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mvA)
PPM = pb.PPM
ENGINES = [("current engine (satin)", "satin"), ("paint-layers", "paint-layers"), ("MERGED engine (engines/paint)", "review-eye")]


def get_case(name):
    return [c for c in json.loads((pb.REF / "cases_paint.json").read_text()) if c["name"] == name][0]


def machine(name):
    case = get_case(name)
    out = {"narrow": [], "density": [], "bare": []}
    labels, art = [], None
    for label, folder in ENGINES:
        design, nar, den, bs = mvA.views(case, folder)
        ys, xs = np.nonzero(design)
        bb = (xs.min() - 16, ys.min() - 16, xs.max() + 16, ys.max() + 16)
        if art is None:
            art = Image.fromarray(pb.target(case)[0]).crop(bb)
        for key, im in (("narrow", nar), ("density", den), ("bare", bs)):
            out[key].append(Image.fromarray(im).crop(bb))
        labels.append(label)
    for key in out:
        mvA.grid([art] + out[key], ["artwork"] + labels, 2, 1000, HERE / ("mv_%s_%s.png" % (name, key)))


def layers(name, folder):
    case = get_case(name)
    rgb, design = pb.target(case)
    data = json.loads((ROOT / "out" / "paint" / folder / (name + "_stitches.json")).read_text())
    seq = [c for c in data["colours"] if c["blocks"]]
    shift, _ = pb.register(design, seq)
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * int(0.2 * PPM) + 1,) * 2)
    masks = []
    for c in seq:
        layer = np.zeros(design.shape, np.uint8)
        for b in c["blocks"]:
            if len(b) > 1:
                cv2.polylines(layer, [np.round((np.array(b) + shift) * PPM).astype(np.int32)], False, 1, thickness=2)
        masks.append(cv2.morphologyEx(layer, cv2.MORPH_CLOSE, ker) > 0)
    ys, xs = np.nonzero(design)
    bb = (xs.min() - 16, ys.min() - 16, xs.max() + 16, ys.max() + 16)
    return rgb, design, seq, masks, bb


def passes(name, folder):
    rgb, design, seq, masks, bb = layers(name, folder)
    tiles, labels = [Image.fromarray(rgb).crop(bb)], ["artwork"]
    for i, (c, m) in enumerate(zip(seq, masks)):
        im = np.empty(rgb.shape, np.uint8)
        im[:] = (255, 255, 255) if sum(c["rgb"]) < 600 else (120, 120, 120)
        im[m] = c["rgb"]
        tiles.append(Image.fromarray(im).crop(bb))
        labels.append("pass %d  #%02x%02x%02x  %d stitches, %d blocks" % (i + 1, *c["rgb"], sum(len(b) for b in c["blocks"]), len(c["blocks"])))
    mvA.grid(tiles, labels, 4, 500, HERE / ("passes_%s_%s.png" % (name, folder)))


def under(name, folder):
    rgb, design, seq, masks, bb = layers(name, folder)
    L = [float(pb.to_lab(np.array([[c["rgb"]]], np.uint8))[0, 0, 0]) for c in seq]
    top = np.full(design.shape, -1, np.int32)
    minL = np.full(design.shape, 999.0, np.float32)
    for i, m in enumerate(masks):
        top[m] = i
        minL[m] = np.minimum(minL[m], L[i])
    threads = np.array([c["rgb"] for c in seq], np.uint8)
    sim = np.empty(rgb.shape, np.uint8)
    sim[:] = pb.FABRIC
    sim[top >= 0] = threads[top[top >= 0]]
    topL = np.where(top >= 0, np.array(L, np.float32)[np.clip(top, 0, None)], np.nan)
    # everything except the dark passes (L under 45): what the light threads lie on
    light = np.empty(rgb.shape, np.uint8)
    light[:] = pb.FABRIC
    dark_only = np.empty(rgb.shape, np.uint8)
    dark_only[:] = (255, 255, 255)
    for i, m in enumerate(masks):
        if L[i] >= 45:
            light[m] = threads[i]
        else:
            dark_only[m] = threads[i]
    # dark under light: red where the top thread is L 70+ and something 30 L darker lies under it
    flag = (sim.astype(np.float32) * 0.35 + 255 * 0.65).astype(np.uint8)
    bad = (top >= 0) & (topL >= 70) & (minL <= topL - 30)
    flag[cv2.dilate(bad.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0] = (225, 20, 20)
    n = float(design.sum())
    print(name, folder, "light on a thread 30 L darker: %.2f %% of the design" % (100 * (bad & design).sum() / n),
          "| pass lightness:", " ".join("%.0f" % v for v in L))
    tiles = [Image.fromarray(a).crop(bb) for a in (rgb, sim, dark_only, flag)]
    labels = ["artwork", "top thread (all passes)", "the dark threads alone (L under 45), all passes",
              "RED = light thread (L 70+) lying on one at least 30 L darker"]
    mvA.grid(tiles, labels, 2, 1000, HERE / ("under_%s_%s.png" % (name, folder)))


if __name__ == "__main__":
    what, name = sys.argv[1], sys.argv[2]
    folder = sys.argv[3] if len(sys.argv) > 3 else "review-eye"
    if what == "machine":
        machine(name)
    elif what == "passes":
        passes(name, folder)
    else:
        under(name, folder)
