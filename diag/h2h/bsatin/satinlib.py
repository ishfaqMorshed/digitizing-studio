"""bsatin: one ruler for satin columns in any stitch plan (numpy only, runs on both Pythons).

A stitch plan is a list of blocks; a block is a list of (x, y) needle points in mm.

throws(block)      consecutive collinear stitches joined into one "throw" (a satin stitch that was split
                   keeps its two ends; the split points are counted as parts)
satin_runs(block)  maximal runs of throws that reverse direction every time, are short enough to be satin
                   and advance less than MAX_ADVANCE along the edge (that leaves out open zig-zag underlay)
run_stats(run)     lengths, spacing along each edge, edge jitter
"""
import math

import numpy as np

COLLINEAR_COS = 0.978     # 12 degrees: parts of one split stitch
REVERSAL_COS = -0.6       # consecutive throws of a zig-zag turn by more than ~127 degrees
MAX_ADVANCE = 1.3         # mm between needle points on the same edge; open zig-zag underlay is 2.4-3 mm
MIN_THROWS = 6
MAX_THROW = 13.0          # mm: longer than a machine stitch, cannot be one satin stitch
MIN_THROW = 0.35


def throws(block):
    """[(i0, i1, parts, length)] over the points of a block (zero-length stitches dropped first).
    Returns (points array, throws)."""
    p = np.asarray(block, float)
    if len(p) < 2:
        return p, []
    keep = np.concatenate([[True], np.hypot(*np.diff(p, axis=0).T) > 1e-6])
    p = p[keep]
    if len(p) < 2:
        return p, []
    v = np.diff(p, axis=0)
    L = np.hypot(v[:, 0], v[:, 1])
    out, i0 = [], 0
    for i in range(1, len(v) + 1):
        if i == len(v):
            out.append((i0, i, i - i0, float(L[i0:i].sum())))
            break
        c = float(v[i - 1] @ v[i]) / (L[i - 1] * L[i])
        if c < COLLINEAR_COS:
            out.append((i0, i, i - i0, float(L[i0:i].sum())))
            i0 = i
    return p, out


def satin_runs(block, max_parts=3, min_throws=MIN_THROWS):
    """Each run: dict(pts = needle points at the throw ends (alternating edges), parts = parts per throw,
    lengths = straight length of each throw)."""
    p, th = throws(block)
    if len(th) < min_throws:
        return []
    ends = [(p[a], p[b]) for a, b, _n, _l in th]
    d = [(e[1] - e[0]) for e in ends]
    ln = [float(np.hypot(*x)) for x in d]
    ok = [(MIN_THROW <= ln[k] <= MAX_THROW) and th[k][2] <= max_parts for k in range(len(th))]
    rev = []
    for k in range(len(th) - 1):
        c = float(d[k] @ d[k + 1]) / max(ln[k] * ln[k + 1], 1e-9)
        adv = True
        if k + 2 <= len(th) - 1:
            adv = float(np.hypot(*(ends[k + 2][0] - ends[k][0]))) <= MAX_ADVANCE
        rev.append(ok[k] and ok[k + 1] and c < REVERSAL_COS and adv)
    runs, k = [], 0
    while k < len(rev):
        if not rev[k]:
            k += 1
            continue
        j = k
        while j < len(rev) and rev[j]:
            j += 1
        # throws k..j form the run
        if j - k + 1 >= min_throws:
            pts = np.array([ends[k][0]] + [ends[q][1] for q in range(k, j + 1)])
            runs.append(dict(pts=pts, parts=[th[q][2] for q in range(k, j + 1)], lengths=[ln[q] for q in range(k, j + 1)],
                             first=th[k][0], last=th[j][1]))
        k = j + 1
    return runs


def run_stats(run):
    """Per-run arrays: throw lengths, same-edge gaps, outer and inner gap per step, edge jitter, inset points."""
    pts = run["pts"]
    L = np.asarray(run["lengths"])
    gaps = np.hypot(*(pts[2:] - pts[:-2]).T) if len(pts) > 2 else np.zeros(0)
    outer = np.maximum(gaps[:-1], gaps[1:]) if len(gaps) > 1 else np.zeros(0)
    inner = np.minimum(gaps[:-1], gaps[1:]) if len(gaps) > 1 else np.zeros(0)
    # edge jitter: how far each needle point lies from the straight line through its two neighbours on the
    # same edge (p[k-2], p[k+2]); signed, positive = towards the other edge (a shortened stitch)
    jit = np.zeros(0)
    if len(pts) > 4:
        a, b, q = pts[:-4], pts[4:], pts[2:-2]
        ab = b - a
        n = np.hypot(ab[:, 0], ab[:, 1])
        okn = n > 1e-6
        cross = (ab[:, 0] * (q - a)[:, 1] - ab[:, 1] * (q - a)[:, 0]) / np.where(okn, n, 1)
        # direction towards the other edge: the neighbour needle point (k+1) relative to the chord
        o = pts[3:-1]
        side = np.sign((ab[:, 0] * (o - a)[:, 1] - ab[:, 1] * (o - a)[:, 0]))
        jit = np.where(okn, cross * side, 0.0)
    return dict(L=L, gaps=gaps, outer=outer, inner=inner, jit=jit, parts=np.asarray(run["parts"]))


def pct(a, qs=(5, 25, 50, 75, 95, 99)):
    a = np.asarray(a, float)
    if a.size == 0:
        return [float("nan")] * len(qs)
    return [round(float(np.percentile(a, q)), 3) for q in qs]


def summarise(runs, nominal=None):
    """Pool the runs of one source. nominal: expected tip-to-tip gap (same edge) if known."""
    if not runs:
        return dict(runs=0, stitches=0)
    st = [run_stats(r) for r in runs]
    L = np.concatenate([s["L"] for s in st])
    gaps = np.concatenate([s["gaps"] for s in st])
    outer = np.concatenate([s["outer"] for s in st])
    inner = np.concatenate([s["inner"] for s in st])
    jit = np.concatenate([s["jit"] for s in st])
    parts = np.concatenate([s["parts"] for s in st])
    ratio = inner / np.maximum(outer, 1e-9)
    out = dict(runs=len(runs), stitches=int(len(L)), needle_points=int(parts.sum()),
               len_p5_25_50_75_95_99=pct(L), len_max=round(float(L.max()), 2),
               len_lt1=round(100 * float((L < 1.0).mean()), 1), len_lt15=round(100 * float((L < 1.5).mean()), 1),
               len_gt7=round(100 * float((L > 7.0).mean()), 2), n_gt7=int((L > 7.0).sum()), n_gt9=int((L > 9.0).sum()),
               split_pct=round(100 * float((parts >= 2).mean()), 2), n_split=int((parts >= 2).sum()),
               gap_p5_25_50_75_95_99=pct(gaps), outer_p5_50_95_99=pct(outer, (5, 50, 95, 99)), inner_p5_50_95=pct(inner, (5, 50, 95)),
               outer_cv=round(float(outer.std() / max(outer.mean(), 1e-9)), 3) if outer.size else None,
               jit_abs_p50_90_99=pct(np.abs(jit), (50, 90, 99)),
               inset_gt03=round(100 * float((jit > 0.3).mean()), 2) if jit.size else None,
               outset_gt015=round(100 * float((jit < -0.15).mean()), 2) if jit.size else None)
    # density through curves: outer-edge gap by how much the two edges differ at that step
    for name, lo, hi in (("straight", 0.8, 1.01), ("curve", 0.4, 0.8), ("tight", 0.0, 0.4)):
        m = (ratio >= lo) & (ratio < hi)
        out["outer_" + name] = dict(share=round(100 * float(m.mean()), 1) if ratio.size else 0.0,
                                    p50=pct(outer[m], (50,))[0], p95=pct(outer[m], (95,))[0],
                                    inner_p50=pct(inner[m], (50,))[0])
    if nominal:
        out["outer_over_1p5x"] = round(100 * float((outer > 1.5 * nominal).mean()), 2)
        out["outer_under_0p5x"] = round(100 * float((outer < 0.5 * nominal).mean()), 2)
    return out


def load_plan(path):
    import json
    d = json.loads(open(path).read())
    return [(tuple(c["rgb"]), c.get("name", ""), [b for b in c["blocks"] if len(b) > 1]) for c in d["colours"]]


# ---------------------------------------------------------------- edges of a column, short stitches taken out

INSET = 0.25   # mm: a needle point this far inside the line of its neighbours on the same edge is a shortened stitch


def edges_of(run):
    """The two edges of a zig-zag run as kept needle points. Returns dict with for each edge (0, 1):
    idx (index into run pts), xy, and inset flags for all points of the run."""
    pts = run["pts"]
    n = len(pts)
    inset = np.zeros(n, bool)
    for side in (0, 1):
        ids = np.arange(side, n, 2)
        other = pts[1 - side::2]
        if len(ids) < 3:
            continue
        keep = np.ones(len(ids), bool)
        for _ in range(2):
            kid = ids[keep]
            if len(kid) < 3:
                break
            changed = False
            for j in range(1, len(kid) - 1):
                a, b, q = pts[kid[j - 1]], pts[kid[j + 1]], pts[kid[j]]
                ab = b - a
                nn = float(np.hypot(*ab))
                if nn < 1e-6:
                    continue
                d = float(ab[0] * (q - a)[1] - ab[1] * (q - a)[0]) / nn
                # which way is the other edge? use the needle point just after q in the run (or before)
                o = pts[kid[j] + 1] if kid[j] + 1 < n else pts[kid[j] - 1]
                so = float(ab[0] * (o - a)[1] - ab[1] * (o - a)[0])
                if d * (1 if so >= 0 else -1) > INSET:
                    inset[kid[j]] = True
                    changed = True
            keep = ~inset[ids]
            if not changed:
                break
    out = {}
    for side in (0, 1):
        ids = np.arange(side, n, 2)
        ids = ids[~inset[ids]]
        out[side] = dict(idx=ids, xy=pts[ids])
    out["inset"] = inset
    return out


def edge_stats(run, window=10):
    """gaps along each edge between kept points (per needle step), edge jitter of kept points,
    and effective tip-to-tip spacing at the outer / inner edge in sliding windows of `window` throws."""
    E = edges_of(run)
    pts = run["pts"]
    n = len(pts)
    gaps, jit, arcs = [], [], []
    for side in (0, 1):
        idx, xy = E[side]["idx"], E[side]["xy"]
        if len(idx) < 2:
            arcs.append(None)
            continue
        seg = np.hypot(*np.diff(xy, axis=0).T)
        steps = np.diff(idx) / 2.0                     # how many needle places of this edge each gap spans
        gaps.append(seg / steps)                       # gap per needle place
        arc = np.concatenate([[0], np.cumsum(seg)])
        arcs.append(np.interp(np.arange(n), idx, arc))  # arclength of this edge at every throw end
        if len(idx) >= 3:
            a, b, q = xy[:-2], xy[2:], xy[1:-1]
            ab = b - a
            nn = np.hypot(ab[:, 0], ab[:, 1])
            ok = nn > 1e-6
            d = np.abs(ab[:, 0] * (q - a)[:, 1] - ab[:, 1] * (q - a)[:, 0]) / np.where(ok, nn, 1)
            jit.append(d[ok])
    win = []
    if arcs[0] is not None and arcs[1] is not None and n > window:
        for k in range(0, n - window, max(1, window // 2)):
            la, lb = arcs[0][k + window] - arcs[0][k], arcs[1][k + window] - arcs[1][k]
            win.append((2 * max(la, lb) / window, 2 * min(la, lb) / window))
    return dict(gaps=np.concatenate(gaps) if gaps else np.zeros(0), jit=np.concatenate(jit) if jit else np.zeros(0),
                win=np.array(win) if win else np.zeros((0, 2)), inset=E["inset"])


def summarise2(runs):
    """Pooled numbers for a set of runs; see the keys."""
    if not runs:
        return dict(runs=0, stitches=0)
    L = np.concatenate([np.asarray(r["lengths"]) for r in runs])
    parts = np.concatenate([np.asarray(r["parts"]) for r in runs])
    es = [edge_stats(r) for r in runs]
    gaps = np.concatenate([e["gaps"] for e in es])
    jit = np.concatenate([e["jit"] for e in es])
    win = np.concatenate([e["win"] for e in es]) if any(len(e["win"]) for e in es) else np.zeros((0, 2))
    inset = np.concatenate([e["inset"] for e in es])
    out = dict(runs=len(runs), stitches=int(len(L)),
               len_p5_25_50_75_95_99=pct(L), len_max=round(float(L.max()), 2),
               len_lt05=round(100 * float((L < 0.5).mean()), 2), len_lt1=round(100 * float((L < 1.0).mean()), 2),
               n_gt7=int((L > 7.0).sum()), len_gt7=round(100 * float((L > 7.0).mean()), 2),
               n_split=int((parts >= 2).sum()), split_pct=round(100 * float((parts >= 2).mean()), 2),
               short_stitch_pct=round(100 * float(inset.mean()), 2),
               edge_gap_p5_25_50_75_95_99=pct(gaps),
               edge_gap_cv=round(float(gaps.std() / max(gaps.mean(), 1e-9)), 3) if gaps.size else None,
               edge_jitter_p50_90_99=pct(jit, (50, 90, 99)))
    if len(win):
        outer, inner = win[:, 0], win[:, 1]
        ratio = inner / np.maximum(outer, 1e-9)
        med = float(np.median(outer))
        out.update(tip_outer_p5_50_95_99=pct(outer, (5, 50, 95, 99)), tip_outer_cv=round(float(outer.std() / max(outer.mean(), 1e-9)), 3),
                   windows=int(len(win)), open_windows_pct=round(100 * float((outer > 1.3 * med).mean()), 2),
                   dense_windows_pct=round(100 * float((outer < 0.7 * med).mean()), 2))
        for name, lo, hi in (("straight", 0.8, 1.01), ("curve", 0.5, 0.8), ("tight", 0.0, 0.5)):
            m = (ratio >= lo) & (ratio < hi)
            out["tip_" + name] = dict(share=round(100 * float(m.mean()), 1), outer_p50=pct(outer[m], (50,))[0],
                                      outer_p95=pct(outer[m], (95,))[0], inner_p50=pct(inner[m], (50,))[0])
    return out


def show(name, s):
    if not s.get("stitches"):
        print("%-22s no satin found" % name)
        return
    print("%-22s runs %4d stitches %6d | length p5/25/50/75/95/99 %s max %.2f | <0.5 %.2f%% <1 %.1f%% | >7mm %d (%.2f%%) | split %d (%.2f%%) | shortened %.2f%%" % (
        name, s["runs"], s["stitches"], s["len_p5_25_50_75_95_99"], s["len_max"], s["len_lt05"], s["len_lt1"], s["n_gt7"], s["len_gt7"],
        s["n_split"], s["split_pct"], s["short_stitch_pct"]))
    print("%-22s edge gap p5/25/50/75/95/99 %s cv %s | edge jitter p50/90/99 %s" % ("", s["edge_gap_p5_25_50_75_95_99"], s["edge_gap_cv"], s["edge_jitter_p50_90_99"]))
    if "tip_outer_p5_50_95_99" in s:
        print("%-22s outer tip-to-tip (10-stitch windows) p5/50/95/99 %s cv %s | open(>1.3x med) %.2f%% dense(<0.7x) %.2f%% of %d windows" % (
            "", s["tip_outer_p5_50_95_99"], s["tip_outer_cv"], s["open_windows_pct"], s["dense_windows_pct"], s["windows"]))
        print("%-22s straight %s | curve %s | tight %s" % ("", s["tip_straight"], s["tip_curve"], s["tip_tight"]))


def read_dst(path):
    """Blocks (continuous runs between trims / jumps / colour changes) of a machine file, mm, y down.
    Returns [(colour index, [blocks])]."""
    import pyembroidery as pe
    p = pe.read(str(path))
    cols, cur, blocks = [], [], []
    for x, y, c in p.stitches:
        c &= pe.COMMAND_MASK
        if c == pe.STITCH:
            cur.append((x / 10.0, y / 10.0))
        else:
            if len(cur) > 1:
                blocks.append(cur)
            cur = []
            if c == pe.COLOR_CHANGE or c == pe.END:
                if blocks:
                    cols.append(blocks)
                blocks = []
    if len(cur) > 1:
        blocks.append(cur)
    if blocks:
        cols.append(blocks)
    return cols
