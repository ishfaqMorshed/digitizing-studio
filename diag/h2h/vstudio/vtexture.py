#!/usr/bin/env python3
"""checker vstudio, rule 6: how even is the tatami, measured on the stitch plan itself (no renderer).

    .venv/bin/python diag/h2h/vstudio/vtexture.py <side> [<side> ...] [--only fqs,bull]

  <side> = a variant folder under out/h2h/x-vstudio, or ours / theirs / hand (the lead's folders, read only).

A PASS is a run of stitches that keeps its heading (the heading turns round at every row end). Only passes with an
inner needle point and stitches of 2 mm or more are looked at: that is tatami, satin columns have none.
  parallel_pct   share of those long stitches lying within 1.5 degrees of the block's row direction
  gap_*          for every 0.1 mm of thread in such passes: distance to the nearest thread of ANOTHER pass in the same
                 block (a run of the needle without a trim). Even rows = all gaps alike. gap_cv = spread / mean; doubled_pct = thread closer than
                 0.08 mm to its neighbour (lying on top of it); open_pct = more than 0.32 mm from any neighbour.
  twill_pct      inner needle points that have a needle point of the NEXT pass a quarter stitch along (1.0 mm, within
                 0.2 mm) and about 0.2 mm across: the regular twill step of a hand-digitized fill.
Writes out/h2h/x-vstudio/texture.json.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common

OUT = common.OUT / "x-vstudio"


def folder(side):
    return common.OUT / side if side in ("ours", "theirs", "hand") else OUT / side


def passes_of(block):
    """Split one block into passes: maximal runs of long stitches with a steady heading."""
    a = np.array(block, float)
    if len(a) < 4:
        return []
    v = np.diff(a, axis=0)
    L = np.hypot(v[:, 0], v[:, 1])
    out, cur = [], [0]
    for i in range(1, len(v)):
        cosang = float((v[i - 1] * v[i]).sum() / max(L[i - 1] * L[i], 1e-9))
        if cosang > 0.94 and L[i] >= 0.6 and L[i - 1] >= 0.6:       # keeps heading (within 20 degrees)
            cur.append(i)
        else:
            out.append(cur)
            cur = [i]
    out.append(cur)
    res = []
    for seg in out:
        Ls = L[seg]
        if len(seg) >= 2 and (Ls >= 2.0).sum() >= 1 and Ls.max() <= 4.85:
            res.append((a[seg[0]:seg[-1] + 2], Ls))
    return res


def measure(colours):
    par_n = par_all = 0
    gaps = []
    tw_ok = tw_all = 0
    blocks = [b for c in colours for b in c["blocks"]]
    for b in blocks:
        P = passes_of(b)                                 # passes of this block (one run of the needle without a trim)
        if len(P) < 6:
            continue
        # row direction of the block: length-weighted mode of the long stitches, modulo 180 degrees
        ang, wts = [], []
        for pts, Ls in P:
            v = np.diff(pts, axis=0)
            ok = Ls >= 2.0
            ang += list(np.degrees(np.arctan2(v[ok, 1], v[ok, 0])) % 180.0)
            wts += list(Ls[ok])
        ang, wts = np.array(ang), np.array(wts)
        hist, edges = np.histogram(ang, bins=360, range=(0, 180), weights=wts)
        hist = hist + np.roll(hist, 1) + np.roll(hist, -1)
        row = (edges[hist.argmax()] + 0.25) % 180.0
        dev = np.abs((ang - row + 90.0) % 180.0 - 90.0)
        fill = dev <= 20.0                               # top-layer rows and their returns; the underlay runs at 45 degrees to it
        par_all += float(wts[fill].sum())
        par_n += float(wts[fill & (dev <= 1.5)].sum())
        # thread samples every 0.1 mm, tagged with their pass
        ca, sa = np.cos(np.radians(row)), np.sin(np.radians(row))
        S, tag, needles = [], [], []
        for pi, (pts, Ls) in enumerate(P):
            v = np.diff(pts, axis=0)
            d = np.degrees(np.arctan2(v[:, 1], v[:, 0])) % 180.0
            if np.abs((d - row + 90.0) % 180.0 - 90.0).max() > 20.0:
                continue
            for p, q, l in zip(pts[:-1], pts[1:], Ls):
                n = max(1, int(round(l / 0.1)))
                t = (np.arange(n) + 0.5) / n
                S.append(p[None] + (q - p)[None] * t[:, None])
                tag.append(np.full(n, pi))
            for p in pts[1:-1]:                          # inner needle points, in row coordinates (u along, w across)
                needles.append((pi, p[0] * ca + p[1] * sa, -p[0] * sa + p[1] * ca))
        if not S:
            continue
        S, tag = np.vstack(S), np.concatenate(tag)
        tree = cKDTree(S)
        dist, idx = tree.query(S, k=24, distance_upper_bound=1.0)
        other = (tag[np.clip(idx, 0, len(S) - 1)] != tag[:, None]) & np.isfinite(dist)
        first = np.where(other.any(axis=1), np.where(other, dist, np.inf).min(axis=1), np.nan)
        gaps.append(first[np.isfinite(first)])
        if needles:
            N = np.array(needles)
            tn = cKDTree(N[:, 1:])
            for pi, u, w in N:
                near = tn.query_ball_point([u, w], 1.5)
                hit = False
                for j in near:
                    if N[j, 0] == pi:
                        continue
                    du, dw = N[j, 1] - u, N[j, 2] - w
                    if 0.1 <= dw <= 0.3 and abs(abs(du) - 1.0) <= 0.2:
                        hit = True
                        break
                tw_all += 1
                tw_ok += hit
    if not gaps:
        return {}
    g = np.concatenate(gaps)
    return dict(parallel_pct=round(100 * par_n / max(par_all, 1e-9), 1), gap_mean=round(float(g.mean()), 3),
                gap_p10=round(float(np.percentile(g, 10)), 3), gap_p90=round(float(np.percentile(g, 90)), 3),
                gap_cv=round(float(g.std() / g.mean()), 3), doubled_pct=round(100 * float((g < 0.08).mean()), 1),
                open_pct=round(100 * float((g > 0.32).mean()), 1),
                twill_pct=round(100 * tw_ok / max(tw_all, 1), 1), fill_thread_mm=round(par_all, 0))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sides", nargs="+")
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    tf = OUT / "texture.json"
    T = json.loads(tf.read_text()) if tf.exists() else {}
    for side in a.sides:
        T.setdefault(side, {})
        for case in common.cases(a.only, "theirs" if side == "theirs" else "ours"):
            f = folder(side) / (case["name"] + "_stitches.json")
            if not f.exists():
                continue
            m = measure(json.loads(f.read_text())["colours"])
            T[side][case["name"]] = m
            print("%-10s %-12s %s" % (side, case["name"], "  ".join("%s=%s" % kv for kv in m.items())), flush=True)
    tf.write_text(json.dumps(T, indent=1))


if __name__ == "__main__":
    main()
