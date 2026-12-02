"""Reviewer's keyline check: the gold pass on the lettering panel of saints.
Per gold block: stitches, kind (satin = zigzag, run = line), width, length; gaps along the drawn keyline."""
import sys
from pathlib import Path
import numpy as np, cv2
from scipy import ndimage as ndi
from skimage.morphology import skeletonize
sys.path.insert(0, str(Path(__file__).parent))
import rv

def main(run, case="saints"):
    d = rv.load(run, case)
    lab, pal, seq, shift, ppm, top = d["lab"], d["pal"], d["seq"], d["shift"], d["ppm"], d["top"]
    gi = min(range(len(pal)), key=lambda i: sum((a - b) ** 2 for a, b in zip(pal[i], (253, 190, 12))))
    si = min(range(len(pal)), key=lambda i: sum((a - b) ** 2 for a, b in zip(pal[i], (206, 206, 206))))
    # drawn keyline: gold narrower than 1.6 mm within 1.2 mm of a silver letter
    gold = lab == gi
    dt = ndi.distance_transform_edt(gold) / ppm
    r = int(0.8 * ppm)
    wide = cv2.morphologyEx(gold.astype(np.uint8), cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1,) * 2)) > 0
    near = ndi.binary_dilation(lab == si, iterations=int(1.2 * ppm))
    key = gold & ~ndi.binary_dilation(wide, iterations=int(0.3 * ppm)) & near
    sk = skeletonize(key)
    length = sk.sum() / ppm
    print("== %s" % run)
    print("   drawn keyline: %.0f mm2, centre line %.0f mm, drawn width median %.2f mm (p10 %.2f, p90 %.2f)" % (
        key.sum() / ppm ** 2, length, *(2 * np.percentile(dt[sk], q) for q in (50, 10, 90))))
    on = top[sk] == gi
    # runs of the centre line with no gold on top
    miss = sk & (top != gi)
    ml, mn = ndi.label(ndi.binary_dilation(miss, iterations=2))
    gaps = np.array([ (ml[sk] == j).sum() / ppm for j in range(1, mn + 1)])
    print("   centre line with gold on top: %.1f %%; gaps (no gold) %d, of 1 mm or more %d, of 3 mm or more %d, longest %.1f mm, total %.0f mm" % (
        100 * on.mean(), len(gaps), (gaps >= 1).sum(), (gaps >= 3).sum(), gaps.max() if len(gaps) else 0, gaps.sum()))
    what = {("#%02x%02x%02x" % tuple(pal[i]) if i >= 0 else "bare"): round(float((top[miss] == i).sum() / ppm), 0) for i in np.unique(top[miss])}
    print("   on the gaps the top thread is (mm of centre line): %s" % what)
    # gold blocks near the keyline
    kd = ndi.binary_dilation(key, iterations=int(0.6 * ppm))
    sat = run_n = small = 0; sat_len = run_len = 0.0; widths = []; spac = []
    nblk = 0
    for c in seq:
        if tuple(c["rgb"]) != tuple(pal[gi]):
            continue
        for b in c["blocks"]:
            a = np.array(b) + shift
            iy = np.clip((a[:, 1] * ppm).astype(int), 0, lab.shape[0] - 1); ix = np.clip((a[:, 0] * ppm).astype(int), 0, lab.shape[1] - 1)
            if kd[iy, ix].mean() < 0.5:
                continue
            nblk += 1
            if len(a) <= 12: small += 1
            seg = np.diff(a, axis=0); L = np.hypot(seg[:, 0], seg[:, 1])
            if len(seg) < 3: continue
            u = seg / np.maximum(L[:, None], 1e-9)
            turn = (u[:-1] * u[1:]).sum(1)                     # -1 = reversal (zigzag), +1 = straight on
            zig = np.zeros(len(seg), bool)
            zig[:-1] |= turn < -0.5; zig[1:] |= turn < -0.5
            zl = L[zig]
            if zig.sum() >= 6:
                sat += 1
                # advance along the column per stitch = distance between every second needle point
                adv = np.hypot(*(a[2:] - a[:-2]).T)[zig[:-1][:len(a) - 2]] if len(a) > 3 else np.array([])
                widths.extend(zl.tolist()); spac.extend((adv / 2).tolist())
                sat_len += float(np.hypot(*(a[2:] - a[:-2]).T)[zig[:-1][:len(a) - 2]].sum() / 2) if len(a) > 3 else 0
            if (~zig).sum() >= 3:
                run_n += 1; run_len += float(L[~zig].sum())
    widths, spac = np.array(widths), np.array(spac)
    print("   gold blocks on the keyline: %d (12 points or fewer: %d); blocks with a satin stretch %d, with a run stretch %d" % (nblk, small, sat, run_n))
    if widths.size:
        print("   satin stretches: stitch length median %.2f mm (p10 %.2f, p90 %.2f), spacing per stitch median %.2f mm" % (
            np.median(widths), np.percentile(widths, 10), np.percentile(widths, 90), np.median(spac)))
    print("   thread laid as run/straight %.0f mm" % run_len)

if __name__ == "__main__":
    for r in sys.argv[1:]:
        main(r)
