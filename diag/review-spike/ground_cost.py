"""What lies on the ground, at which stitch angle, and how thick does it get?
Reads only <run>/saints_stitches.json + bench_ref (bench.py simulation and density grid)."""
import sys, math
from pathlib import Path
import numpy as np, cv2
sys.path.insert(0, str(Path(__file__).parent))
import rv, bench

def layer_mask(shape, blocks, shift, ppm):
    layer = np.zeros(shape, np.uint8)
    for b in blocks:
        pts = np.round((np.array(b) + shift) * ppm).astype(np.int32)
        cv2.polylines(layer, [pts], False, 1, thickness=2)
    r = int(0.2 * ppm)
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    return cv2.morphologyEx(layer, cv2.MORPH_CLOSE, ker) > 0

def main(run, case="saints", casedef=None):
    d = rv.load(run, case, casedef=casedef)
    lab, pal, seq, shift, ppm = d["lab"], d["pal"], d["seq"], d["shift"], d["ppm"]
    names = ["#%02x%02x%02x" % tuple(p) for p in pal]
    # the ground pass: the dark pass that is followed by a lighter pass and holds the biggest single block
    lum = lambda c: 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]
    gi = None
    for i, c in enumerate(seq[:-1]):
        if lum(c["rgb"]) < 40 and len(c["blocks"]) <= 3 and sum(len(b) for b in c["blocks"]) > 1500:
            gi = i; break
    print("== %s / %s: passes %s" % (run, case, " > ".join("%s:%d" % (c["name"], len(c["blocks"])) for c in seq)))
    if gi is None:
        print("   no ground pass found"); return
    G = layer_mask(lab.shape, seq[gi]["blocks"], shift, ppm)
    design = lab != -1
    print("   ground pass = #%d (%s), %d block(s), %d needle points, covers %.0f mm2 (%.1f %% of the design)" % (
        gi + 1, seq[gi]["name"], len(seq[gi]["blocks"]), sum(len(b) for b in seq[gi]["blocks"]), G.sum() / ppm ** 2, 100 * G.sum() / design.sum()))
    def angle_hist(blocks, mask):
        ang, w = [], []
        for b in blocks:
            a = np.array(b) + shift
            seg = np.diff(a, axis=0); L = np.hypot(seg[:, 0], seg[:, 1])
            mid = (a[:-1] + a[1:]) / 2
            iy = np.clip((mid[:, 1] * ppm).astype(int), 0, lab.shape[0] - 1); ix = np.clip((mid[:, 0] * ppm).astype(int), 0, lab.shape[1] - 1)
            ok = (L > 1.5) & mask[iy, ix]
            ang.extend((np.degrees(np.arctan2(seg[ok, 1], seg[ok, 0])) % 180).tolist()); w.extend(L[ok].tolist())
        if not w: return None, 0, 0
        h, _ = np.histogram(ang, bins=18, range=(0, 180), weights=w)
        m = int(np.argmax(h))
        near = h[m] + h[(m - 1) % 18] + h[(m + 1) % 18]
        return m * 10 + 5, near / h.sum(), sum(w)
    ga, gs, _ = angle_hist(seq[gi]["blocks"], G)
    print("   ground rows: main direction %d deg (share %.2f)" % (ga, gs))
    print("   what is stitched ON the ground afterwards (stitches over 1.5 mm, by length):")
    for i, c in enumerate(seq[gi + 1:], gi + 2):
        a, s, tot = angle_hist(c["blocks"], G)
        if a is None or tot < 50: continue
        diff = abs(a - ga); diff = min(diff, 180 - diff)
        print("     pass %d %-7s %6.0f mm of thread on the ground, main direction %3d deg (share %.2f) -> %2d deg from the ground rows%s" % (
            i, c["name"], tot, a, s, diff, "   <-- PARALLEL TO THE GROUND" if diff < 45 and s > 0.6 else ""))
    # thickness on the ground, by artwork colour (bench.density grid: 1 mm cells)
    hh, ww = int(math.ceil(lab.shape[0] / ppm)), int(math.ceil(lab.shape[1] / ppm))
    thread = np.zeros((hh, ww)); needle = np.zeros((hh, ww))
    for c in seq:
        for b in c["blocks"]:
            a = np.array(b) + shift
            np.add.at(needle, (np.clip(a[:, 1].astype(int), 0, hh - 1), np.clip(a[:, 0].astype(int), 0, ww - 1)), 1)
            seg = np.diff(a, axis=0); L = np.hypot(seg[:, 0], seg[:, 1])
            for j in np.nonzero(L > 0)[0]:
                n = max(1, int(L[j] / 0.25)); t = (np.arange(n) + 0.5) / n
                px = a[j, 0] + seg[j, 0] * t; py = a[j, 1] + seg[j, 1] * t
                np.add.at(thread, (np.clip(py.astype(int), 0, hh - 1), np.clip(px.astype(int), 0, ww - 1)), L[j] / n)
    cell = lambda m: cv2.resize(m.astype(np.float32), (ww, hh), interpolation=cv2.INTER_AREA) > 0.5
    print("   thread build-up in 1 mm cells (overbuilt = over 16 mm/mm2, hot = over 10 needle points/mm2):")
    rows = [("whole design", design), ("on the ground", design & G), ("off the ground", design & ~G)]
    for i, n in enumerate(names):
        m = (lab == i) & G
        if m.sum() / ppm ** 2 > 30:
            rows.append(("  artwork %s on the ground" % n, m))
    for label, m in rows:
        cm = cell(m)
        if cm.sum() == 0: continue
        t, nn = thread[cm], needle[cm]
        print("     %-34s %6.0f mm2  thread median %5.1f p95 %5.1f  overbuilt %5.1f %%  hot %5.1f %%" % (
            label, m.sum() / ppm ** 2, np.median(t), np.percentile(t, 95), 100 * (t > 16).mean(), 100 * (nn > 10).mean()))

if __name__ == "__main__":
    for r in sys.argv[1:]:
        main(r)
