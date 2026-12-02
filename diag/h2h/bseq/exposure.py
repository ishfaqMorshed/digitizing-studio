#!/usr/bin/env python3
"""How many mm of CONNECTING stitches stay visible on top?  (simulation only)

Connecting stitches are taken from each engine's own record, so nothing is guessed:
  Digitizer  'walk' (hidden move) and 'link' (plain join) stitches in out/h2h/x-bseq/theirs_<case>_objects.json
  Studio     the Linker's joins between blocks and the Router's travel runs inside fills, recorded by
             dump_ours.py (out/h2h/x-bseq/ours_inst/<case>_items.json) and found again in the stitch plan
The cover test is the same for both: a connecting stitch is covered where SOLID stitching sewn after it lies over
it (all later non-connecting stitches drawn as 0.5 mm thread; lone running lines and sparse underlay are removed
by a 0.3 mm opening, so only fill and satin count). What is not covered is split by what it lies on:
  own    solid stitching of its own thread colour (a run on top of finished stitching, low contrast)
  other  solid stitching of another colour (a stray line in the wrong colour)
  bare   no solid stitching at all (a thread across open fabric or a gap)

    .venv/bin/python diag/h2h/bseq/exposure.py tiger monogram [--draw]
"""
import argparse
import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib

R = lib.R
TH = 0.5          # mm thread as drawn for the cover test
OPEN = 0.3        # mm opening: what counts as solid


def theirs_sequence(case, suffix=""):
    """-> list of runs: dict(rgb, pts Nx2, lab [per point: label of the stitch that ENDS at that point])"""
    D = json.loads((lib.X / ("theirs_%s%s_objects.json" % (case, suffix))).read_text())
    runs = []
    for o in D["objects"]:
        for r in o["runs"]:
            lab = ["conn:" + l if l in ("walk", "link") else "top" for l in r["lab"]]
            runs.append(dict(rgb=o["rgb"], pts=np.array(r["pts"], float), lab=lab))
    return runs


def ours_sequence(case, tag=""):
    plan = lib.load_plan("ours", case, lib.X / ("ours_inst" + tag))
    D = json.loads((lib.X / ("ours_inst" + tag) / (case + "_items.json")).read_text())
    runs = [dict(rgb=c["rgb"], pts=b, lab=["top"] * len(b)) for c in plan for b in c["blocks"]]
    index = {}
    for ri, r in enumerate(runs):
        for i, p in enumerate(r["pts"]):
            index.setdefault((round(float(p[0]), 2), round(float(p[1]), 2)), []).append((ri, i))
    conns = [("link", j["pts"]) for p in D["passes"] for j in p["joins"] if j["linked"] and len(j["pts"]) > 1]
    conns += [("travel", t) for t in D["fill_travel"] if len(t) > 1]
    found = missed = 0
    missed_mm = 0.0
    for kind, poly in conns:
        ok = False
        for ri, i in index.get((round(poly[0][0], 2), round(poly[0][1], 2)), []):
            pts = runs[ri]["pts"]
            j, k, good, marks = i, 1, True, []
            while k < len(poly):
                if j + 1 < len(pts) and math.dist(pts[j + 1], poly[k]) <= 0.02:
                    j += 1
                    marks.append(j)
                    k += 1
                elif math.dist(pts[j], poly[k]) < 0.31:       # dropped by clean_block (closer than 0.3 mm)
                    k += 1
                else:
                    good = False
                    break
            if good and marks:
                for m in marks:
                    runs[ri]["lab"][m] = "conn:" + kind
                ok = True
                break
        found += ok
        missed += not ok
        if not ok:
            missed_mm += sum(math.dist(a, b) for a, b in zip(poly, poly[1:]))
    return runs, dict(connectors=len(conns), matched=found, not_found=missed, not_found_mm=round(missed_mm, 1))


def measure(runs, draw=None):
    allp = np.vstack([r["pts"] for r in runs])
    org = allp.min(0) - 3
    W = int((allp[:, 0].max() + 3 - org[0]) * R) + 1
    Hh = int((allp[:, 1].max() + 3 - org[1]) * R) + 1
    px = lambda p: np.round((np.asarray(p, float) - org) * R).astype(np.int32)
    th = max(1, int(round(TH * R)))
    ker = lib.disc(OPEN)
    # final solid colour on top (non-connecting stitches only), per thread colour in sewing order
    cols, topcol = [], np.full((Hh, W), -1, np.int16)
    layer, cur = None, None
    def flush():
        if layer is not None:
            topcol[cv2.morphologyEx(layer, cv2.MORPH_OPEN, ker) > 0] = cols.index(cur)
    for r in runs:
        c = tuple(r["rgb"])
        if c != cur:
            flush()
            cur = c
            if c not in cols:
                cols.append(c)
            layer = np.zeros((Hh, W), np.uint8)
        q = px(r["pts"])
        for i in range(1, len(q)):
            if r["lab"][i] == "top":
                cv2.line(layer, tuple(int(v) for v in q[i - 1]), tuple(int(v) for v in q[i]), 1, th)
    flush()
    later = np.zeros((Hh, W), np.uint8)
    later_c = [np.zeros((Hh, W), np.uint8) for _ in cols]
    lums = [lib.lum(c) for c in cols]
    tot = {}
    bad = []
    for r in reversed(runs):
        q = px(r["pts"])
        own = cols.index(tuple(r["rgb"]))
        i = len(q) - 1
        while i >= 1:
            if r["lab"][i] == "top":
                cv2.line(later, tuple(int(v) for v in q[i - 1]), tuple(int(v) for v in q[i]), 1, th)
                cv2.line(later_c[own], tuple(int(v) for v in q[i - 1]), tuple(int(v) for v in q[i]), 1, th)
                i -= 1
                continue
            j = i                                           # a connecting run: points j0-1 .. i
            kind = r["lab"][i]
            while j - 1 >= 1 and r["lab"][j - 1] == kind:
                j -= 1
            seg = r["pts"][j - 1:i + 1]
            L = float(np.hypot(*np.diff(seg, axis=0).T).sum())
            t = tot.setdefault(kind, dict(runs=0, mm=0.0, shown=0.0, own=0.0, other=0.0, bare=0.0, light_only=0.0, runs_shown_over_1mm=0))
            t["runs"] += 1
            t["mm"] += L
            if L > 0.05:
                s = lib.resample(seg, 0.1)
                sq = px(s)
                x0, y0 = max(0, sq[:, 0].min() - 8), max(0, sq[:, 1].min() - 8)
                x1, y1 = min(W, sq[:, 0].max() + 9), min(Hh, sq[:, 1].max() + 9)
                solid = cv2.morphologyEx(later[y0:y1, x0:x1], cv2.MORPH_OPEN, ker)
                sx, sy = np.clip(sq[:, 0], 0, W - 1), np.clip(sq[:, 1], 0, Hh - 1)
                cov = solid[sy - y0, sx - x0] > 0
                dk = np.zeros((y1 - y0, x1 - x0), np.uint8)
                for ci in range(len(cols)):
                    if ci == own or lums[ci] <= lums[own] + 30:
                        dk |= later_c[ci][y0:y1, x0:x1]
                cov_dark = cv2.morphologyEx(dk, cv2.MORPH_OPEN, ker)[sy - y0, sx - x0] > 0
                step = L / max(1, len(s) - 1)
                un = ~cov
                tc = topcol[sy, sx]
                shown = float(un.sum()) * step
                t["shown"] += shown
                t["light_only"] += float((cov & ~cov_dark).sum()) * step
                t["own"] += float((un & (tc == own)).sum()) * step
                t["other"] += float((un & (tc >= 0) & (tc != own)).sum()) * step
                t["bare"] += float((un & (tc < 0)).sum()) * step
                if shown > 1.0:
                    t["runs_shown_over_1mm"] += 1
                if draw is not None and un.any():
                    bad.append((s[un], kind))
            i = j - 1
    for t in tot.values():
        for k in ("mm", "shown", "own", "other", "bare", "light_only"):
            t[k] = round(t[k], 1)
    if draw is not None:
        S = 14
        img = np.full((int(Hh * S / R), int(W * S / R), 3), 255, np.uint8)
        P = lambda p: np.round((np.asarray(p, float) - org) * S).astype(np.int32)
        for r in runs:
            col = tuple(int(255 - (255 - v) * 0.35) for v in r["rgb"][::-1])
            if min(col) > 235:
                col = (222, 222, 222)
            cv2.polylines(img, [P(r["pts"])], False, col, max(1, int(0.3 * S)), cv2.LINE_AA)
        for s, kind in bad:
            for p in P(s):
                cv2.circle(img, (int(p[0]), int(p[1])), 2, (0, 0, 255) if "link" in kind or "walk" in kind else (255, 0, 200), -1)
        cv2.imwrite(str(draw), img)
    return tot


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cases", nargs="+")
    ap.add_argument("--draw", action="store_true")
    ap.add_argument("--sides", default="ours,theirs")
    ap.add_argument("--tag", default="")
    ap.add_argument("--theirs-suffix", default="")
    a = ap.parse_args()
    f = lib.X / "exposure.json"
    out = json.loads(f.read_text()) if f.exists() else {}
    for case in a.cases:
        for side in a.sides.split(","):
            if side == "theirs":
                runs, note = theirs_sequence(case, a.theirs_suffix), {}
            else:
                runs, note = ours_sequence(case, a.tag)
            d = lib.X / ("%s_%s_exposed%s.png" % (case, side, a.tag + (a.theirs_suffix if side == "theirs" else ""))) if a.draw else None
            tot = measure(runs, d)
            n = sum(len(r["pts"]) - 1 for r in runs)
            out.setdefault(case, {})[side + a.tag + (a.theirs_suffix if side == "theirs" else "")] = dict(kinds=tot, note=note, stitches=n)
            print("%-9s %-9s %s" % (case, lib.SIDES[side], note or ""))
            for k, t in tot.items():
                print("     %-12s runs %4d  %7.1f mm   not covered %6.1f mm (on own colour %6.1f, on another colour %6.1f, on bare fabric %6.1f)  runs showing > 1 mm: %d   covered ONLY by a lighter thread: %6.1f mm" % (
                    k, t["runs"], t["mm"], t["shown"], t["own"], t["other"], t["bare"], t["runs_shown_over_1mm"], t["light_only"]), flush=True)
            f.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
