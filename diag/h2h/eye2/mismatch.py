#!/usr/bin/env python3
"""Where does the visible thread disagree with the artwork? One map and one table per design and tool.
Uses the harness's own target() and paint() (read-only import). Run with this folder's .venv python.

Categories (all at 16 px per mm, in the common frame):
  bare        drawn artwork with no thread on it                                  (magenta)
  on_bg_in    thread on background-coloured areas ENCLOSED by the design          (cyan)   counters, line-art interiors
  outside     thread outside the artwork's silhouette by more than 0.3 mm         (blue)
  peek        thread of colour A visible where the artwork shows another colour B or fabric,
              within 0.6 mm of an artwork colour boundary                          (orange) under-layer showing at an edge / overlap
  wrong       the same, deeper than 0.6 mm from any boundary                       (red)    a shape in the wrong thread
"""
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

HERE = Path(__file__).resolve()
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common
import score as S

PPM = S.PPM
OUT = ROOT / "out" / "h2h" / "x-eye2"
OUT.mkdir(parents=True, exist_ok=True)


def one(case, side, rgb, ink, foot, fabric):
    name = case["name"]
    fr = json.loads((common.OUT / "frames" / (name + ".json")).read_text())
    seq = [c for c in json.loads((common.OUT / side / (name + "_stitches.json")).read_text())["colours"] if c["blocks"]]
    scale, shift = fr["sides"][side]["scale"], np.array(fr["sides"][side]["shift"])
    top = S.paint(ink.shape, seq, scale, shift)
    cols, key_of = [], {}
    for c in seq:
        k = tuple(c["rgb"])
        if k not in key_of:
            key_of[k] = len(cols)
            cols.append(c.get("art_rgb") or c["rgb"])
    pass_label = np.array([key_of[tuple(c["rgb"])] for c in seq])
    T = np.where(top >= 0, pass_label[np.clip(top, 0, None)], -1)
    lab = S.to_lab(cv2.GaussianBlur(rgb, (0, 0), 0.1 * PPM))
    pal = S.to_lab(np.array([cols + [list(fabric)]], np.uint8))[0]
    near = ((lab[:, :, None, :] - pal[None, None]) ** 2).sum(axis=3).argmin(axis=2)
    A = np.where(near == len(cols), -1, near)          # artwork label: thread colour index or -1 = fabric colour
    A[~foot] = -1
    # distance to the nearest artwork colour boundary
    edge = np.zeros(A.shape, bool)
    edge[:-1] |= A[:-1] != A[1:]
    edge[1:] |= A[:-1] != A[1:]
    edge[:, :-1] |= A[:, :-1] != A[:, 1:]
    edge[:, 1:] |= A[:, :-1] != A[:, 1:]
    dist = ndi.distance_transform_edt(~edge) / PPM
    out_d = ndi.distance_transform_edt(~foot) / PPM
    cover = T >= 0
    mm2 = lambda m: round(float(m.sum()) / PPM ** 2, 1)
    bare = ink & ~cover
    on_bg_in = cover & foot & ~ink
    outside = cover & (out_d > 0.3)
    mism = cover & foot & ink & (T != A)
    peek = mism & (dist <= 0.6)
    wrong = mism & (dist > 0.6)
    res = dict(ink_mm2=mm2(ink), bare_mm2=mm2(bare), on_enclosed_bg_mm2=mm2(on_bg_in), outside_mm2=mm2(outside),
               peek_mm2=mm2(peek), wrong_mm2=mm2(wrong), threads=[])
    for k, col in enumerate(cols):
        vis = T == k
        res["threads"].append(dict(art_rgb=[int(v) for v in col], visible_mm2=mm2(vis),
                                   on_other_colour_edge_mm2=mm2(vis & peek), on_other_colour_deep_mm2=mm2(vis & wrong),
                                   on_enclosed_bg_mm2=mm2(vis & on_bg_in), on_fabric_outside_mm2=mm2(vis & ~foot)))
    # per artwork colour: how much of it carries the right thread
    res["art_colours"] = []
    for k, col in enumerate(cols):
        I = (A == k) & ink
        if I.sum():
            res["art_colours"].append(dict(art_rgb=[int(v) for v in col], drawn_mm2=mm2(I), right_thread_pct=round(100.0 * float((I & (T == k)).sum()) / I.sum(), 1),
                                           bare_pct=round(100.0 * float((I & ~cover).sum()) / I.sum(), 1)))
    # map: the visible thread in its artwork colour, problems painted over it
    img = np.empty(A.shape + (3,), np.uint8)
    img[:] = fabric
    for k, col in enumerate(cols):
        img[T == k] = col
    img = (0.55 * img + 0.45 * 255).astype(np.uint8)
    for m, colr in ((on_bg_in, (0, 200, 220)), (outside, (40, 60, 255)), (peek, (255, 140, 0)), (wrong, (230, 0, 0)), (bare, (255, 0, 255))):
        img[m] = colr
    return res, img


def main():
    allres = {}
    for case in common.cases(",".join(sys.argv[1:])):
        name = case["name"]
        rgb, ink, foot, fabric = S.target(case)
        tiles = [rgb]
        allres[name] = {}
        for side in ("ours", "theirs"):
            res, img = one(case, side, rgb, ink, foot, fabric)
            allres[name][side] = res
            tiles.append(img)
        h = max(t.shape[0] for t in tiles)
        sheet = np.full((h, sum(t.shape[1] for t in tiles) + 20, 3), 255, np.uint8)
        x = 0
        for t in tiles:
            sheet[:t.shape[0], x:x + t.shape[1]] = t
            x += t.shape[1] + 10
        Image.fromarray(sheet).save(OUT / (name + "_mismatch.png"))
        for side in ("ours", "theirs"):
            r = allres[name][side]
            print("%-11s %-6s ink %7.1f | bare %6.1f | thread on enclosed background %7.1f | outside>0.3mm %5.1f | other colour showing at edges %6.1f | wrong thread deep %6.1f   (mm2)" % (
                name, side, r["ink_mm2"], r["bare_mm2"], r["on_enclosed_bg_mm2"], r["outside_mm2"], r["peek_mm2"], r["wrong_mm2"]))
            for t in r["threads"]:
                print("      thread %-16s visible %7.1f  | on another colour: edge %6.1f deep %6.1f | on enclosed bg %7.1f | outside silhouette %5.1f" % (
                    t["art_rgb"], t["visible_mm2"], t["on_other_colour_edge_mm2"], t["on_other_colour_deep_mm2"], t["on_enclosed_bg_mm2"], t["on_fabric_outside_mm2"]))
            for a in r["art_colours"]:
                print("      artwork colour %-16s drawn %7.1f mm2: right thread on %5.1f%%, bare %5.1f%%" % (a["art_rgb"], a["drawn_mm2"], a["right_thread_pct"], a["bare_pct"]))
    (OUT / "mismatch.json").write_text(json.dumps(allres, indent=1))


if __name__ == "__main__":
    main()
