"""Scratch: is a stroke's centreline in the middle of its band?"""
import sys, json
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi
from PIL import Image, ImageDraw
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import bench
eng = bench.load_module(ROOT / "engines/paint-layers/digitize.py", "digitize")
P = eng.PPM
lab, pal, _ = eng.read_svg(str(ROOT / "out/paint/paint-layers/muuu_127_vector.svg"), 127, 127, set())
k = min(range(len(pal)), key=lambda i: sum(pal[i]))
print("black is", k, pal[k])
cc, n = ndi.label(lab == k, structure=np.ones((3, 3)))
X, Y = 118.3, 22.0
ids = np.unique(cc[int(Y * P) - 12:int(Y * P) + 12, int(X * P) - 12:int(X * P) + 12])
ids = ids[ids > 0]
sl = eng.padded(ndi.find_objects(cc)[ids[0] - 1], lab.shape)
piece = cc[sl] == ids[0]
parts = eng.paint_split(piece, sl, lab.shape)
print([(p["stroke"], round(p["area"], 1), round(p["med"], 2)) for p in parts])
x = max((p for p in parts if p["stroke"]), key=lambda p: p["area"])
m, dt, s2 = x["m"], x["dt"], x["sl"]
off = (s2[0].start, s2[1].start)
blocks = eng.paint_strokes(m, dt, {"spacing": 0.42, "pull": 0.18, "bold": 0.0}, off)
pts = np.vstack([np.array(b) for b in blocks])
px = np.round(pts[:, 0] * P).astype(int) - off[1]; py = np.round(pts[:, 1] * P).astype(int) - off[0]
ok = (px >= 0) & (px < m.shape[1]) & (py >= 0) & (py < m.shape[0])
inside = m[py[ok], px[ok]]
print("needle points %d, inside the piece %.2f, mean dt at points %.2f mm (median half-width of the band %.2f mm)" % (
    len(pts), inside.mean(), dt[py[ok], px[ok]].mean() / P, x["med"] / 2))
# the raw skeleton against the mask
br = eng.skeleton_branches(m, dt, 0.5 * P)
sk = np.array([q for _, _, p in br for q in p])
print("skeleton pixels %d, mean dt on the skeleton %.2f mm" % (len(sk), dt[sk[:, 0], sk[:, 1]].mean() / P))
a = eng.prep_branch(max(br, key=lambda b: len(b[2]))[2], dt, False, False, False, m, off)
ax = np.round(a[:, 0] * P).astype(int) - off[1]; ay = np.round(a[:, 1] * P).astype(int) - off[0]
print("longest branch after prep: mean dt %.2f mm, half-width stored %.2f mm" % (dt[np.clip(ay, 0, m.shape[0] - 1), np.clip(ax, 0, m.shape[1] - 1)].mean() / P, a[:, 2].mean()))

# every branch: mean dt along the prepared centreline, raw vs smoothed
from collections import defaultdict
deg = defaultdict(int)
for u, v, _ in br:
    deg[u] += 1; deg[v] += 1
rows = []
for u, v, p in br:
    raw = np.mean([dt[r, c] for r, c in p]) / P
    a = eng.prep_branch(p, dt, deg[u] == 1, deg[v] == 1, False, m, off)
    ax = np.clip(np.round(a[:, 0] * P).astype(int) - off[1], 0, m.shape[1] - 1); ay = np.clip(np.round(a[:, 1] * P).astype(int) - off[0], 0, m.shape[0] - 1)
    sm = dt[ay, ax].mean() / P
    rows.append((len(p) / P, raw, sm, float((dt[ay, ax] == 0).mean())))
rows.sort(reverse=True)
print("branches %d; length mm, mean dt raw, mean dt after prep, share of prepared points outside the mask" % len(rows))
for r in rows[:14]:
    print("  %6.1f  %.2f  %.2f  %.2f" % r)
tot = sum(r[0] for r in rows)
print("length-weighted: raw %.2f, prepared %.2f, outside %.2f" % (sum(r[0] * r[1] for r in rows) / tot, sum(r[0] * r[2] for r in rows) / tot, sum(r[0] * r[3] for r in rows) / tot))

b = np.array(blocks[0])
step = np.hypot(*np.diff(b, axis=0).T)
bx = np.clip(np.round(b[:, 0] * P).astype(int) - off[1], 0, m.shape[1] - 1); by = np.clip(np.round(b[:, 1] * P).astype(int) - off[0], 0, m.shape[0] - 1)
d = dt[by, bx] / P
print("block: %d points; step histogram (mm):" % len(b), np.histogram(step, bins=[0, 0.3, 0.6, 1.0, 1.4, 1.6, 2.1, 3, 10])[0])
runlike = np.r_[False, (step > 1.3) & (step < 1.7)]
print("points reached by a ~1.5 mm step: %d, mean dt there %.2f mm, share outside the mask %.2f" % (runlike.sum(), d[runlike].mean(), (d[runlike] == 0).mean()))
two = np.r_[False, (step > 1.8) & (step < 2.2)]
print("points reached by a ~2.0 mm step: %d, mean dt there %.2f mm, share outside %.2f" % (two.sum(), d[two].mean() if two.any() else 0, (d[two] == 0).mean() if two.any() else 0))
print("first 12 points:", np.round(b[:12], 2).tolist())

u, v, p = max(br, key=lambda b: len(b[2]))
a = eng.prep_branch(p, dt, deg[u] == 1, deg[v] == 1, False, m, off)
w = eng.prep_branch(p, dt, deg[u] == 1, deg[v] == 1, True, m, off)
print("a", a.shape, "w", w.shape)
rp = np.array(eng.run_points(a, 1.5))
rx = np.clip(np.round(rp[:, 0] * P).astype(int) - off[1], 0, m.shape[1] - 1); ry = np.clip(np.round(rp[:, 1] * P).astype(int) - off[0], 0, m.shape[0] - 1)
print("run_points on the longest branch: %d points, mean dt %.2f, outside %.2f" % (len(rp), dt[ry, rx].mean() / P, (dt[ry, rx] == 0).mean()))
secs = eng.split_sections(a, eng.PAINT_SATIN_ON, eng.PAINT_SATIN_OFF)
print("sections", [(i0, i1, s) for i0, i1, s in secs][:10], "widths: median %.2f" % np.median(2 * a[:, 2]))
for i0, i1, sat in secs[:6]:
    f = a[i0:i1 + 1]
    rp = np.array(eng.run_points(f, 2.0 if sat else 1.5))
    rx = np.clip(np.round(rp[:, 0] * P).astype(int) - off[1], 0, m.shape[1] - 1); ry = np.clip(np.round(rp[:, 1] * P).astype(int) - off[0], 0, m.shape[0] - 1)
    print("  section %d-%d sat %s: %d run points, mean dt %.2f" % (i0, i1, sat, len(rp), dt[ry, rx].mean() / P))
    if sat:
        sp = np.array(eng.satin_along(f[::-1], 0.42, 0.18, mask=m, off=off, bold=0.0, taper=(True, True), key_min=eng.PAINT_SATIN_MIN))
        mid = (sp[:-1] + sp[1:]) / 2
        mx = np.clip(np.round(mid[:, 0] * P).astype(int) - off[1], 0, m.shape[1] - 1); my = np.clip(np.round(mid[:, 1] * P).astype(int) - off[0], 0, m.shape[0] - 1)
        wid = np.hypot(*np.diff(sp, axis=0).T)
        print("     satin: %d points, stitch length median %.2f mm, mean dt at stitch middles %.2f (band half-width %.2f)" % (len(sp), np.median(wid), dt[my, mx].mean() / P, f[:, 2].mean()))

# picture: the piece mask (grey), the skeleton (green) and the needle points of paint_strokes (red line, blue dots)
x0, y0, x1, y1 = 110, 14, 122, 28
Z = 60
sub = np.zeros((int((y1 - y0) * P), int((x1 - x0) * P)), bool)
ys, xs = np.nonzero(m)
gy, gx = ys + off[0] - int(y0 * P), xs + off[1] - int(x0 * P)
ok = (gy >= 0) & (gy < sub.shape[0]) & (gx >= 0) & (gx < sub.shape[1])
sub[gy[ok], gx[ok]] = True
img = Image.fromarray(np.where(sub, 150, 240).astype(np.uint8)).convert("RGB").resize((int((x1 - x0) * Z), int((y1 - y0) * Z)), Image.NEAREST)
dr = ImageDraw.Draw(img)
for r, c in sk:
    X_, Y_ = ((c + off[1]) / P - x0) * Z, ((r + off[0]) / P - y0) * Z
    if 0 <= X_ < img.width and 0 <= Y_ < img.height:
        dr.point((X_, Y_), fill=(0, 200, 0))
pts = [((x - x0) * Z, (y - y0) * Z) for x, y in blocks[0]]
dr.line(pts, fill=(255, 0, 0), width=1)
for x, y in pts:
    if 0 <= x < img.width and 0 <= y < img.height:
        dr.ellipse([x - 3, y - 3, x + 3, y + 3], fill=(0, 0, 160))
img.save(ROOT / "diag/paint/paint-layers/stroke_debug.png")
