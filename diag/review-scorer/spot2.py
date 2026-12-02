"""Reviewer's independent checks of numbers 2, 3, 4 on the baseline saints (no qa.py import)."""
import json, sys
from pathlib import Path
import numpy as np, cv2
from scipy import ndimage as ndi
from PIL import Image
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import bench
ref = bench.load_module(bench.REF / "digitize.py", "digitize_ref")
P = ref.PPM
RUN = ROOT / "diag/review-scorer/bench_baseline"
lab, pal, size = ref.read_svg(bench.REF / "saints_vector.svg", 88, 88, set())
data = json.loads((RUN / "saints_stitches.json").read_text())
shift = np.array([lab.shape[1] / P / 2 - data["centre"][0], lab.shape[0] / P / 2 - data["centre"][1]])
top = bench.simulate(lab.shape, data["colours"], shift, pal, P)
ys, xs = np.where(lab != -1); ox, oy = xs.min() / P, ys.min() / P
print("=== number 2, thin detail: my definition = pixels of a colour whose local width is under 1.0 mm,")
print("    local width = 2 x the largest inscribed-circle radius covering the pixel (EDT-based opening, radius 0.5 mm), no clean-up")
for k, rgb in enumerate(pal):
    m = lab == k
    d = ndi.distance_transform_edt(m)
    core = d > 0.5 * P                       # centres of discs of radius 0.5 mm that fit
    reach = ndi.distance_transform_edt(~core) <= 0.5 * P
    thin = m & ~reach
    a = thin.sum() / P ** 2
    if a < 2: continue
    print("    #%02x%02x%02x thin %6.1f mm2  own thread on top %5.1f %%" % (tuple(rgb) + (a, 100 * (thin & (top == k)).sum() / thin.sum())))
print("    qa.py: black 662.4 mm2 88.7 %, red 14.7 mm2 78.8 %, gold 269.8 mm2 41.2 %")

print("\n=== number 3, enclosed regions: my definition = a 4-connected region of one colour (or fabric), 1-40 mm2,")
print("    whose 1-px border touches exactly one other label (strict) / one label on >= 80 % of the border (loose)")
found = []
for k in range(-1, len(pal)):
    cc, n = ndi.label(lab == k)
    areas = ndi.sum(lab == k, cc, range(1, n + 1)) / P ** 2
    for j, sl in enumerate(ndi.find_objects(cc), 1):
        a = areas[j - 1]
        if not (1 <= a <= 40): continue
        s2 = tuple(slice(max(0, s.start - 14), min(dm, s.stop + 14)) for s, dm in zip(sl, lab.shape))
        m = cc[s2] == j
        ring = ndi.binary_dilation(m) & ~m
        vals, cnt = np.unique(lab[s2][ring], return_counts=True)
        b = int(vals[cnt.argmax()]); share = cnt.max() / cnt.sum()
        yy, xx = np.nonzero(m)
        # stitched: own-colour top thread inside the drawn region only (lower bound), and in the region grown by 0.75 mm
        t = top[s2]
        inside = (m & (t == k)).sum() / P ** 2
        found.append((k, b, share, a, (xx.mean() + s2[1].start) / P - ox, (yy.mean() + s2[0].start) / P - oy, inside, len(vals)))
nm = lambda k: "fabric" if k < 0 else "#%02x%02x%02x" % tuple(pal[k])
strict = [f for f in found if f[7] == 1 and f[1] != -1]
loose = [f for f in found if f[2] >= 0.8 and f[1] != -1]
print("    1-40 mm2 regions in all: %d; strict enclosed: %d; loose (>=80 %% one neighbour): %d   (qa.py: 16)" % (len(found), len(strict), len(loose)))
for f in sorted(loose, key=lambda f: (f[5], f[4])):
    print("      %-8s in %-8s at (%5.1f,%5.1f)  drawn %5.1f mm2  border share %.2f  own thread inside drawn region %5.1f mm2 (%.2f)%s" % (
        nm(f[0]), nm(f[1]), f[4], f[5], f[3], f[2], f[6], f[6] / f[3], "" if f[7] == 1 else "  [touches %d labels]" % f[7]))
qa = json.loads((ROOT / "diag/review-scorer/min_baseline/qa.json").read_text())["cases"]["saints"]
print("    qa.py's 16:")
for r in sorted(qa["enclosed"]["all"], key=lambda r: (r["y_mm"], r["x_mm"])):
    print("      %-8s in %-8s at (%5.1f,%5.1f)  drawn %5.1f  stitched %5.1f  ratio %.2f" % (r["colour"][:7], r["inside"][:7], r["x_mm"], r["y_mm"], r["drawn_mm2"], r["stitched_mm2"], r["ratio"]))

print("\n=== number 4, erosion: my calculation for every 4-connected region >= 15 mm2 (no line-work exclusion)")
rows = []
for k in range(len(pal)):
    cc, n = ndi.label(lab == k)
    for j, sl in enumerate(ndi.find_objects(cc), 1):
        m = cc[sl] == j
        if m.sum() < 15 * P * P: continue
        t = top[sl]
        yy, xx = np.nonzero(m)
        rows.append((100 * (m & (t != k) & (t != -1)).sum() / m.sum(), nm(k), (xx.mean() + sl[1].start) / P - ox, (yy.mean() + sl[0].start) / P - oy, m.sum() / P ** 2))
rows.sort(reverse=True)
print("    regions %d (qa.py 47 after dropping line work), median lost %.1f %%, over 8 %%: %d" % (len(rows), np.median([r[0] for r in rows]), sum(r[0] > 8 for r in rows)))
for r in rows[:8]:
    print("      %-8s at (%5.1f,%5.1f) %7.1f mm2 lost %5.1f %%" % (r[1], r[2], r[3], r[4], r[0]))
qa_e = {(r["x_mm"], r["y_mm"]): r["lost_pct"] for r in qa["erosion"]["all"]}
mine = {(round(r[2], 1), round(r[3], 1)): round(r[0], 1) for r in rows}
common = [k for k in qa_e if k in mine]
print("    regions in both lists: %d of qa's %d; largest difference in lost %%: %.1f" % (len(common), len(qa_e), max(abs(qa_e[k] - mine[k]) for k in common)))
print("    regions I have that qa.py left out as line work: %s" % sorted((k, v) for k, v in mine.items() if k not in qa_e))
# picture of the enclosed regions qa.py found, for the eye
cols = np.array([(221, 221, 221)] + [tuple(c) for c in pal], np.uint8)
img = (0.5 * cols[lab + 1] + 0.5 * 255).astype(np.uint8)
for r in qa["enclosed"]["all"]:
    cv2.circle(img, (int((r["x_mm"] + ox) * P), int((r["y_mm"] + oy) * P)), 28, (255, 0, 255), 3)
    cv2.putText(img, "%.2f" % r["ratio"], (int((r["x_mm"] + ox) * P) + 30, int((r["y_mm"] + oy) * P)), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (160, 0, 160), 2)
Image.fromarray(img).save(ROOT / "diag/review-scorer/enclosed_saints.png")
