#!/usr/bin/env python3
"""Which pieces does each letter become?  python diag/lettering/letters.py [outdir]"""
import pickle, sys
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
outdir = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "diag/lettering/out_baseline")
REC = pickle.load(open(outdir / "pieces.pkl", "rb"))
PPM = 16
lab, pieces = REC["lab"], REC["pieces"]
H, W = lab.shape
print("canvas", W / PPM, "x", H / PPM, "mm")
# palette index of silver: find by scanning pieces of pass 1
vals = np.unique(lab)
print("labels", vals)

# full-canvas index map of pieces
pid = np.full(lab.shape, -1, np.int32)
for i, p in enumerate(pieces):
    sl = p["sl"]
    pid[sl][p["m"]] = i

# identify colour index for each pass
pass_ci = {}
for i, p in enumerate(pieces):
    sl = p["sl"]
    v = lab[sl][p["m"]]
    v = v[v >= 0]
    if v.size:
        pass_ci.setdefault(p["pas"], np.bincount(v).argmax())
print("pass -> colour index", pass_ci)
silver = pass_ci[1]

cc, n = ndi.label(lab == silver, structure=np.ones((3, 3)))
objs = ndi.find_objects(cc)
rows = []
for k, sl in enumerate(objs, 1):
    m = cc[sl] == k
    area = m.sum() / PPM ** 2
    if area < 0.25:
        continue
    cy, cx = (sl[0].start + sl[0].stop) / 2 / PPM, (sl[1].start + sl[1].stop) / 2 / PPM
    ids, cnt = np.unique(pid[sl][m], return_counts=True)
    rows.append((cy, cx, k, area, sl, ids, cnt))
rows.sort(key=lambda r: (round(r[0] / 12), r[1]))
print("\nSILVER components (letters and others): centre mm, area, bbox mm, pieces")
for cy, cx, k, area, sl, ids, cnt in rows:
    bb = ((sl[1].stop - sl[1].start) / PPM, (sl[0].stop - sl[0].start) / PPM)
    print("comp %2d at (%.1f,%.1f) area %6.1f bbox %.1fx%.1f" % (k, cx, cy, area, bb[0], bb[1]))
    for i, c in zip(ids, cnt):
        if i < 0:
            print("     unassigned px: %.2f mm2" % (c / PPM ** 2))
            continue
        p = pieces[i]
        print("     piece %3d pass %d %-18s stroke=%d area %6.1f med %.2f p10 %.2f p90 %.2f len %5.1f blocks %d  (%.1f mm2 here)%s" % (
            i, p["pas"], p["method"], p["stroke"], p["area"], p["med"], p["p10"], p["p90"], p["length"], p["nblocks"], c / PPM ** 2,
            "".join("  [%s short %.1f long %.1f holes %d]" % (s["kind"], s["short"], s["long"], s["holes"]) for s in p["sub"])))

# picture: pieces coloured by method, per pass group
def method_colour(p):
    m = p["method"]
    if "tatami" in m and "blob" in m:
        return (150, 80, 200)
    if "tatami" in m:
        return (70, 130, 220)
    if "blob" in m:
        return (240, 140, 30)
    if m.startswith("satin"):
        return (30, 170, 80)
    if m.startswith("fine"):
        return (230, 60, 160)
    if m.startswith("run"):
        return (220, 30, 30)
    return (0, 0, 0)

for tag, passes in (("silver", (1, 6)), ("black", (4, 9)), ("yellow", (8,)), ("red", (3, 5)), ("orange", (2,)), ("grey", (7,))):
    img = np.full((H, W, 3), 245, np.uint8)
    img[lab >= 0] = (215, 215, 215)
    for i, p in enumerate(pieces):
        if p["pas"] not in passes:
            continue
        col = np.array(method_colour(p))
        # vary brightness per piece so neighbours are distinguishable
        col = np.clip(col * (0.75 + 0.5 * ((i * 37) % 10) / 10), 0, 255).astype(np.uint8)
        sl = p["sl"]
        img[sl][p["m"]] = col
        edge = p["m"] & ~ndi.binary_erosion(p["m"])
        img[sl][edge] = (20, 20, 20)
    im = Image.fromarray(img)
    d = ImageDraw.Draw(im)
    f = ImageFont.load_default(size=18)
    for i, p in enumerate(pieces):
        if p["pas"] not in passes or p["area"] < 3:
            continue
        ys, xs = np.nonzero(p["m"])
        j = len(ys) // 2
        d.text((p["sl"][1].start + xs[j] - 8, p["sl"][0].start + ys[j] - 8), str(i), fill=(255, 255, 255), font=f, stroke_width=2, stroke_fill=(0, 0, 0))
    im.save(outdir / ("pieces_%s.png" % tag))
print("legend: blue tatami, orange blob_satin, purple blob+tatami, green satin-along, pink fine-satin, red run")
