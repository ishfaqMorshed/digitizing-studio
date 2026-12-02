"""Reviewer's pull check. Run from the workspace root:
    .venv/bin/python diag/review-foundation/pull_review.py <engine bull.dst> [more.dst]

Part 1: the UNCHANGED measure() of diag/lead/hand_pull.py (its source executed up to the hard-coded
        file list), raw printed output, for the hand file and each given file.
Part 2: my own re-implementation that returns the rows, so the 3.0-4.5 mm bin can be opened up:
        ratio stitched/drawn per stitch, colour under the stitch, and the same split applied to the
        hand file. No engine instrumentation: DST + reference vector only."""
import sys
from pathlib import Path
import numpy as np
import pyembroidery as pe

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import digitize as d            # root digitize.py == baseline (sha checked by the reviewer)
import analyze_dst as A

SRC = (ROOT / "diag/lead/hand_pull.py").read_text()
SRC = SRC[:SRC.index("for path, label in")]
NS = {}
exec(compile(SRC, "hand_pull.py", "exec"), NS)

P = d.PPM
BINS = [(0.3, 0.7), (0.7, 1.0), (1.0, 1.2), (1.2, 1.5), (1.5, 2.0), (2.0, 3.0), (3.0, 4.5), (4.5, 7.0)]
CHECK = BINS[1:7]
LAB, PAL, _ = d.read_svg(str(ROOT / "bench_ref/bull_vector.svg"), 67.0, None, set())


def rows_of(path):
    """Same geometry as hand_pull.measure; returns (colour index, drawn, stitched, block, mid x, mid y)."""
    lab = LAB
    ys, xs = np.where(lab != d.BG)
    cx, cy = (xs.min() + xs.max()) / 2 / P, (ys.min() + ys.max()) / 2 / P
    p, blocks = A.load_blocks(str(path))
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
                ext = []
                for sgn in (1, -1):
                    t = np.arange(0, 8 * P * 2) * 0.5 / P
                    q = np.round((mid[None] + sgn * u[i][None] * t[:, None]) * P).astype(int)
                    ok = (q[:, 0] >= 0) & (q[:, 0] < lab.shape[1]) & (q[:, 1] >= 0) & (q[:, 1] < lab.shape[0])
                    inside = np.zeros(len(t), bool); inside[ok] = lab[q[ok, 1], q[ok, 0]] == k
                    j = np.argmax(~inside)
                    ext.append(t[j] if (~inside).any() else np.nan)
                if np.isnan(ext).any():
                    continue
                rows.append((k, ext[0] + ext[1], L[i], bi, mid[0], mid[1]))
    return np.array(rows)


def table(r):
    out = {}
    for lo, hi in BINS:
        s = r[(r[:, 1] >= lo) & (r[:, 1] < hi)]
        out[(lo, hi)] = (len(s), float(np.median((s[:, 2] - s[:, 1]) / 2)) if len(s) >= 15 else None)
    return out


if __name__ == "__main__":
    hand_path = ROOT / "samples/manual_bull/bull_manual.dst"
    print("=== PART 1: hand_pull.measure() unchanged ===")
    NS["measure"](str(hand_path), "HAND FILE")
    for f in sys.argv[1:]:
        NS["measure"](f, f)
    print("\n=== PART 2: reviewer re-implementation (unrounded medians) ===")
    hand = rows_of(hand_path)
    th = table(hand)
    for f in sys.argv[1:]:
        r = rows_of(f)
        te = table(r)
        print("\n%s" % f)
        print("  bin        hand n  hand med | eng n  eng med |  diff    verdict(|diff|<=0.06)")
        for b in BINS:
            hn, hm = th[b]; en, em = te[b]
            if hm is None or em is None:
                print("  %.1f-%.1f   %5d  %s | %5d  %s" % (b[0], b[1], hn, hm, en, em)); continue
            v = ("PASS" if abs(em - hm) <= 0.06 else "FAIL") if b in CHECK else "(not checked)"
            print("  %.1f-%.1f   %5d  %+.3f  | %5d  %+.3f  | %+.3f   %s" % (b[0], b[1], hn, hm, en, em, em - hm, v))
        # open up every checked bin: ratio stitched/drawn
        print("  ratio stitched/drawn per bin: share of stitches with ratio < 0.8 (hand | engine), and medians of the rest")
        for b in CHECK:
            hs = hand[(hand[:, 1] >= b[0]) & (hand[:, 1] < b[1])]
            es = r[(r[:, 1] >= b[0]) & (r[:, 1] < b[1])]
            hr, er = hs[:, 2] / hs[:, 1], es[:, 2] / es[:, 1]
            f2 = lambda s, q: float(np.median((s[q][:, 2] - s[q][:, 1]) / 2)) if q.sum() >= 15 else float("nan")
            print("  %.1f-%.1f  short share hand %4.1f%% (n=%d)  engine %4.1f%% (n=%d) | spanning>=0.8: hand %+.3f (n=%d)  engine %+.3f (n=%d)  diff %+.3f"
                  % (b[0], b[1], 100 * (hr < 0.8).mean(), len(hs), 100 * (er < 0.8).mean(), len(es),
                     f2(hs, hr >= 0.8), (hr >= 0.8).sum(), f2(es, er >= 0.8), (er >= 0.8).sum(), f2(es, er >= 0.8) - f2(hs, hr >= 0.8)))
        # sensitivity of the supplementary filter to its threshold
        print("  sensitivity of the 'spanning' filter threshold (3.0-4.5 bin): thr  hand med (n) | engine med (n) | diff")
        b = (3.0, 4.5)
        hs = hand[(hand[:, 1] >= b[0]) & (hand[:, 1] < b[1])]; es = r[(r[:, 1] >= b[0]) & (r[:, 1] < b[1])]
        for thr in (0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 1.0):
            hq, eq = hs[:, 2] >= thr * hs[:, 1], es[:, 2] >= thr * es[:, 1]
            hm = np.median((hs[hq][:, 2] - hs[hq][:, 1]) / 2); em = np.median((es[eq][:, 2] - es[eq][:, 1]) / 2)
            print("     %.2f   %+.3f (%d) | %+.3f (%d) | %+.3f" % (thr, hm, hq.sum(), em, eq.sum(), em - hm))
        # colour under the stitches of the last bin
        for nm, s in (("hand", hs), ("engine", es)):
            ks, cnt = np.unique(s[:, 0].astype(int), return_counts=True)
            print("  3.0-4.5 %s by colour under the stitch: %s" % (nm, ", ".join("%s n=%d med %+.2f" % (tuple(PAL[k]), c, np.median((s[s[:, 0] == k][:, 2] - s[s[:, 0] == k][:, 1]) / 2)) for k, c in zip(ks, cnt))))
        np.save(str(Path(__file__).parent / ("rows_" + Path(f).parent.name + ".npy")), r)
    np.save(str(Path(__file__).parent / "rows_hand.npy"), hand)
