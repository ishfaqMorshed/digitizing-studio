"""What does each width bin of diag/lead/hand_pull.py actually measure on an engine file?

    python diag/p1/pull_sources.py engines/p1-foundation [engines/baseline ...]

hand_pull.py takes every stitch that analyze_dst.classify() calls 'satin' (a zigzag: the thread
reverses at both ends). On an engine file that also catches short tatami rows, tatami underlay rows
and the zigzag underlay of blob satin, none of which carry pull compensation. This script runs the
engine on the bull IN PROCESS with its stitch generators wrapped (the engine file is not changed),
tags every needle point with the generator that made it, repeats hand_pull's measurement on the
resulting DST and splits every bin by source. It then prints the like-for-like table: top satin
stitches only (line satin + blob satin), against the hand file."""
import importlib.util, sys, tempfile
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pyembroidery as pe
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import analyze_dst as A
import digitize as ref                        # frozen root engine: reference reader only

P = ref.PPM
BINS = [(0.3, 0.7), (0.7, 1.0), (1.0, 1.2), (1.2, 1.5), (1.5, 2.0), (2.0, 3.0), (3.0, 4.5), (4.5, 7.0)]


def load(folder):
    spec = importlib.util.spec_from_file_location("eng_" + Path(folder).name.replace("-", "_"), Path(folder) / "digitize.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run_tagged(folder, out):
    """digitize the bull; return {label: [points]} with every generated needle point."""
    eng = load(folder)
    tags = defaultdict(list)
    o_sa, o_bs, o_fp, o_rp = eng.satin_along, eng.blob_satin, eng.fill_points, eng.run_points

    def satin_along(a, spacing, pull, *args, **kw):
        pts = o_sa(a, spacing, pull, *args, **kw)
        masked = kw.get("mask") is not None or (len(args) > 2 and args[2] is not None)
        tags["line satin (top)" if masked else "line zigzag underlay"] += list(pts)
        return pts

    def blob_satin(poly, fab, *args, **kw):
        res = o_bs(poly, fab, *args, **kw)
        if res:
            pts = res[0]
            step = max(1, int(round(1.6 / (fab["spacing"] / 2))))
            rows = next(n for n in range(1, len(pts) + 1) if n + len(range(0, n, step)) == len(pts))
            tags["blob underlay"] += pts[:len(pts) - rows]
            tags["blob satin (top)"] += pts[len(pts) - rows:]
        return res

    def fill_points(poly, angle, spacing, L, start, router, mark=False):
        blocks = o_fp(poly, angle, spacing, L, start, router, mark)
        for b in blocks:
            tags["tatami top" if mark else "tatami underlay"] += list(b)
        return blocks

    def run_points(pts, step=eng.RUN_STITCH):
        res = o_rp(pts, step)
        tags["run / travel"] += list(res)
        return res

    eng.satin_along, eng.blob_satin, eng.fill_points, eng.run_points = satin_along, blob_satin, fill_points, run_points
    eng.digitize(str(ROOT / "samples/bull_input.png"), str(out), width_mm=67, machine="Tajima", placement="left-chest")
    return tags


def measure(path, tags=None):
    """hand_pull.measure, same geometry, returning rows (drawn, stitched, source label)."""
    lab, pal, _ = ref.read_svg(str(ROOT / "bench_ref/bull_vector.svg"), 67.0, None, set())
    ys, xs = np.where(lab != ref.BG)
    cx, cy = (xs.min() + xs.max()) / 2 / P, (ys.min() + ys.max()) / 2 / P
    p, blocks = A.load_blocks(str(path))
    bb = p.bounds(); ox, oy = cx - (bb[0] + bb[2]) / 20, cy - (bb[1] + bb[3]) / 20
    tree = names = None
    if tags:
        import json
        centre = json.loads(Path(str(path)[:-4] + "_stitches.json").read_text())["centre"]
        names = list(tags)
        pts = np.vstack([np.array(tags[k], float).reshape(-1, 2) for k in names])
        lbl = np.concatenate([np.full(len(tags[k]), i) for i, k in enumerate(names)])
        tree = cKDTree(pts - centre)             # generator points are in canvas mm; the DST is centred on `centre`
    rows = []
    t = np.arange(0, 8 * P * 2) * 0.5 / P
    for segs in blocks:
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
                    q = np.round((mid[None] + sgn * u[i][None] * t[:, None]) * P).astype(int)
                    ok = (q[:, 0] >= 0) & (q[:, 0] < lab.shape[1]) & (q[:, 1] >= 0) & (q[:, 1] < lab.shape[0])
                    inside = np.zeros(len(t), bool); inside[ok] = lab[q[ok, 1], q[ok, 0]] == k
                    ext.append(t[np.argmax(~inside)] if (~inside).any() else np.nan)
                if np.isnan(ext).any():
                    continue
                src = "?"
                if tree is not None:
                    (d0, i0), (d1, i1) = tree.query(sg[i]), tree.query(sg[i + 1])
                    s0, s1 = names[lbl[i0]] if d0 < 0.12 else "tie / link", names[lbl[i1]] if d1 < 0.12 else "tie / link"
                    src = s0 if s0 == s1 else "mixed"
                rows.append((ext[0] + ext[1], L[i], src))
    return rows


def table(rows, keep=None):
    out = {}
    for lo, hi in BINS:
        s = [(d, l) for d, l, src in rows if lo <= d < hi and (keep is None or src in keep)]
        out[(lo, hi)] = (len(s), float(np.median([(l - d) / 2 for d, l in s])) if len(s) >= 15 else None)
    return out


if __name__ == "__main__":
    hand = table(measure(ROOT / "samples/manual_bull/bull_manual.dst"))
    TOP = {"line satin (top)", "blob satin (top)"}
    for folder in sys.argv[1:] or ["engines/p1-foundation"]:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "bull"
            tags = run_tagged(ROOT / folder, out)
            rows = measure(str(out) + ".dst", tags)
        print("\n%s  (bull, %d stitches classified 'satin' by analyze_dst)" % (folder, len(rows)))
        print("  A. every bin split by the generator that made the stitch (n, median overshoot per side)")
        for lo, hi in BINS:
            s = [(d, l, src) for d, l, src in rows if lo <= d < hi]
            cnt = Counter(src for _, _, src in s)
            parts = []
            for src, n in cnt.most_common():
                o = np.median([(l - d) / 2 for d, l, q in s if q == src])
                parts.append("%s %d (%+.2f)" % (src, n, o))
            print("    drawn %.1f-%.1f  n=%4d : %s" % (lo, hi, len(s), "; ".join(parts)))
        allr, top = table(rows), table(rows, TOP)
        print("  B. median overshoot per side: hand file | engine, all 'satin' (what hand_pull.py prints) | engine, top satin only")
        for b in BINS:
            f = lambda v: "  -  " if v is None else "%+.2f" % v
            d = None if (top[b][1] is None or hand[b][1] is None) else top[b][1] - hand[b][1]
            print("    drawn %.1f-%.1f   hand %s (n=%3d) | all %s (n=%4d) | top satin %s (n=%4d)  diff to hand %s%s"
                  % (b[0], b[1], f(hand[b][1]), hand[b][0], f(allr[b][1]), allr[b][0], f(top[b][1]), top[b][0], f(d),
                     "" if d is None or not (0.7 <= b[0] < 4.5) else ("  PASS" if abs(d) <= 0.06 else "  FAIL")))
