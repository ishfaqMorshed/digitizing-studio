"""Needle-point picture of a split satin (thread is drawn thin so the penetrations can be seen).
    python diag/p1/split_picture.py <case> <colour name> <out.png> <bench folder> [<bench folder> ...]
Finds the densest cluster of split points of that colour in the LAST folder given and draws the same
window for every folder: stitches as thin grey lines, needle points black, in-line (split) points red."""
import json, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, str(Path(__file__).parent))
import brick_check as B

case, colour, outp, folders = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:]
plans = [json.loads((Path(f) / (case + "_stitches.json")).read_text()) for f in folders]
found = [s for s in B.long_stitches(plans[-1]) if s["name"] == colour]
pts = np.vstack([s["pts"] for s in found])
best = max(range(len(pts)), key=lambda i: (np.hypot(*(pts - pts[i]).T) < 4).sum())
cx, cy = pts[np.hypot(*(pts - pts[best]).T) < 4].mean(axis=0)
shift0 = np.array(plans[-1]["centre"])
half, S = 5.5, 60
tiles = []
for f, plan in zip(folders, plans):
    sh = np.array(plan["centre"]) - shift0                    # same window in every plan
    img = Image.new("RGB", (int(2 * half * S), int(2 * half * S) + 30), "white"); dr = ImageDraw.Draw(img)
    red = []
    for c in plan["colours"]:
        if c["name"] != colour:
            continue
        for b in c["blocks"]:
            a, st = B.logical(b)
            q = (a - sh - [cx - half, cy - half]) * S + [0, 30]
            vis = (q[:, 0] > -S) & (q[:, 0] < 2 * half * S + S) & (q[:, 1] > -S) & (q[:, 1] < 2 * half * S + S + 30)
            for i in range(len(q) - 1):
                if vis[i] or vis[i + 1]:
                    dr.line([tuple(q[i]), tuple(q[i + 1])], fill=(150, 150, 150), width=2)
            for i in np.nonzero(vis)[0]:
                dr.ellipse([q[i, 0] - 3, q[i, 1] - 3, q[i, 0] + 3, q[i, 1] + 3], fill=(0, 0, 0))
            for i0, i1 in st:
                if i1 - i0 >= 2 and np.hypot(*(a[i1] - a[i0])) > B.CHORD_MIN:
                    red += [tuple(q[j]) for j in range(i0 + 1, i1) if vis[j]]
    for x, y in red:
        dr.ellipse([x - 6, y - 6, x + 6, y + 6], fill=(230, 0, 0))
    dr.rectangle([0, 0, img.width, 28], fill="white")
    dr.text((6, 4), "%s  (%d split points in view)" % (f, len(red)), fill="black", font=ImageFont.load_default(size=18))
    tiles.append(img)
sheet = Image.new("RGB", (sum(t.width for t in tiles) + 10 * (len(tiles) - 1), tiles[0].height), (200, 200, 200))
x = 0
for t in tiles:
    sheet.paste(t, (x, 0)); x += t.width + 10
sheet.save(outp); print(outp, sheet.size, "window centre (%.1f, %.1f) mm" % (cx, cy))
