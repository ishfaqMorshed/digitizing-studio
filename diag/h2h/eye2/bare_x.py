#!/usr/bin/env python3
"""Where is the artwork left bare in a variant, compared with the current Studio result? (magenta = bare)"""
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common
import score as S

PPM = S.PPM
X = common.OUT / "x-eye2"
variant = sys.argv[1]
for case in common.cases(",".join(sys.argv[2:])):
    name = case["name"]
    rgb, ink, foot, fabric = S.target(case)
    fr = json.loads((common.OUT / "frames" / (name + ".json")).read_text())
    vm = json.loads((X / variant / "metrics.json").read_text())[name]["frame"]
    tiles = []
    for label, path, sc, sh in (("now", common.OUT / "ours" / (name + "_stitches.json"), fr["sides"]["ours"]["scale"], fr["sides"]["ours"]["shift"]),
                                (variant, X / variant / (name + "_stitches.json"), vm["scale"], vm["shift"]),
                                ("digitizer", common.OUT / "theirs" / (name + "_stitches.json"), fr["sides"]["theirs"]["scale"], fr["sides"]["theirs"]["shift"])):
        seq = [c for c in json.loads(Path(path).read_text())["colours"] if c["blocks"]]
        top = S.paint(ink.shape, seq, sc, np.array(sh))
        bare = ink & (top < 0)
        lbl, n = ndi.label(bare)
        sizes = ndi.sum(bare, lbl, index=np.arange(1, n + 1)) / PPM ** 2 if n else np.array([])
        # how far inside the drawn shapes is the bare area? (edge shortfall vs holes inside)
        d_in = ndi.distance_transform_edt(ink) / PPM
        print("%-11s %-10s bare %6.1f mm2 (%.2f%% of the artwork) in %4d patches; %5.1f mm2 lies within 0.3 mm of the artwork's outline, %5.1f mm2 deeper; largest patches %s mm2" % (
            name, label, bare.sum() / PPM ** 2, 100.0 * bare.sum() / ink.sum(), n, (bare & (d_in <= 0.3)).sum() / PPM ** 2, (bare & (d_in > 0.3)).sum() / PPM ** 2,
            [round(float(v), 1) for v in sorted(sizes, reverse=True)[:4]]))
        img = (0.5 * rgb + 0.5 * 255).astype(np.uint8)
        img[cv2.dilate(bare.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0] = (255, 0, 255)
        tiles.append(img)
    sheet = np.full((tiles[0].shape[0], sum(t.shape[1] for t in tiles) + 20, 3), 255, np.uint8)
    x = 0
    for t in tiles:
        sheet[:, x:x + t.shape[1]] = t
        x += t.shape[1] + 10
    Image.fromarray(sheet).save(X / ("%s_bare_%s.png" % (name, variant)))
