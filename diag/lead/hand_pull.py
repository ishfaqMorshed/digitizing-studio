"""How much does a satin stitch overshoot the artwork edge at each end, as a function of the drawn
width? Measured on the hand-digitized bull and on engine outputs, same method for both."""
import sys, json
sys.path.insert(0, ".")
import numpy as np, pyembroidery as pe
import digitize as d, analyze_dst as A

P = d.PPM
def measure(path, label):
    b = pe.read(path).bounds()
    lab, pal, _ = d.read_svg("bench_ref/bull_vector.svg", 67.0, None, set())
    ys, xs = np.where(lab != d.BG)
    cx, cy = (xs.min() + xs.max()) / 2 / P, (ys.min() + ys.max()) / 2 / P
    p, blocks = A.load_blocks(path)
    bb = p.bounds(); ox, oy = cx - (bb[0] + bb[2]) / 20, cy - (bb[1] + bb[3]) / 20
    rows = []
    for bi, segs in enumerate(blocks):
        for sg in segs:
            kind, L, u = A.classify(sg)
            for i in np.nonzero(kind == "satin")[0]:
                a, c = sg[i] + [ox, oy], sg[i + 1] + [ox, oy]
                mid = (a + c) / 2
                px = np.round(mid * P).astype(int)
                if not (0 <= px[1] < lab.shape[0] and 0 <= px[0] < lab.shape[1]):
                    continue
                k = lab[px[1], px[0]]
                if k < 0:
                    continue
                # drawn extent of colour k along the stitch line through its midpoint
                ext = []
                for sgn in (1, -1):
                    t = np.arange(0, 6 * P) / P / 1.0 * 0.5 / 1 * 1  # 0.5 px steps? keep simple
                    t = np.arange(0, 8 * P * 2) * 0.5 / P
                    q = np.round((mid[None] + sgn * u[i][None] * t[:, None]) * P).astype(int)
                    ok = (q[:, 0] >= 0) & (q[:, 0] < lab.shape[1]) & (q[:, 1] >= 0) & (q[:, 1] < lab.shape[0])
                    inside = np.zeros(len(t), bool); inside[ok] = lab[q[ok, 1], q[ok, 0]] == k
                    j = np.argmax(~inside)
                    ext.append(t[j] if (~inside).any() else np.nan)
                if np.isnan(ext).any():
                    continue
                drawn = ext[0] + ext[1]
                rows.append((bi, drawn, L[i]))
    r = np.array(rows)
    print(label, "satin stitches measured:", len(r))
    bins = [(0.3, 0.7), (0.7, 1.0), (1.0, 1.2), (1.2, 1.5), (1.5, 2.0), (2.0, 3.0), (3.0, 4.5), (4.5, 7.0)]
    for lo, hi in bins:
        s = r[(r[:, 1] >= lo) & (r[:, 1] < hi)]
        if len(s) < 15:
            print("  drawn %.1f-%.1f mm: n=%d" % (lo, hi, len(s))); continue
        over = (s[:, 2] - s[:, 1]) / 2
        print("  drawn %.1f-%.1f mm: n=%5d  stitched median %.2f  overshoot per side p25/median/p75 = %+.2f / %+.2f / %+.2f"
              % (lo, hi, len(s), np.median(s[:, 2]), *np.percentile(over, [25, 50, 75])))
for path, label in ((  "samples/manual_bull/bull_manual.dst", "HAND FILE"),
                    ("out/bench/baseline/bull.dst", "BASELINE ENGINE (pique pull 0.25)"),
                    ("out/bench/x-lettering/split_ring_blob7_lapclean_pullramp/bull.dst", "LETTERING pullramp"),
                    ("out/bench/x-outlines-comp15/bull.dst", "OUTLINES ramp to 1.5"),
                    ("out/bench/x-practice/pull/bull.dst", "PRACTICE 15% pull")):
    try:
        measure(path, label)
    except Exception as e:
        print(label, "ERR", e)
