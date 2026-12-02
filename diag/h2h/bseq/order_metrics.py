#!/usr/bin/env python3
"""Order quality that can be measured from the stitch plans alone (same rule for both tools).

    .venv/bin/python diag/h2h/bseq/order_metrics.py [case ...] [--dir folder --side ours --tag name]

  jump_mm        total needle travel between blocks (every move from the end of one block to the start of the next)
  jump_mm_mid    the same without the moves at colour changes
  best_mm        the same blocks of each colour re-ordered by nearest neighbour + 2-opt (a block may be sewn from
                 either end): what simple re-ordering alone would give.  excess = jump_mm_mid / best_mm
  returns        back-tracking: jumps of 10 mm or more that land within 5 mm of stitching sewn EARLIER in the same
                 colour (not counting the block just finished) - the needle comes back to an area it had left
  long_jumps     jumps of 25 mm or more inside a colour
  passes/threads colour stops against distinct thread colours (a thread threaded twice costs a stop)
  line_first_mm  length of colour-to-colour boundary where thin line work (under 2.5 mm wide) was sewn BEFORE the
                 wider area next to it;  line_last_mm: where it was sewn after (general practice: outlines last)
  dark_first     is the darkest thread the first colour sewn?
"""
import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib

R = lib.R


def tour_len(order, S, E, start):
    pos, L = start, 0.0
    for b, f in order:
        a, e = (E[b], S[b]) if f else (S[b], E[b])
        if pos is not None:
            L += float(np.hypot(*(a - pos)))
        pos = e
    return L


def best_order(blocks, start):
    """Nearest neighbour + 2-opt over blocks that may be sewn from either end. Returns travel in mm."""
    n = len(blocks)
    S = np.array([b[0] for b in blocks])
    E = np.array([b[-1] for b in blocks])
    if n == 1:
        return 0.0 if start is None else float(min(np.hypot(*(S[0] - start)), np.hypot(*(E[0] - start))))
    left = np.ones(n, bool)
    order, pos = [], start if start is not None else S[0]
    for _ in range(n):
        idx = np.flatnonzero(left)
        ds, de = np.hypot(*(S[idx] - pos).T), np.hypot(*(E[idx] - pos).T)
        if ds.min() <= de.min():
            b = idx[ds.argmin()]
            order.append((b, False))
            pos = E[b]
        else:
            b = idx[de.argmin()]
            order.append((b, True))
            pos = S[b]
        left[b] = False
    ent = lambda t: E[t[0]] if t[1] else S[t[0]]
    ext = lambda t: S[t[0]] if t[1] else E[t[0]]
    d = lambda p, q: float(np.hypot(*(p - q)))
    improved, sweeps = True, 0
    while improved and sweeps < 12:
        improved, sweeps = False, sweeps + 1
        for i in range(n - 1):
            pi = ext(order[i - 1]) if i > 0 else start
            for j in range(i + 1, n):
                nj = ent(order[j + 1]) if j + 1 < n else None
                old = (d(pi, ent(order[i])) if pi is not None else 0) + (d(ext(order[j]), nj) if nj is not None else 0)
                new = (d(pi, ext(order[j])) if pi is not None else 0) + (d(ent(order[i]), nj) if nj is not None else 0)
                if new < old - 1e-6:
                    order[i:j + 1] = [(b, not f) for b, f in order[i:j + 1][::-1]]
                    improved = True
    return tour_len(order, S, E, start)


def boundaries(plan, cv):
    """mm of boundary between a thin line pass and a wider area, by which of the two was sewn first."""
    top = np.full((cv.h, cv.w), -1, np.int16)
    for p, c in enumerate(plan):
        m = cv.zeros()
        for b in c["blocks"]:
            cv.draw(m, b, 1, 0.4)
        top[cv2.morphologyEx(m, cv2.MORPH_CLOSE, lib.disc(0.2)) > 0] = p
    n = len(plan)
    width = np.zeros((cv.h, cv.w), np.float32)
    r = int(1.5 * R)
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    for p in range(n):
        reg = top == p
        if not reg.any():
            continue
        dt = cv2.distanceTransform(reg.astype(np.uint8), cv2.DIST_L2, 3) / R
        wmax = cv2.dilate(dt, ker) * 2
        width[reg] = wmax[reg]
    first = last = other = 0.0
    thread = [tuple(c["rgb"]) for c in plan]
    for a, b, wa, wb in ((top[:, :-1], top[:, 1:], width[:, :-1], width[:, 1:]), (top[:-1], top[1:], width[:-1], width[1:])):
        m = (a >= 0) & (b >= 0) & (a != b)
        ia, ib, xa, xb = a[m], b[m], wa[m], wb[m]
        diff = np.array([thread[i] != thread[j] for i, j in zip(ia, ib)]) if len(ia) else np.zeros(0, bool)
        ia, ib, xa, xb = ia[diff], ib[diff], xa[diff], xb[diff]
        thin_a = (xa < 2.5) & (xb >= 1.8 * xa)
        thin_b = (xb < 2.5) & (xa >= 1.8 * xb)
        first += float(((thin_a & (ia < ib)) | (thin_b & (ib < ia))).sum()) / R
        last += float(((thin_a & (ia > ib)) | (thin_b & (ib > ia))).sum()) / R
        other += float((~thin_a & ~thin_b).sum()) / R
    return round(first), round(last), round(other)


def metrics(plan):
    cv = lib.Canvas(plan)
    blocks = lib.flat(plan)
    jump = mid = 0.0
    returns = long_j = 0
    best = 0.0
    pos = None
    for p, c in enumerate(plan):
        bl = c["blocks"]
        start = pos
        if pos is not None:
            jump += float(np.hypot(*(bl[0][0] - pos)))
        pts_seen = []
        tree, tree_n = None, 0
        for k in range(1, len(bl)):
            j = float(np.hypot(*(bl[k][0] - bl[k - 1][-1])))
            jump += j
            mid += j
            if j >= 25:
                long_j += 1
            if k >= 2:
                pts_seen.append(lib.resample(bl[k - 2], 1.0))
                if j >= 10:
                    tree = cKDTree(np.vstack(pts_seen))
                    dmin, _ = tree.query(bl[k][0])
                    if dmin <= 5.0:
                        returns += 1
        # what re-ordering the same blocks would give (entry from where the colour before ended is not counted)
        best += best_order(bl, None) if len(bl) > 1 else 0.0
        pos = bl[-1][-1]
    lf, ll, lo = boundaries(plan, cv)
    lums = [lib.lum(c["rgb"]) for c in plan]
    threads = len({tuple(c["rgb"]) for c in plan})
    return dict(blocks=len(blocks), passes=len(plan), threads=threads, jump_mm=round(jump), jump_mm_mid=round(mid), best_mm=round(best),
                excess=round(mid / best, 2) if best > 0 else None, returns=returns, long_jumps=long_j,
                line_first_mm=lf, line_last_mm=ll, other_boundary_mm=lo, dark_first=bool(int(np.argmin(lums)) == 0 and len(plan) > 1),
                order=["#%02x%02x%02x" % tuple(c["rgb"]) for c in plan])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cases", nargs="*")
    ap.add_argument("--dir", default="")
    ap.add_argument("--side", default="")
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    names = a.cases or [c["name"] for c in json.loads((lib.ROOT / "h2h" / "cases.json").read_text())]
    f = lib.X / ("order_metrics%s.json" % ("_" + a.tag if a.tag else ""))
    out = json.loads(f.read_text()) if f.exists() else {}
    keys = ["blocks", "passes", "threads", "jump_mm", "jump_mm_mid", "best_mm", "excess", "returns", "long_jumps", "line_first_mm", "line_last_mm", "dark_first"]
    print("%-11s %-2s " % ("design", "") + " ".join("%9s" % k[:9] for k in keys))
    for case in names:
        for side in ([a.side] if a.side else ["ours", "theirs"]):
            try:
                plan = lib.load_plan(side, case, a.dir or None)
            except FileNotFoundError:
                continue
            m = metrics(plan)
            out.setdefault(case, {})[side] = m
            print("%-11s %-2s " % (case, "S" if side == "ours" else "D") + " ".join("%9s" % m[k] for k in keys), flush=True)
            f.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
