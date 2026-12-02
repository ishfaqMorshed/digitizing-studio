#!/usr/bin/env python3
"""Eye review: how much thin thread (single runs, columns under about 0.7 mm) ends up ON TOP inside the design, and how much of
it is dark thread (L under 45) lying on a lighter one: the joining runs and twig lines an eye picks out.
Same top-thread simulation as reviewer A's machine_view.py.   python diag/paint/review-eye/thin_runs.py"""
import json, sys
from pathlib import Path
import cv2, numpy as np
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import paint_bench as pb
PPM = pb.PPM
def disc(r):
    r = max(1, int(round(r * PPM))); return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
print("%-11s %-13s %10s %12s %14s" % ("case", "engine", "thin mm2", "dark thin mm2", "approx run mm"))
for c in json.loads((pb.REF / "cases_paint.json").read_text()):
    rgb, design = pb.target(c)
    for name, folder in [("satin", "satin"), ("paint-colour", "paint-colour"), ("paint-layers", "paint-layers"), ("MERGED", "review-eye")]:
        seq = [k for k in json.loads((ROOT / "out/paint" / folder / (c["name"] + "_stitches.json")).read_text())["colours"] if k["blocks"]]
        shift, _ = pb.register(design, seq)
        L = [float(pb.to_lab(np.array([[k["rgb"]]], np.uint8))[0, 0, 0]) for k in seq]
        top = np.full(design.shape, -1, np.int32); thin = []
        for i, k in enumerate(seq):
            layer = np.zeros(design.shape, np.uint8)
            for b in k["blocks"]:
                if len(b) > 1:
                    cv2.polylines(layer, [np.round((np.array(b) + shift) * PPM).astype(np.int32)], False, 1, thickness=2)
            cl = cv2.morphologyEx(layer, cv2.MORPH_CLOSE, disc(0.2)) > 0
            solid = cv2.morphologyEx(cl.astype(np.uint8), cv2.MORPH_OPEN, disc(0.3)) > 0
            thin.append(cl & ~solid); top[cl] = i
        tt = np.zeros(design.shape, bool); dk = np.zeros(design.shape, bool)
        inner = cv2.erode(design.astype(np.uint8), disc(1.0)) > 0          # not the fur tips at the silhouette
        for i in range(len(seq)):
            m = thin[i] & (top == i) & inner
            tt |= m
            if L[i] < 45:
                dk |= m
        print("%-11s %-13s %10.0f %12.0f %14.0f" % (c["name"], name, tt.sum() / PPM ** 2, dk.sum() / PPM ** 2, dk.sum() / PPM ** 2 / 0.4))
