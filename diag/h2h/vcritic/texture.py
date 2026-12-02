#!/usr/bin/env python3
"""Checker's own measure of how even a fill looks, for plans of both tools, the hand file and Studio variants.
Run with the Embroidery Digitizer's Python (its thread renderer is imported, one process only):

    <ED>/.venv/bin/python diag/h2h/vcritic/texture.py <case> <side>[,<side>...]  [--crop fx0,fy0,fx1,fy1] [--stop auto|N]

For the biggest colour stop of each plan (or --stop N), inside the area where that thread is on top and at least
1.5 mm from its edge:
  gap_p95_mm / far_pct   distance from a point of the fill to the nearest thread of that stop (95th percentile; share of
                         the area further than 0.15 mm from any thread). Renderer-free: open lanes between threads.
  bright_cv_pct          brightness variation of the rendered fill after a 0.5 mm blur (the common thread renderer),
                         as drawn and with the plan mirrored left-right (the renderer lights from the top left).
  parallel_pct           share of stitches of 2 mm or more that lie within 2 degrees of the fill direction.
Also writes a strip of close-ups: out/h2h/x-vcritic/texture_<case>.png (one tile per side, same place, 30 px per mm).
"""
import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common

sys.path.insert(0, str(common.ED))
from digitizer import render as ed_render
from digitizer import trueview

K = 20          # px per mm for the measurements


def plan_in_frame(case, side):
    fr = json.loads((common.OUT / "frames" / (case + ".json")).read_text())
    key = side
    ff = common.OUT / side / "frame_from.txt"
    if side.startswith("x-vcritic/") and side not in fr["sides"]:
        key = ff.read_text().strip() if ff.exists() else "ours"
    sc, (sx, sy) = fr["sides"][key]["scale"], fr["sides"][key]["shift"]
    cols = []
    for c in json.loads((common.OUT / side / (case + "_stitches.json")).read_text())["colours"]:
        sews = [[(x * sc + sx, y * sc + sy) for x, y in b] for b in c["blocks"] if len(b) > 1]
        if sews:
            cols.append((tuple(int(v) for v in c["rgb"]), sews))
    return fr, cols


def measure(fr, cols, stop):
    ppm = fr["ppm"]
    Hmm, Wmm = fr["shape"][0] / ppm, fr["shape"][1] / ppm
    H, W = int(Hmm * K), int(Wmm * K)
    if stop is None:
        stop = int(np.argmax([sum(len(s) for s in sews) for _, sews in cols]))
    top = np.full((H, W), -1, np.int32)
    for i, (_, sews) in enumerate(cols):
        layer = np.zeros((H, W), np.uint8)
        for s in sews:
            cv2.polylines(layer, [np.round(np.array(s) * K).astype(np.int32)], False, 1, thickness=int(round(0.4 * K)))
        top[layer > 0] = i
    own = (top == stop).astype(np.uint8)
    r = int(1.5 * K)
    region = cv2.erode(own, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))).astype(bool)
    # stitches of this stop: direction statistics and thin-line map
    segs = []
    for s in cols[stop][1]:
        a = np.array(s)
        segs.append(np.hstack([a[:-1], a[1:]]))
    segs = np.vstack(segs)
    v = segs[:, 2:] - segs[:, :2]
    L = np.hypot(v[:, 0], v[:, 1])
    ang = np.mod(np.degrees(np.arctan2(v[:, 1], v[:, 0])), 180.0)
    long_ = L >= 2.0
    hist, edges = np.histogram(ang[long_], bins=360, range=(0, 180), weights=L[long_])
    coarse = edges[hist.argmax()] + 0.25
    d = np.mod(ang - coarse + 90.0, 180.0) - 90.0
    near = long_ & (np.abs(d) < 8.0)
    main = coarse + float(np.average(d[near], weights=L[near]))
    d = np.mod(ang - main + 90.0, 180.0) - 90.0
    along = np.abs(d) <= 25.0                                   # top fill passes (underlay runs at another angle)
    par = 100.0 * float((np.abs(d[long_ & along]) <= 2.0).mean())
    lines = np.zeros((H, W), np.uint8)
    for (x0, y0, x1, y1) in segs[along & (L >= 0.5)]:
        cv2.line(lines, (int(round(x0 * K)), int(round(y0 * K))), (int(round(x1 * K)), int(round(y1 * K))), 1, 1)
    dist = cv2.distanceTransform((lines == 0).astype(np.uint8), cv2.DIST_L2, 5) / K
    g = dist[region]
    res = dict(stop=stop, rgb=cols[stop][0], points=int(sum(len(s) for s in cols[stop][1])), region_mm2=round(float(region.sum()) / K / K, 1),
               fill_angle=round(main, 1), parallel_pct=round(par, 1),
               gap_p50_mm=round(float(np.percentile(g, 50)), 3), gap_p95_mm=round(float(np.percentile(g, 95)), 3),
               far_pct=round(100.0 * float((g > 0.15).mean()), 2))
    cloth = ed_render.fabric_for(cols)
    for tag, flip in (("bright_cv_pct", False), ("bright_cv_mirrored_pct", True)):
        blocks = cols if not flip else [(rgb, [[(Wmm - x, y) for x, y in s] for s in sews]) for rgb, sews in cols]
        im = trueview.render_blocks(blocks, K, 0.0, 0.0, H, W, cloth, workers=1)
        lum = (0.299 * im[..., 0] + 0.587 * im[..., 1] + 0.114 * im[..., 2]).astype(np.float32)
        b = cv2.GaussianBlur(lum, (0, 0), 0.5 * K)
        reg = region[:, ::-1] if flip else region
        res[tag] = round(100.0 * float(b[reg].std() / max(1e-6, b[reg].mean())), 2)
    return res, cloth


def tile(fr, cols, cloth, box, z=30.0):
    x0, y0, x1, y1 = fr["ink_box_mm"]
    cx0, cy0 = x0 + box[0] * (x1 - x0), y0 + box[1] * (y1 - y0)
    cx1, cy1 = x0 + box[2] * (x1 - x0), y0 + box[3] * (y1 - y0)
    w, h = int((cx1 - cx0) * z), int((cy1 - cy0) * z)
    return Image.fromarray(trueview.render_blocks(cols, z, cx0, cy0, h, w, cloth, workers=1))


def label(im, text):
    out = Image.new("RGB", (im.width, im.height + 30), "white")
    out.paste(im, (0, 30))
    ImageDraw.Draw(out).text((6, 4), text, fill="black", font=ImageFont.load_default(size=18))
    return out


def main():
    case, sides = sys.argv[1], sys.argv[2].split(",")
    box, stop = None, None
    if "--crop" in sys.argv:
        box = [float(v) for v in sys.argv[sys.argv.index("--crop") + 1].split(",")]
    if "--stop" in sys.argv:
        stop = int(sys.argv[sys.argv.index("--stop") + 1])
    out = {}
    tiles = []
    for side in sides:
        if not (common.OUT / side / (case + "_stitches.json")).exists():
            continue
        fr, cols = plan_in_frame(case, side)
        res, cloth = measure(fr, cols, stop if side not in ("theirs", "hand") else None)
        out[side] = res
        print("%-12s %-22s stop %d %-16s %6d pts  region %7.1f mm2  angle %6.1f  parallel %5.1f%%  gap p50 %.3f p95 %.3f  far>0.15mm %5.2f%%  bright cv %5.2f%% (mirrored %5.2f%%)" % (
            case, side, res["stop"], res["rgb"], res["points"], res["region_mm2"], res["fill_angle"], res["parallel_pct"], res["gap_p50_mm"], res["gap_p95_mm"],
            res["far_pct"], res["bright_cv_pct"], res["bright_cv_mirrored_pct"]), flush=True)
        if box:
            tiles.append(label(tile(fr, cols, cloth, box), side))
    f = common.OUT / "x-vcritic" / ("texture_%s.json" % case)
    f.write_text(json.dumps(out, indent=1))
    if tiles:
        w = sum(t.width for t in tiles) + 8 * (len(tiles) - 1)
        strip = Image.new("RGB", (w, max(t.height for t in tiles)), "white")
        x = 0
        for t in tiles:
            strip.paste(t, (x, 0))
            x += t.width + 8
        p = common.OUT / "x-vcritic" / ("texture_%s.png" % case)
        strip.save(p)
        print("picture:", p)


if __name__ == "__main__":
    main()
