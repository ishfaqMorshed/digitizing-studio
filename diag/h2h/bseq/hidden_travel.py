#!/usr/bin/env python3
"""How many trims of a plan could be replaced by a covered travel run, if a move were allowed to hide under ANY
stitching that is sewn later (any shape, any colour)?  Plans only, same rule for both tools.

    .venv/bin/python diag/h2h/bseq/hidden_travel.py saints frog tiger monogram [--sides ours,theirs]

For the trim in front of block j (a = where the thread is cut, b = where block j starts):
  later  = everything sewn from block j on (block j itself included: it is sewn after the move), drawn as 0.4 mm
           thread, row gaps of 0.2 mm closed, then shrunk by the 0.5 mm safety margin. Single running lines and
           sparse underlay vanish in the shrink, so only solid fill / satin counts as cover.
  plain    jump of 2 mm or less (Digitizer sews these as an ordinary stitch, TRIM_OVER = 2.0)
  straight the straight line a -> b lies in `later` (the first and last 1.0 mm are free: a move starts and ends at
           a shape's edge, as Digitizer's Hider.END allows)
  route15  a path a -> b inside `later` exists and is at most 15 mm long (Studio's Linker.MAX_MM)
  route40  the same, up to 40 mm (Digitizer's Hider max_len)
Two kinds of cover: "any" later thread, and "dark" = later thread not more than 30 luminance steps lighter than
the travelling thread (Studio's own rule, digitize.py line 2817: a light thread does not hide a dark run).
"""
import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from skimage.graph import MCP_Geometric

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib

R = lib.R
MARGIN, END = 0.5, 1.0


def passable(mask):
    m = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, lib.disc(0.2))
    return cv2.erode(m, lib.disc(MARGIN)) > 0


def straight(ok, cv, a, b):
    L = float(np.hypot(*(b - a)))
    if L <= 2 * END:
        return False
    t = np.linspace(END / L, 1 - END / L, max(2, int(L / 0.1)))
    pts = a[None] + (b - a)[None] * t[:, None]
    return bool(cv.sample(ok, pts).all())


def near(ok, cv, p, x0, y0):
    q = cv.px([p])[0]
    r = int(round(END * R))
    out = []
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dx * dx + dy * dy <= r * r:
                x, y = q[0] + dx - x0, q[1] + dy - y0
                if 0 <= y < ok.shape[0] and 0 <= x < ok.shape[1] and ok[y, x]:
                    out.append((y, x))
    return out


def routed(ok, cv, a, b, max_len=40.0):
    """Length (mm) of the shortest path a -> b inside ok, or None."""
    pad = int((max_len + 2) * R)
    qa, qb = cv.px([a])[0], cv.px([b])[0]
    x0, x1 = max(0, min(qa[0], qb[0]) - pad), min(cv.w, max(qa[0], qb[0]) + pad)
    y0, y1 = max(0, min(qa[1], qb[1]) - pad), min(cv.h, max(qa[1], qb[1]) + pad)
    win = ok[y0:y1, x0:x1]
    s, e = near(win, cv, a, x0, y0), near(win, cv, b, x0, y0)
    if not s or not e:
        return None
    mcp = MCP_Geometric(np.where(win, 1.0, np.inf))
    cum, _ = mcp.find_costs(s, max_cumulative_cost=max_len * R + 1)
    best = min(cum[y, x] for y, x in e)
    if not np.isfinite(best) or best > max_len * R:
        return None
    return float(best) / R


def analyse(side, case, causes):
    plan = lib.load_plan(side, case)
    cv = lib.Canvas(plan)
    blocks = lib.flat(plan)
    cols = sorted({tuple(b["rgb"]) for b in blocks})
    later = {c: cv.zeros() for c in cols}
    cause_of = {r["i"]: r for r in causes}
    rows = []
    for j in range(len(blocks) - 1, 0, -1):
        b, prev = blocks[j], blocks[j - 1]
        cv.draw(later[tuple(b["rgb"])], b["pts"], 1, 0.4)
        if b["p"] != prev["p"]:
            continue
        A, B = prev["pts"][-1], b["pts"][0]
        jump = float(np.hypot(*(B - A)))
        own = lib.lum(b["rgb"])
        rec = dict(i=b["i"], p=b["p"], jump=round(jump, 2), cause=cause_of[b["i"]]["cause"])
        for kind in ("any", "dark"):
            m = cv.zeros()
            for c in cols:
                if kind == "any" or c == tuple(b["rgb"]) or lib.lum(c) <= own + 30:
                    m |= later[c]
            ok = passable(m)
            if jump <= 2.0:
                res = "plain"
            elif straight(ok, cv, A, B):
                res = "straight"
            else:
                L = routed(ok, cv, A, B, 40.0) if jump <= 40 else None
                res = "none" if L is None else ("route15" if L <= 15 else "route40")
                if L is not None:
                    rec["len_" + kind] = round(L, 1)
            rec[kind] = res
        # the same test with ONLY the destination block's own later stitching of the same colour as cover
        rows.append(rec)
    return rows[::-1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cases", nargs="+")
    ap.add_argument("--sides", default="ours,theirs")
    a = ap.parse_args()
    causes = json.loads((lib.X / "trim_causes.json").read_text())
    f = lib.X / "hidden_travel.json"
    out = json.loads(f.read_text()) if f.exists() else {}
    kinds = ["plain", "straight", "route15", "route40", "none"]
    print("%-9s %-9s %5s | %s | %s" % ("design", "tool", "mid", "ANY later cover: " + " ".join("%8s" % k for k in kinds),
                                        "DARK-or-same cover: " + " ".join("%8s" % k for k in kinds)))
    for case in a.cases:
        for side in a.sides.split(","):
            if side not in causes.get(case, {}):
                continue
            rows = analyse(side, case, causes[case][side]["trims"])
            out.setdefault(case, {})[side] = rows
            cnt = lambda key, k: sum(1 for r in rows if r[key] == k)
            print("%-9s %-9s %5d | %s | %s" % (case, lib.SIDES[side], len(rows),
                  "                " + " ".join("%8d" % cnt("any", k) for k in kinds),
                  "                    " + " ".join("%8d" % cnt("dark", k) for k in kinds)), flush=True)
            f.write_text(json.dumps(out))


if __name__ == "__main__":
    main()
