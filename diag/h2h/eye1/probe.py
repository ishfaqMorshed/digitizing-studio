#!/usr/bin/env python3
"""eye1: numbers behind what the close-ups show (read-only on both engines' outputs).

    .venv/bin/python diag/h2h/eye1/probe.py fills <case> fx0,fy0,fx1,fy1 [hand]
        every thread inside the window (fractions of the design's ink box, like a crop): thread length per mm2,
        stitch length, dominant stitch angle, spacing between fill rows, share of stitches under 0.5 mm.
    .venv/bin/python diag/h2h/eye1/probe.py blocks <case> <side> <colour index>
        per block of one colour: angle, row spacing, first-15 % against the rest (underlay or not).
    .venv/bin/python diag/h2h/eye1/probe.py artwidth <case> fx0,fy0,fx1,fy1 [dark|red]
        width of a dark (or red) horizontal band of the ARTWORK inside the window, in mm (median over columns).
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "out" / "h2h"
NAMES = {"ours": "STUDIO", "theirs": "DIGITIZER", "hand": "HAND"}


def load(case, side):
    if side == "hand":
        f = OUT / "x-eye1" / (case + "_hand_stitches.json")
    else:
        f = OUT / side / (case + "_stitches.json")
    frame = json.loads((OUT / "frames" / (case + ".json")).read_text())
    sc, sh = frame["sides"][side]["scale"], frame["sides"][side]["shift"]
    plan = json.loads(f.read_text())
    cols = []
    for c in plan["colours"]:
        bl = [np.array(b, float) * sc + np.array(sh) for b in c["blocks"] if len(b) > 1]
        cols.append((c.get("name"), c["rgb"], bl))
    return frame, cols


def window(frame, spec):
    x0, y0, x1, y1 = frame["ink_box_mm"]
    fx0, fy0, fx1, fy1 = [float(v) for v in spec.split(",")]
    return x0 + fx0 * (x1 - x0), y0 + fy0 * (y1 - y0), x0 + fx1 * (x1 - x0), y0 + fy1 * (y1 - y0)


def angle_and_rows(seg_a, seg_b):
    """Dominant direction (deg, 0..180, 0 = along x) of the stitches and the spacing between parallel rows."""
    v = seg_b - seg_a
    L = np.hypot(v[:, 0], v[:, 1])
    keep = L >= 1.0
    if keep.sum() < 8:
        return None, None, 0
    ang = np.degrees(np.arctan2(v[keep, 1], v[keep, 0])) % 180.0
    hist, edges = np.histogram(ang, bins=36, range=(0, 180), weights=L[keep])
    k = int(hist.argmax())
    lo, hi = edges[k] - 5, edges[k + 1] + 5
    sel = (ang >= lo) & (ang <= hi) if lo >= 0 and hi <= 180 else ((ang >= lo % 180) | (ang <= hi % 180))
    share = float(L[keep][sel].sum() / L[keep].sum())
    a = np.radians(np.median(ang[sel]))
    nrm = np.array([-np.sin(a), np.cos(a)])
    mid = (seg_a[keep][sel] + seg_b[keep][sel]) / 2
    d = np.sort(mid @ nrm)
    rows = [d[0]]
    acc = [d[0]]
    cents = []
    for val in d[1:]:
        if val - acc[-1] > 0.10:
            cents.append(float(np.mean(acc)))
            acc = [val]
        else:
            acc.append(val)
    cents.append(float(np.mean(acc)))
    gaps = np.diff(cents)
    gaps = gaps[gaps < 2.0]
    return float(np.degrees(a)), (float(np.median(gaps)) if len(gaps) >= 3 else None), share


def cmd_fills(case, spec, sides):
    for side in sides:
        try:
            frame, cols = load(case, side)
        except (FileNotFoundError, KeyError):
            continue
        wx0, wy0, wx1, wy1 = window(frame, spec)
        area = (wx1 - wx0) * (wy1 - wy0)
        print("== %s %s window %.1f..%.1f x %.1f..%.1f mm (%.0f mm2)" % (case, NAMES[side], wx0, wx1, wy0, wy1, area))
        for ci, (name, rgb, bl) in enumerate(cols):
            A, B = [], []
            for b in bl:
                a0, b0 = b[:-1], b[1:]
                mid = (a0 + b0) / 2
                inside = (mid[:, 0] >= wx0) & (mid[:, 0] <= wx1) & (mid[:, 1] >= wy0) & (mid[:, 1] <= wy1)
                A.append(a0[inside])
                B.append(b0[inside])
            if not A:
                continue
            A, B = np.vstack(A), np.vstack(B)
            if len(A) < 5:
                continue
            L = np.hypot(*(B - A).T)
            ang, rows, share = angle_and_rows(A, B)
            print("   %d %-22s rgb=%-15s n=%5d  thread %.2f mm/mm2  stitch med %.2f p90 %.2f  <0.5mm %4.1f%%  angle %s  row spacing %s  (main direction holds %.0f%% of thread)" % (
                ci, str(name)[:22], rgb, len(L), L.sum() / area, np.median(L), np.percentile(L, 90), 100 * (L < 0.5).mean(),
                "%.0f deg" % ang if ang is not None else "-", "%.2f mm" % rows if rows else "-", 100 * share))


def cmd_blocks(case, side, ci):
    frame, cols = load(case, side)
    name, rgb, bl = cols[ci]
    print("== %s %s colour %d %s %s" % (case, NAMES[side], ci, name, rgb))
    for bi, b in enumerate(bl):
        L = np.hypot(*np.diff(b, axis=0).T)
        n = len(L)
        k = max(8, int(0.15 * n))
        parts = []
        for tag, sl in (("first15%", slice(0, k)), ("rest", slice(k, n))):
            ang, rows, share = angle_and_rows(b[:-1][sl], b[1:][sl])
            parts.append("%s: n=%d med %.2f angle %s rows %s" % (tag, len(L[sl]), np.median(L[sl]) if len(L[sl]) else 0,
                                                             "%.0f" % ang if ang is not None else "-", "%.2f" % rows if rows else "-"))
        print("   blk %2d n=%5d  %s" % (bi, n, " | ".join(parts)))


def cmd_artwidth(case, spec, what):
    frame = json.loads((OUT / "frames" / (case + ".json")).read_text())
    ppm = frame["ppm"]
    art = np.asarray(Image.open(OUT / "frames" / (case + "_art.png")).convert("RGB")).astype(int)
    wx0, wy0, wx1, wy1 = window(frame, spec)
    sub = art[int(wy0 * ppm):int(wy1 * ppm), int(wx0 * ppm):int(wx1 * ppm)]
    if what == "dark":
        m = sub.max(axis=2) < 90
    else:
        m = (sub[..., 0] > 150) & (sub[..., 1] < 110) & (sub[..., 2] < 110)
    per_col = m.sum(axis=0) / ppm
    print("%s artwork %s band in window: median %.2f mm, p10 %.2f, p90 %.2f (over %d columns)" % (
        case, what, np.median(per_col), np.percentile(per_col, 10), np.percentile(per_col, 90), len(per_col)))


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "fills":
        cmd_fills(sys.argv[2], sys.argv[3], ["ours", "theirs"] + (["hand"] if len(sys.argv) > 4 else []))
    elif cmd == "blocks":
        cmd_blocks(sys.argv[2], sys.argv[3], int(sys.argv[4]))
    elif cmd == "artwidth":
        cmd_artwidth(sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else "dark")
