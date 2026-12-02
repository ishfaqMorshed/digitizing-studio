"""Sweep the palette merge rule over pristine and degraded inputs; report the colours that survive separate_colours."""
import sys, os; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from common import *
from skimage.color import rgb2lab, deltaE_ciede2000
dg = load()
V = ROOT/"diag/vector/variants"
inputs = [("saints", ROOT/"samples/saints_input.png", 7), ("saints_flat", V/"saints_flat.png", 8), ("saints_half", V/"saints_half.png", 7), ("saints_quarter", V/"saints_quarter.png", 7),
          ("saints_jpg95", V/"saints_jpg95.jpg", 8), ("saints_jpg85", V/"saints_jpg85.jpg", 8), ("saints_jpg75", V/"saints_jpg75.jpg", 8), ("saints_jpg50", V/"saints_jpg50.jpg", 8),
          ("saints_jpg30", V/"saints_jpg30.jpg", 8), ("saints_half_jpg75", V/"saints_half_jpg75.jpg", 8), ("saints_500_jpg80", V/"saints_500_jpg80.jpg", 8),
          ("bull", ROOT/"samples/bull_input.png", 3), ("frog", ROOT/"samples/frog_input.webp", 6), ("frog_ref", ROOT/"samples/frog_reference.png", None)]
lab_of = lambda c: rgb2lab(np.array(c, float).reshape(1, 1, 3)/255.0)[0, 0]
def make(metric, thr):
    def detect(rgb, flat, max_colors=12, merge_dist=30):
        px = rgb[flat].astype(np.int64)
        key = (px[:, 0] >> 4)*256 + (px[:, 1] >> 4)*16 + (px[:, 2] >> 4)
        uniq, inv, cnt = np.unique(key, return_inverse=True, return_counts=True)
        cents = np.stack([np.bincount(inv, weights=px[:, i]) for i in range(3)], axis=1)/cnt[:, None]
        min_count = max(40, int(1e-4*rgb.shape[0]*rgb.shape[1]))
        pal = []
        for i in np.argsort(-cnt):
            if cnt[i] < min_count: break
            c = cents[i]
            for p in pal:
                d = np.linalg.norm(p[0]-c) if metric == "rgb" else float(deltaE_ciede2000(lab_of(p[0]), lab_of(c)))
                if d < thr:
                    p[0] = (p[0]*p[1] + c*cnt[i])/(p[1]+cnt[i]); p[1] += cnt[i]; break
            else:
                pal.append([c, cnt[i]])
        pal.sort(key=lambda p: -p[1])
        return np.array([p[0] for p in pal[:max_colors]])
    return detect
cache = {n: dg.load_image(str(p)) for n, p, _ in inputs}
print("gold vs orange: RGB dist %.2f, dE2000 %.2f" % (np.linalg.norm(np.array([253,190,12.])-np.array([254,160,11.])), deltaE_ciede2000(lab_of((253,190,12)), lab_of((254,160,11)))))
for metric, thr in (("rgb", 30), ("rgb", 24), ("rgb", 20), ("rgb", 16), ("de2000", 8), ("de2000", 6), ("de2000", 4)):
    dg.detect_palette = make(metric, thr)
    row = []
    for n, p, want in inputs:
        rgb, alpha = cache[n]
        lab, pal = dg.separate_colours(rgb, alpha)
        used = [k for k in range(len(pal)) if (lab == k).sum() > 0.0005*(lab != -1).sum()]
        has_gold = any(np.linalg.norm(pal[k]-np.array([253,190,12.])) < 14 for k in used); has_or = any(np.linalg.norm(pal[k]-np.array([254,160,11.])) < 14 for k in used)
        row.append("%s=%d%s" % (n, len(used), "" if want is None or len(used) == want else "(want %d)" % want) + ("" if not n.startswith("saints") else (" G" if has_gold else " -") + ("O" if has_or else "-")))
    print("%-7s %4.0f : %s" % (metric, thr, " | ".join(row)))
