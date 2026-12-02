"""Are the travel runs really hidden?  For every connecting run the engine laid between two shapes of one colour,
classify each 0.05 mm of it:
  later   - covered by a pass stitched afterwards
  own+    - covered by stitches of the same pass laid after the run
  on_own  - lies on top of stitches of the same pass laid earlier (same colour, on top)
  EXPOSED - nothing covers it: a visible connector on fabric or on another colour
Independent of the engine: works from <case>_segs.json (the stitch plan with the runs marked) only."""
import json, sys, math
import numpy as np, cv2
from pathlib import Path
P = 16
def analyse(d, case, verbose=False):
    segs = json.loads((Path(d) / (case + "_segs.json")).read_text())
    allp = np.vstack([np.array(pts) for ps in segs for blk in ps for _, pts in blk])
    W, H = int((allp[:, 0].max() + 3) * P), int((allp[:, 1].max() + 3) * P)
    px = lambda pts: np.round(np.array(pts) * P).astype(np.int32)
    r = int(0.2 * P)
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    layers = []
    for ps in segs:
        layer = np.zeros((H, W), np.uint8)
        for blk in ps:
            for k, pts in blk:
                if k == "s":
                    cv2.polylines(layer, [px(pts)], False, 1, thickness=2)
        layers.append(cv2.morphologyEx(layer, cv2.MORPH_CLOSE, ker) > 0)
    later = [np.zeros((H, W), bool) for _ in segs]
    acc = np.zeros((H, W), bool)
    for n in range(len(segs) - 1, -1, -1):
        later[n] = acc.copy()
        acc |= layers[n]
    tot = dict(later=0.0, own_after=0.0, on_own=0.0, exposed=0.0)
    nlinks, worst = 0, []
    for n, ps in enumerate(segs):
        flat = [(k, pts) for blk in ps for k, pts in blk]
        tlast = np.zeros((H, W), np.int32); tfirst = np.zeros((H, W), np.int32)
        th = int(round(0.35 * P))
        for t, (k, pts) in enumerate(flat, 1):
            if k == "s":
                cv2.polylines(tlast, [px(pts)], False, t, thickness=th)
        for t in range(len(flat), 0, -1):
            k, pts = flat[t - 1]
            if k == "s":
                cv2.polylines(tfirst, [px(pts)], False, t, thickness=th)
        for t, (k, pts) in enumerate(flat, 1):
            if k != "l":
                continue
            nlinks += 1
            a = np.array(pts, float)
            seg = np.hypot(*np.diff(a, axis=0).T)
            cum = np.concatenate([[0], np.cumsum(seg)])
            if cum[-1] < 1e-6:
                continue
            s = np.arange(0.025, cum[-1], 0.05)
            xs, ys = np.interp(s, cum, a[:, 0]), np.interp(s, cum, a[:, 1])
            ix, iy = np.clip(np.round(xs * P).astype(int), 0, W - 1), np.clip(np.round(ys * P).astype(int), 0, H - 1)
            lat = later[n][iy, ix]
            oa = ~lat & (tlast[iy, ix] > t)
            oo = ~lat & ~oa & (tfirst[iy, ix] > 0) & (tfirst[iy, ix] < t)
            ex = ~lat & ~oa & ~oo
            tot["later"] += 0.05 * lat.sum(); tot["own_after"] += 0.05 * oa.sum(); tot["on_own"] += 0.05 * oo.sum(); tot["exposed"] += 0.05 * ex.sum()
            if ex.sum() * 0.05 >= 0.5:
                worst.append((round(0.05 * float(ex.sum()), 2), n, round(float(cum[-1]), 1), [round(v, 1) for v in pts[0]], [round(v, 1) for v in pts[-1]]))
    return nlinks, tot, sorted(worst, reverse=True)

if __name__ == "__main__":
    d = sys.argv[1]
    cases = sys.argv[2].split(",") if len(sys.argv) > 2 else ["saints", "bull", "frog", "bull_cap"]
    for case in cases:
        n, tot, worst = analyse(d, case)
        L = sum(tot.values())
        print("%-9s links=%3d travel=%6.1f mm | under later pass %6.1f | under own later stitches %6.1f | on top of own %5.1f | EXPOSED %5.1f mm (%d runs with >=0.5 mm exposed)" % (
            case, n, L, tot["later"], tot["own_after"], tot["on_own"], tot["exposed"], len(worst)))
        if "-v" in sys.argv:
            for w in worst[:12]:
                print("      exposed %.2f mm of a %.1f mm run in pass %d from %s to %s" % (w[0], w[2], w[1], w[3], w[4]))
