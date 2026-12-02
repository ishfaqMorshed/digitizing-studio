#!/usr/bin/env python3
"""Thread lying visibly across the design where its colour is not drawn (connecting stitches, travel runs,
stray stitches). For every stitch: the stretches that are (a) on top in the simulation, (b) more than OFF mm
outside the drawn shape of their own colour, and (c) at least MINRUN mm long. Sum = 'exposed thread' in mm.
Uses the harness's own target() and paint() (read-only). Simulation only."""
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common
import score as S

PPM = S.PPM
OFF, MINRUN, STEP = 0.35, 0.8, 0.1
OUT = ROOT / "out" / "h2h" / "x-eye2"


def run(case, side, rgb, ink, foot, fabric, draw):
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
    lab = S.to_lab(cv2.GaussianBlur(rgb, (0, 0), 0.1 * PPM))
    pal = S.to_lab(np.array([cols + [list(fabric)]], np.uint8))[0]
    near = ((lab[:, :, None, :] - pal[None, None]) ** 2).sum(axis=3).argmin(axis=2)
    H, W = near.shape
    # distance (mm) from the drawn shape of every thread colour; a thread in the fabric's colour: drawn = enclosed background
    dist = []
    for k in range(len(cols)):
        own = near == k
        if np.linalg.norm(pal[k] - pal[-1]) < 10:
            own = ((near == k) | (near == len(cols))) & foot
        dist.append(ndi.distance_transform_edt(~own) / PPM)
    pass_top = {}
    total, worst, n_runs = 0.0, [], 0
    for i, c in enumerate(seq):
        k = key_of[tuple(c["rgb"])]
        same = np.array([key_of[tuple(s["rgb"])] == k for s in seq])
        vis = (top >= 0) & same[np.clip(top, 0, None)]          # this colour is the visible thread here
        for b in c["blocks"]:
            a = np.array(b, float) * scale + shift
            for p, q in zip(a[:-1], a[1:]):
                L = float(np.hypot(*(q - p)))
                if L < MINRUN:
                    continue
                n = max(2, int(L / STEP) + 1)
                t = np.linspace(0, 1, n)
                pts = p[None] + (q - p)[None] * t[:, None]
                xi = np.clip(np.round(pts[:, 0] * PPM).astype(int), 0, W - 1)
                yi = np.clip(np.round(pts[:, 1] * PPM).astype(int), 0, H - 1)
                off = (dist[k][yi, xi] > OFF) & vis[yi, xi]
                # contiguous off-shape stretches
                j = 0
                while j < n:
                    if off[j]:
                        e = j
                        while e + 1 < n and off[e + 1]:
                            e += 1
                        seg = (e - j) * L / (n - 1)
                        if seg >= MINRUN:
                            total += seg
                            n_runs += 1
                            worst.append((seg, i, c.get("name"), [round(float(v), 1) for v in pts[j]], [round(float(v), 1) for v in pts[e]]))
                            if draw is not None:
                                cv2.line(draw, tuple(np.round(pts[j] * PPM).astype(int)), tuple(np.round(pts[e] * PPM).astype(int)), (255, 0, 0), 3)
                        j = e + 1
                    else:
                        j += 1
    worst.sort(reverse=True)
    return total, n_runs, worst[:6]


for case in common.cases(",".join(sys.argv[1:])):
    name = case["name"]
    rgb, ink, foot, fabric = S.target(case)
    tiles = []
    for side in ("ours", "theirs"):
        draw = (0.45 * rgb + 0.55 * 255).astype(np.uint8)
        total, n, worst = run(case, side, rgb, ink, foot, fabric, draw)
        tiles.append(draw)
        print("%-11s %-6s exposed thread off its own shape: %6.1f mm in %3d stretches" % (name, side, total, n))
        for w in worst:
            print("        %.1f mm  pass %d %-24s from %s to %s (frame mm)" % w)
    sheet = np.full((tiles[0].shape[0], tiles[0].shape[1] * 2 + 10, 3), 255, np.uint8)
    sheet[:, :tiles[0].shape[1]] = tiles[0]
    sheet[:, tiles[0].shape[1] + 10:] = tiles[1]
    Image.fromarray(sheet).save(OUT / (name + "_exposed.png"))
