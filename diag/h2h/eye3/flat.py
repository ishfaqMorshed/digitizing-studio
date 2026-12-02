#!/usr/bin/env python3
"""eye3: plain line drawing of a stitch plan in the h2h frame, one false colour per colour STOP
(sewing order), so layers and thread stops can be told apart - the thread renderer cannot show that.
  .venv/bin/python diag/h2h/eye3/flat.py <case> <side> <out.png> [fx0,fy0,fx1,fy1] [px_per_mm] [only=i,j]
"""
import json, sys
from pathlib import Path
import numpy as np, cv2
ROOT = Path(__file__).resolve().parents[3]
case, side, out = sys.argv[1:4]
box = [float(v) for v in sys.argv[4].split(",")] if len(sys.argv) > 4 else [0, 0, 1, 1]
k = float(sys.argv[5]) if len(sys.argv) > 5 else 12
only = None
for a in sys.argv[6:]:
    if a.startswith("only="):
        only = {int(v) for v in a[5:].split(",")}
fr = json.loads((ROOT / "out/h2h/frames" / (case + ".json")).read_text())
sc, (sx, sy) = fr["sides"][side]["scale"], fr["sides"][side]["shift"]
x0, y0, x1, y1 = fr["ink_box_mm"]
cx0, cy0 = x0 + box[0] * (x1 - x0), y0 + box[1] * (y1 - y0)
cx1, cy1 = x0 + box[2] * (x1 - x0), y0 + box[3] * (y1 - y0)
W, H = int((cx1 - cx0) * k), int((cy1 - cy0) * k)
d = json.loads((ROOT / "out/h2h" / side / (case + "_stitches.json")).read_text())
PAL = [(40, 40, 220), (40, 160, 40), (220, 120, 20), (160, 40, 160), (20, 180, 200), (120, 120, 120), (0, 0, 0), (200, 60, 120), (100, 80, 20), (60, 60, 160), (20, 120, 80), (180, 160, 0)]
img = np.full((H, W, 3), 255, np.uint8)
for i, c in enumerate(d["colours"]):
    if only is not None and i not in only:
        continue
    col = PAL[i % len(PAL)] if "true" not in sys.argv else tuple(int(v) for v in c["rgb"][::-1])
    for b in c["blocks"]:
        p = (np.array(b) * sc + [sx, sy] - [cx0, cy0]) * k
        cv2.polylines(img, [np.round(p * 8).astype(np.int32)], False, col, 1, cv2.LINE_AA, 3)
        for q in p:
            cv2.circle(img, (int(q[0]), int(q[1])), 1, col, -1)
leg = ["%d %s %s" % (i, c.get("name"), c["rgb"]) for i, c in enumerate(d["colours"])]
for i, t in enumerate(leg):
    if only is None or i in only:
        cv2.putText(img, t, (6, 16 + 16 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.45, PAL[i % len(PAL)], 1, cv2.LINE_AA)
cv2.imwrite(out, img)
print(out, img.shape)
