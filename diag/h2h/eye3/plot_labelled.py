#!/usr/bin/env python3
"""eye3: line drawing of the Embroidery Digitizer's plan with stitch KINDS told apart (from label_theirs.py):
top stitches in the thread's own colour (thin), underlay in blue, hidden walks in green, links in grey, and
every underlay / walk / link segment that no later top stitch covers (same rule as its devtools/exposed.py) in RED.
  .venv/bin/python diag/h2h/eye3/plot_labelled.py <case> <out.png> fx0,fy0,fx1,fy1 [px_per_mm]
"""
import json, sys
from pathlib import Path
import numpy as np, cv2
ROOT = Path(__file__).resolve().parents[3]
case, out, box = sys.argv[1:4]
k = float(sys.argv[4]) if len(sys.argv) > 4 else 40
fr = json.loads((ROOT / "out/h2h/frames" / (case + ".json")).read_text())
sc, (sx, sy) = fr["sides"]["theirs"]["scale"], fr["sides"]["theirs"]["shift"]
x0, y0, x1, y1 = fr["ink_box_mm"]
b = [float(v) for v in box.split(",")]
cx0, cy0 = x0 + b[0] * (x1 - x0), y0 + b[1] * (y1 - y0)
cx1, cy1 = x0 + b[2] * (x1 - x0), y0 + b[3] * (y1 - y0)
W, H = int((cx1 - cx0) * k), int((cy1 - cy0) * k)
d = json.loads((ROOT / "out/h2h/x-eye3" / (case + "_labelled.json")).read_text())
ex = json.loads((ROOT / "out/h2h/x-eye3" / (case + "_exposed.json")).read_text())
objs = {o["id"]: o for o in d["objects"]}
img = np.full((H, W, 3), 235, np.uint8)
P = lambda q: (int(round(((q[0] * sc + sx) - cx0) * k * 8)), int(round(((q[1] * sc + sy) - cy0) * k * 8)))
def tone(rgb):
    r, g, bl = rgb
    if r + g + bl > 600:
        return (255, 255, 255)
    return (int(bl * 0.6 + 80), int(g * 0.6 + 80), int(r * 0.6 + 80))
# top stitches first as wide soft strokes, so coverage reads as an area
for r in d["runs"]:
    col = tone(d["colours"][objs[r["oid"]]["color"]]["rgb"])
    pts, lab = r["pts"], r["lab"]
    for i in range(1, len(pts)):
        if lab[i] == "top":
            cv2.line(img, P(pts[i - 1]), P(pts[i]), col, max(1, int(0.38 * k)), cv2.LINE_AA, 3)
for r in d["runs"]:
    pts, lab = r["pts"], r["lab"]
    for i in range(1, len(pts)):
        if lab[i] == "top":
            cv2.line(img, P(pts[i - 1]), P(pts[i]), (150, 150, 150), 1, cv2.LINE_AA, 3)
for r in d["runs"]:
    pts, lab = r["pts"], r["lab"]
    for i in range(1, len(pts)):
        c = {"underlay": (220, 120, 0), "walk": (0, 160, 0), "link": (120, 120, 120)}.get(lab[i])
        if c:
            cv2.line(img, P(pts[i - 1]), P(pts[i]), c, 1, cv2.LINE_AA, 3)
for e in ex:
    cv2.line(img, P(e["a"]), P(e["b"]), (0, 0, 255), 3, cv2.LINE_AA, 3)
cv2.putText(img, "top = thread colour, underlay = blue, hidden walk = green, NOT covered by later top stitching = RED", (8, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 1, cv2.LINE_AA)
Path(out).parent.mkdir(parents=True, exist_ok=True)
cv2.imwrite(out, img)
print(out, img.shape)
