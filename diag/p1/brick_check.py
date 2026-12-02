"""Numeric brick check for split stitches.

    python diag/p1/brick_check.py out/bench/p1-foundation [more bench folders ...] [--exact engines/p1-foundation]

Part A, from <case>_stitches.json only (no engine code). A needle point that lies on the straight
line between its two neighbours (the thread does not turn there) is an in-line point; the chord it
sits on is one stitch of the plan before splitting. Taken: every chord longer than CHORD_MIN that
reverses into a neighbour of about the same length and is not an ordinary tatami row (ordinary =
two or more grid points and no part over TATAMI_PART). That is a SUPERSET of the split satin
stitches: a tatami row 6.5-9.6 mm long with ONE grid point has exactly the geometry of a satin
stitch split in two and cannot be told apart from the plan alone, so those rows are checked too.
For every pair of NEIGHBOURING such stitches (same block, at most MAX_GAP other stitches between
them, centres within NEAR mm) the in-line points are compared along the stitch direction. They
"line up" when they are closer than LIMIT (6 %) of the column width (the shorter chord).
Acceptance: no pair lines up, and no stitch in the plan is longer than 7.0 mm.

Part B, --exact <engine folder>: the engine is run twice in process, once as it is and once with
splitting switched off (module constant SPLIT_LEN patched in memory, the file is not touched). The
points present only in the first plan are exactly the points split_long inserted. The same
neighbour test is run on those alone, and their position is reported from a fixed side of the column."""
import json, sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
CHORD_MIN = 6.5      # mm; the engine splits above 6.8
TATAMI_PART = 4.85   # mm; a tatami row is pierced every 4.0 mm and its end parts are at most 4.8
LIMIT = 0.06         # share of the column width, from the track brief
MAX_GAP, NEAR = 2, 1.5


def logical(block):
    """-> (points, [(i0, i1)]): the plan's stitches after merging in-line points."""
    a = np.asarray(block, float)
    n = len(a)
    inline = np.zeros(n, bool)
    for i in range(1, n - 1):
        u, v = a[i] - a[i - 1], a[i + 1] - a[i]
        lu, lv = np.hypot(*u), np.hypot(*v)
        if lu < 1e-6 or lv < 1e-6:
            continue
        cross = abs(u[0] * v[1] - u[1] * v[0]) / max(lu + lv, 1e-9)       # about the distance of a[i] from the chord
        inline[i] = (u @ v) / (lu * lv) > 0.995 and cross < 0.03
    out, i = [], 0
    while i < n - 1:
        j = i + 1
        while j < n - 1 and inline[j]:
            j += 1
        out.append((i, j))
        i = j
    return a, out


def long_stitches(plan):
    """Part A: every long reversing chord with in-line points."""
    found = []
    for ci, c in enumerate(plan["colours"]):
        for bi, b in enumerate(c["blocks"]):
            if len(b) < 3:
                continue
            a, st = logical(b)
            ch = np.array([np.hypot(*(a[j] - a[i])) for i, j in st])
            dirs = np.array([(a[j] - a[i]) / max(np.hypot(*(a[j] - a[i])), 1e-9) for i, j in st])
            for k, (i, j) in enumerate(st):
                if j - i < 2 or ch[k] <= CHORD_MIN:
                    continue
                parts = np.hypot(*np.diff(a[i:j + 1], axis=0).T)
                if len(parts) > 2 and parts.max() <= TATAMI_PART:
                    continue                                          # an ordinary tatami row
                if any((dirs[k] @ dirs[m]) < -0.75 and abs(ch[m] - ch[k]) < 0.35 * ch[k] for m in (k - 1, k + 1) if 0 <= m < len(st)):
                    found.append(dict(c=ci, b=bi, k=k, A=a[i], B=a[j], pts=a[i + 1:j], chord=ch[k], name=c["name"]))
    return found


def inserted(split, plain):
    """Part B: the stitches of `plain` that carry extra points in `split` (same blocks, same order)."""
    found = []
    for ci, (c1, c0) in enumerate(zip(split["colours"], plain["colours"])):
        assert len(c1["blocks"]) == len(c0["blocks"])
        for bi, (b1, b0) in enumerate(zip(c1["blocks"], c0["blocks"])):
            a1, a0 = np.array(b1), np.array(b0)
            i = 0
            for k in range(len(a0) - 1):
                assert np.allclose(a1[i], a0[k], atol=0.011), "plans differ in more than inserted points"
                j = i + 1
                while not np.allclose(a1[j], a0[k + 1], atol=0.011):
                    j += 1
                if j > i + 1:
                    found.append(dict(c=ci, b=bi, k=k, A=a0[k], B=a0[k + 1], pts=a1[i + 1:j], chord=float(np.hypot(*(a0[k + 1] - a0[k]))), name=c1["name"]))
                i = j
    return found


def check(found):
    """-> (pairs, lined-up pairs, smallest offset as a share of width, positions from a fixed side)"""
    pairs = bad = 0
    smallest, fr, ref, last = 9.0, [], None, None
    for s in found:
        u = (s["B"] - s["A"]) / s["chord"]
        if last is None or (s["c"], s["b"]) != (last["c"], last["b"]) or abs(u @ ref) < 0.5:
            ref = u
        back = (u @ ref) < 0
        ref = -u if back else u
        t = np.sort((s["pts"] - s["A"]) @ u / s["chord"])
        fr += [1 - x for x in t] if back else list(t)
        if last is not None and (s["c"], s["b"]) == (last["c"], last["b"]) and s["k"] - last["k"] <= MAX_GAP + 1 \
                and np.hypot(*((s["A"] + s["B"]) / 2 - (last["A"] + last["B"]) / 2)) < NEAR:
            d = min(abs((p - q) @ ref) for p in s["pts"] for q in last["pts"])
            w = min(s["chord"], last["chord"])
            pairs += 1
            smallest = min(smallest, d / w)
            bad += d / w < LIMIT
        last = s
    return pairs, bad, smallest, np.array(fr)


def lengths(plan):
    L = np.concatenate([np.hypot(*np.diff(np.array(b), axis=0).T) for c in plan["colours"] for b in c["blocks"] if len(b) > 1])
    return float(L.max()), int((L > 7.0).sum())


def line(case, found, plan, what):
    longest, over = lengths(plan)
    if not found:
        print("   %-8s no %s; longest stitch in the plan %.2f mm, over 7.0 mm: %d" % (case, what, longest, over))
        return over == 0
    pairs, bad, smallest, fr = check(found)
    hist = {t: int((abs(fr - t) < 0.03).sum()) for t in (0.38, 0.50, 0.62)}
    by = {}
    for s in found:
        by[s["name"]] = by.get(s["name"], 0) + 1
    parts = max(float(np.hypot(*np.diff(np.vstack([s["A"], s["pts"], s["B"]]), axis=0).T).max()) for s in found)
    print("   %-8s %s: %d %s, longest part %.2f mm | neighbouring pairs %d, LINED UP (< %.0f%% of width): %d, smallest offset %s of width"
          " | position from the fixed side 38/50/62%%: %d/%d/%d, elsewhere %d | longest stitch in the plan %.2f mm, over 7.0 mm: %d"
          % (case, what, len(found), by, parts, pairs, 100 * LIMIT, bad, "%.1f%%" % (100 * smallest) if pairs else "-",
             hist[0.38], hist[0.50], hist[0.62], len(fr) - sum(hist.values()), longest, over))
    return bad == 0 and over == 0


def report(folder, cases=("saints", "bull", "frog", "bull_cap")):
    folder = Path(folder)
    print("%s   [part A: plan only; split satin stitches + tatami rows with one grid point]" % folder)
    ok = True
    for case in cases:
        f = folder / (case + "_stitches.json")
        if f.exists():
            plan = json.loads(f.read_text())
            ok &= line(case, long_stitches(plan), plan, "long stitches with an in-line point")
    print("   => %s" % ("PASS" if ok else "FAIL"))
    return ok


def exact(engine, cases=("saints", "bull", "frog", "bull_cap")):
    import tempfile
    sys.path.insert(0, str(Path(__file__).parent))
    from tagger import load, CASES
    print("%s   [part B: exactly the points split_long inserted]" % engine)
    ok = True
    for case in cases:
        plans = []
        for off in (False, True):
            eng = load(ROOT / engine)
            if off:
                eng.SPLIT_LEN = 1e9
            with tempfile.TemporaryDirectory() as tmp:
                eng.digitize(str(ROOT / CASES[case]["image"]), str(Path(tmp) / case), **CASES[case]["args"])
                plans.append(json.loads((Path(tmp) / (case + "_stitches.json")).read_text()))
        ok &= line(case, inserted(*plans), plans[0], "split stitches")
        longest, over = lengths(plans[1])
        print("            (same engine with the split switched off: longest stitch %.2f mm, over 7.0 mm: %d)" % (longest, over))
    print("   => %s" % ("PASS" if ok else "FAIL"))
    return ok


if __name__ == "__main__":
    args = sys.argv[1:]
    eng = None
    if "--exact" in args:
        i = args.index("--exact"); eng = args[i + 1]; del args[i:i + 2]
    res = [report(a) for a in args]
    if eng:
        res.append(exact(eng))
    sys.exit(0 if all(res) else 1)
