#!/usr/bin/env python3
"""Measure how a stitch file was digitized: colour blocks, stitch types, densities, underlay.
Usage: python analyze_dst.py file.dst"""
import sys
import numpy as np
import pyembroidery as pe


def load_blocks(path):
    """-> list of colour blocks; each block is a list of continuous segments (Nx2 arrays, mm)."""
    p = pe.read(path)
    blocks, cur, seg = [], [], []
    for x, y, c in p.stitches:
        c &= pe.COMMAND_MASK
        if c == pe.STITCH:
            seg.append((x / 10, y / 10))
        else:
            if len(seg) > 1:
                cur.append(np.array(seg))
            seg = [(x / 10, y / 10)] if c == pe.JUMP else []
            if c in (pe.COLOR_CHANGE, pe.STOP):
                blocks.append(cur)
                cur = []
    if len(seg) > 1:
        cur.append(np.array(seg))
    blocks.append(cur)
    return p, blocks


def classify(seg):
    """Label every stitch of a segment: 'satin' (zigzag), 'fill' (rows of in-line stitches) or 'run'."""
    v = np.diff(seg, axis=0)
    L = np.hypot(v[:, 0], v[:, 1])
    u = v / np.maximum(L, 1e-9)[:, None]
    dot = np.sum(u[:-1] * u[1:], axis=1)                     # cos of the turn after each stitch
    rev = np.concatenate([dot < -0.75, [False]])             # reverses after this stitch
    rev_before = np.concatenate([[False], dot < -0.75])
    straight = np.concatenate([dot > 0.9, [False]]) | np.concatenate([[False], dot > 0.9])
    kind = np.full(len(L), "run", dtype=object)
    kind[(rev & rev_before) & (L > 0.5)] = "satin"           # zigzag: reverses on both sides
    kind[straight & (L > 1.5) & (kind != "satin")] = "fill"
    # a fill row's first/last stitch reverses on one side only: attach it to the fill
    for i in range(len(L)):
        if kind[i] == "run" and (rev[i] != rev_before[i]) and L[i] > 0.8:
            if (i > 0 and kind[i - 1] == "fill") or (i + 1 < len(L) and kind[i + 1] == "fill"):
                kind[i] = "fill"
    for _ in range(2):                                       # smooth isolated labels
        for i in range(1, len(L) - 1):
            if kind[i - 1] == kind[i + 1] != kind[i]:
                kind[i] = kind[i - 1]
    return kind, L, u


def phases(kind):
    out, start = [], 0
    for i in range(1, len(kind) + 1):
        if i == len(kind) or kind[i] != kind[start]:
            out.append((kind[start], start, i))
            start = i
    return out


def satin_stats(seg, a, b):
    pts = seg[a:b + 1]
    L = np.hypot(*np.diff(pts, axis=0).T)
    sp = np.hypot(*(pts[2:] - pts[:-2]).T) if len(pts) > 2 else np.array([np.nan])
    return float(np.median(L)), float(np.median(sp))


def fill_stats(seg, a, b):
    pts = seg[a:b + 1]
    v = np.diff(pts, axis=0)
    L = np.hypot(v[:, 0], v[:, 1])
    long = L > 1.5
    if long.sum() < 4:
        return None
    ang = np.arctan2(v[long, 1], v[long, 0]) % np.pi          # row direction, weighted by length
    th = 0.5 * np.arctan2((np.sin(2 * ang) * L[long]).sum(), (np.cos(2 * ang) * L[long]).sum())
    nrm = np.array([-np.sin(th), np.cos(th)])
    proj = np.sort(pts @ nrm)
    d = np.diff(proj)
    d = d[(d > 0.12) & (d < 3.0)]
    return float(np.degrees(th) % 180), float(np.median(d)) if d.size else float("nan"), float(np.median(L[long]))


def describe(path):
    p, blocks = load_blocks(path)
    cmd = [s[2] & pe.COMMAND_MASK for s in p.stitches]
    b = p.bounds()
    print("%s: %.1f x %.1f mm, %d stitches, %d trims, %d colour changes" % (
        path, (b[2] - b[0]) / 10, (b[3] - b[1]) / 10, cmd.count(pe.STITCH), cmd.count(pe.TRIM), cmd.count(pe.COLOR_CHANGE)))
    summary = []
    for bi, segs in enumerate(blocks, 1):
        tot = dict(satin=0, fill=0, run=0)
        thread = 0.0
        rows = []
        for seg in segs:
            kind, L, _ = classify(seg)
            thread += L.sum()
            for k, a, e in phases(kind):
                tot[k] += e - a
                if k == "satin" and e - a >= 12:
                    w, sp = satin_stats(seg, a, e)
                    rows.append(("satin", e - a, w, sp, None))
                elif k == "fill" and e - a >= 20:
                    fs = fill_stats(seg, a, e)
                    if fs:
                        rows.append(("fill", e - a, fs[2], fs[1], fs[0]))
                elif k == "run" and e - a >= 6:
                    rows.append(("run", e - a, float(np.median(L[a:e])), None, None))
        n = sum(tot.values())
        print("\nColour block %d: %d stitches in %d continuous segments (%.0f mm of thread)  satin %d%%  fill %d%%  run %d%%" % (
            bi, n, len(segs), thread, 100 * tot["satin"] / max(n, 1), 100 * tot["fill"] / max(n, 1), 100 * tot["run"] / max(n, 1)))
        for kind_name in ("fill", "satin", "run"):
            sel = [r for r in rows if r[0] == kind_name]
            if not sel:
                continue
            w = np.array([r[1] for r in sel], float)
            if kind_name == "fill":
                sp = np.array([r[3] for r in sel]); ln = np.array([r[2] for r in sel]); an = [r[4] for r in sel]
                dense = sp < 0.8
                if dense.any():
                    print("   top fill:  row spacing %.2f mm, stitch length %.2f mm, angle(s) %s  [%d stitches]" % (
                        np.average(sp[dense], weights=w[dense]), np.average(ln[dense], weights=w[dense]),
                        sorted({int(round(x / 5) * 5) for x, dn in zip(an, dense) if dn}), w[dense].sum()))
                if (~dense).any():
                    print("   open fill (underlay): row spacing %.2f mm, stitch length %.2f mm, angle(s) %s  [%d stitches]" % (
                        np.average(sp[~dense], weights=w[~dense]), np.average(ln[~dense], weights=w[~dense]),
                        sorted({int(round(x / 5) * 5) for x, dn in zip(an, dense) if not dn}), w[~dense].sum()))
            elif kind_name == "satin":
                wd = np.array([r[2] for r in sel]); sp = np.array([r[3] for r in sel])
                dense = sp < 0.8
                if dense.any():
                    print("   satin:     spacing %.2f mm, column width median %.2f mm (range %.1f-%.1f)  [%d stitches]" % (
                        np.average(sp[dense], weights=w[dense]), np.average(wd[dense], weights=w[dense]), wd[dense].min(), wd[dense].max(), w[dense].sum()))
                if (~dense).any():
                    print("   zigzag underlay: spacing %.2f mm, width %.2f mm  [%d stitches]" % (
                        np.average(sp[~dense], weights=w[~dense]), np.average(wd[~dense], weights=w[~dense]), w[~dense].sum()))
            else:
                ln = np.array([r[2] for r in sel])
                print("   run:       stitch length %.2f mm  [%d stitches]" % (np.average(ln, weights=w), w.sum()))
        summary.append((n, tot))
    return p, blocks


if __name__ == "__main__":
    for f in sys.argv[1:]:
        describe(f)
        print()
