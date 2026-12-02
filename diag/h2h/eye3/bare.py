#!/usr/bin/env python3
"""eye3: where does each plan leave the artwork without thread?  Uses the scorer's own frame and painter.
  .venv/bin/python diag/h2h/eye3/bare.py <case>
Prints mm2 of unstitched artwork per side, split into 'drawn' (ink) and 'enclosed background colour',
lists the biggest unstitched patches (position as crop fractions) and writes
out/h2h/x-eye3/<case>_bare.jpg : artwork | Studio bare in magenta | Digitizer bare in magenta.
"""
import json, sys
from pathlib import Path
import numpy as np, cv2
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common, score
name = sys.argv[1]
case = common.cases(name)[0]
rgb, ink, foot, fabric = score.target(case)
fr = json.loads((ROOT / "out/h2h/frames" / (name + ".json")).read_text())
PPM = score.PPM
x0, y0, x1, y1 = fr["ink_box_mm"]
tiles = [rgb.copy()]
for side in ("ours", "theirs"):
    f = ROOT / "out/h2h" / side / (name + "_stitches.json")
    if side not in fr["sides"] or not f.exists():
        continue
    seq = [c for c in json.loads(f.read_text())["colours"] if c["blocks"]]
    top = score.paint(ink.shape, seq, fr["sides"][side]["scale"], np.array(fr["sides"][side]["shift"]))
    cover = top >= 0
    enclosed = foot & ~ink
    bare_ink, bare_enc = ink & ~cover, enclosed & ~cover
    print("%-7s drawn area %.0f mm2, bare %.1f mm2 (%.2f%%) | enclosed background-colour area %.0f mm2, bare %.1f mm2 (%.1f%%)" % (
        side, ink.sum() / PPM**2, bare_ink.sum() / PPM**2, 100 * bare_ink.sum() / max(1, ink.sum()),
        enclosed.sum() / PPM**2, bare_enc.sum() / PPM**2, 100 * bare_enc.sum() / max(1, enclosed.sum())))
    bare = foot & ~cover
    bare = cv2.morphologyEx(bare.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)).astype(bool)
    lab, n = ndi.label(bare)
    sizes = ndi.sum(bare, lab, range(1, n + 1)) / PPM**2
    order = np.argsort(sizes)[::-1][:12]
    for i in order:
        if sizes[i] < 1.0:
            break
        ys, xs = np.nonzero(lab == i + 1)
        cx, cy = xs.mean() / PPM, ys.mean() / PPM
        col = rgb[ys, xs].mean(0).round().astype(int).tolist()
        print("     %6.1f mm2 at crop frac (%.2f, %.2f), artwork colour there %s" % (sizes[i], (cx - x0) / (x1 - x0), (cy - y0) / (y1 - y0), col))
    t = rgb.copy()
    t[bare] = (255, 0, 255)
    tiles.append(t)
h = max(t.shape[0] for t in tiles)
out = np.full((h, sum(t.shape[1] for t in tiles) + 10 * (len(tiles) - 1), 3), 255, np.uint8)
x = 0
for t in tiles:
    out[:t.shape[0], x:x + t.shape[1]] = t; x += t.shape[1] + 10
s = min(1.0, 2000 / out.shape[1])
out = cv2.resize(out, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
cv2.imwrite(str(ROOT / "out/h2h/x-eye3" / (name + "_bare.jpg")), out[:, :, ::-1], [cv2.IMWRITE_JPEG_QUALITY, 88])
