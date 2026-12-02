#!/usr/bin/env python3
"""eye3: read out/h2h/x-eye3/<case>_labelled.json (from label_theirs.py) and report
 - objects by stitch type, with where they are (fractions of the artwork box, like --crop)
 - underlay / walk / link thread that no later top stitching covers (same rule as the
   Embroidery Digitizer's own devtools/exposed.py: top stitches painted 0.8 mm wide)
 - top-stitch length statistics per object kind
Usage: .venv/bin/python diag/h2h/eye3/analyse_labelled.py tiger
"""
import json, math, sys
from pathlib import Path
import numpy as np, cv2
ROOT = Path(__file__).resolve().parents[3]
name = sys.argv[1]
SUFFIX = "_noroute" if "noroute" in sys.argv else ""
d = json.loads((ROOT / "out/h2h/x-eye3" / (name + SUFFIX + "_labelled.json")).read_text())
fr = json.loads((ROOT / "out/h2h/frames" / (name + ".json")).read_text())
sc, (sx, sy) = fr["sides"]["theirs"]["scale"], fr["sides"]["theirs"]["shift"]
x0, y0, x1, y1 = fr["ink_box_mm"]
def frac(p):
    return ((p[0] * sc + sx - x0) / (x1 - x0), (p[1] * sc + sy - y0) / (y1 - y0))
objs = {o["id"]: o for o in d["objects"]}
print("colours:", {k: (v["thread"], v["rgb"], v["art"]) for k, v in d["colours"].items()})
print("objects by kind:")
for o in d["objects"]:
    sh = np.array(o["shell"])
    a, b = frac(sh.min(0)), frac(sh.max(0))
    if o["kind"] != "satin" or "-v" in sys.argv:
        print("  %-4s %-6s %-4s width %.2f st %5d box frac x %.2f-%.2f y %.2f-%.2f notes %s" % (o["id"], o["kind"], o["color"], o["width"], o["stitches"], a[0], b[0], a[1], b[1], o["notes"]))
# segments in machine order
segs = []
for r in d["runs"]:
    pts, lab = r["pts"], r["lab"]
    for i in range(1, len(pts)):
        segs.append((pts[i - 1], pts[i], lab[i], r["oid"]))
print("segments by label:", {k: sum(1 for s in segs if s[2] == k) for k in sorted({s[2] for s in segs})})
RES = 10
allp = np.array([p for a, b, *_ in segs for p in (a, b)])
mx, my = allp.min(0) - 2
W, H = int((allp[:, 0].max() - mx + 2) * RES), int((allp[:, 1].max() - my + 2) * RES)
cov = np.zeros((H, W), np.uint8)
P = lambda q: (int((q[0] - mx) * RES), int((q[1] - my) * RES))
exposed, bad = {}, []
for a, b, lab, oid in reversed(segs):
    if lab == "top":
        cv2.line(cov, P(a), P(b), 1, max(1, int(0.8 * RES)))
        continue
    L = math.dist(a, b)
    if L < 0.3:
        continue
    n = max(2, int(L / 0.2)); miss = 0
    for t in np.linspace(0, 1, n):
        x, y = P((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
        if not (0 <= x < W and 0 <= y < H) or not cov[y, x]:
            miss += 1
    ex = L * miss / n
    if ex > 0.3:
        exposed[(lab, oid)] = exposed.get((lab, oid), 0.0) + ex
        bad.append((a, b, lab, oid, ex))
tot = {}
for (lab, oid), v in exposed.items():
    tot[lab] = tot.get(lab, 0) + v
print("exposed mm by kind:", {k: round(v) for k, v in tot.items()})
print("worst objects:")
for v, lab, oid in sorted(((v, lab, oid) for (lab, oid), v in exposed.items()), reverse=True)[:12]:
    o = objs[oid]
    pts = [frac(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)) for a, b, l, i, e in bad if i == oid and l == lab]
    cx, cy = np.median(np.array(pts), axis=0)
    print("  %5.1f mm %-8s %-4s %-6s %-4s around frac (%.2f, %.2f)" % (v, lab, oid, o["kind"], o["color"], cx, cy))
# where is the exposed thread: 10 x 10 grid over the artwork box
grid = np.zeros((10, 10))
for a, b, lab, oid, ex in bad:
    fx, fy = frac(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2))
    if 0 <= fx < 1 and 0 <= fy < 1:
        grid[int(fy * 10), int(fx * 10)] += ex
print("exposed mm per tenth of the box (rows = y, cols = x):")
for row in grid:
    print("   " + " ".join("%4.0f" % v for v in row))
json.dump([dict(a=a, b=b, lab=lab, oid=oid, ex=ex) for a, b, lab, oid, ex in bad], open(ROOT / "out/h2h/x-eye3" / (name + SUFFIX + "_exposed.json"), "w"))
# top stitch lengths by object kind
for kind in ("satin", "fill", "run"):
    L = np.array([math.dist(a, b) for a, b, lab, oid in segs if lab == "top" and objs[oid]["kind"] == kind])
    if len(L):
        print("top stitches in %-5s objects: n %6d median %.2f p90 %.2f max %.2f  <0.5mm %.1f%%  >5mm %d  >7mm %d" % (
            kind, len(L), np.median(L), np.percentile(L, 90), L.max(), 100 * (L < 0.5).mean(), (L > 5).sum(), (L > 7).sum()))
