#!/usr/bin/env python3
"""Where are the 'invented' stitched edges (edge_extra_pct) and the 'lost' artwork edges (edge_lost_pct)?
Re-does the scorer's own computation (read-only import) and draws them: extra = red, lost = blue."""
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
OUT = ROOT / "out" / "h2h" / "x-eye2"

for case in common.cases(",".join(sys.argv[1:])):
    name = case["name"]
    rgb, ink, foot, fabric = S.target(case)
    fr = json.loads((common.OUT / "frames" / (name + ".json")).read_text())
    tiles = []
    for side in ("ours", "theirs"):
        seq = [c for c in json.loads((common.OUT / side / (name + "_stitches.json")).read_text())["colours"] if c["blocks"]]
        top = S.paint(ink.shape, seq, fr["sides"][side]["scale"], np.array(fr["sides"][side]["shift"]))
        res, ideal, T = S.edges(rgb, foot, fabric, seq, top)
        ncol = int(max(ideal.max(), T.max())) + 1
        ker3 = np.ones((3, 3), np.uint8)
        img = (0.5 * rgb + 0.5 * 255).astype(np.uint8)
        print("%s / %s  edge_extra %.2f%%  edge_lost %.2f%%" % (name, side, res.get("edge_extra_pct", -1), res.get("edge_lost_pct", -1)))
        for k in range(ncol):
            I, M = ideal == k, T == k
            if I.sum() < PPM * PPM or M.sum() < PPM * PPM:
                print("   colour %d: skipped by the scorer (drawn %.1f mm2, stitched-visible %.1f mm2)" % (k, I.sum() / PPM ** 2, M.sum() / PPM ** 2))
                continue
            phi = (ndi.distance_transform_edt(~I) - ndi.distance_transform_edt(I)) / PPM
            mb = M & ~cv2.erode(M.astype(np.uint8), ker3).astype(bool)
            ex = mb & (np.abs(phi) > S.MATCH)
            ib = I & ~cv2.erode(I.astype(np.uint8), ker3).astype(bool)
            to_m = ndi.distance_transform_edt(~mb) / PPM
            lo = ib & (to_m > S.MATCH)
            # split the extra edge pixels: inside the drawn shape of this colour (holes in the thread) or outside it (thread where another colour is drawn)
            inside = ex & (phi < 0)
            lab_ex, n_ex = ndi.label(cv2.dilate(ex.astype(np.uint8), np.ones((5, 5), np.uint8)))
            print("   colour %d: stitched edge px %d, extra %d (inside its own drawn shape %d = holes/slots in the thread, outside %d), in %d clusters; lost artwork edge px %d of %d" % (
                k, int(mb.sum()), int(ex.sum()), int(inside.sum()), int((ex & (phi >= 0)).sum()), n_ex, int(lo.sum()), int(ib.sum())))
            img[cv2.dilate(ex.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0] = (230, 0, 0)
            img[cv2.dilate(lo.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0] = (0, 60, 255)
        tiles.append(img)
    sheet = np.full((tiles[0].shape[0], tiles[0].shape[1] * 2 + 10, 3), 255, np.uint8)
    sheet[:, :tiles[0].shape[1]] = tiles[0]
    sheet[:, tiles[0].shape[1] + 10:] = tiles[1]
    Image.fromarray(sheet).save(OUT / (name + "_extra_lost.png"))
