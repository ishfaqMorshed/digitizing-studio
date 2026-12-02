#!/usr/bin/env python3
"""Checker's own reading of the machine files (DST) of both tools and of the hand-digitized bull.

    .venv/bin/python diag/h2h/vcritic/dst_checks.py  ->  out/h2h/x-vcritic/dst_checks.json

For every DST: stitch-length shares (<0.3, <=0.3, <0.5), zero-length stitches, stitches >=6.9 / >=7.0 / >7.0 mm,
longest stitch, trims, colour changes, header name, where the file ends, raw trim encoding.
For the fills named in TURNS: how a fill row turns (shared needle point or a short link stitch).
"""
import json
import math
import sys
from pathlib import Path

import numpy as np
import pyembroidery as pe

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "out" / "h2h"


def runs_of(path):
    """Stitch runs (lists of points in mm) split at every non-stitch command, with the command that ended them."""
    p = pe.read(str(path))
    runs, cur, colour = [], [], 0
    for x, y, c in p.stitches:
        c &= pe.COMMAND_MASK
        if c == pe.STITCH:
            cur.append((x / 10.0, y / 10.0))
            continue
        if len(cur) > 1:
            runs.append((colour, cur))
        cur = []
        if c in (pe.COLOR_CHANGE, pe.STOP):
            colour += 1
    if len(cur) > 1:
        runs.append((colour, cur))
    return p, runs


def lengths(runs):
    out = []
    for _, r in runs:
        a = np.array(r)
        out.append(np.hypot(*np.diff(a, axis=0).T))
    return np.concatenate(out) if out else np.array([0.0])


def raw_header(path):
    b = Path(path).read_bytes()
    head = b[:512].decode("latin1")
    f = {}
    for key in ("LA:", "ST:", "CO:", "AX:", "AY:"):
        i = head.find(key)
        if i >= 0:
            f[key[:2]] = head[i + 3:head.find("\r", i)].strip()
    return f, len(b)


def file_stats(path):
    p, runs = runs_of(path)
    L = lengths(runs)
    cmd = [s[2] & pe.COMMAND_MASK for s in p.stitches]
    hdr, size = raw_header(path)
    last = [s for s in p.stitches if s[2] & pe.COMMAND_MASK == pe.STITCH][-1]
    first = [s for s in p.stitches if s[2] & pe.COMMAND_MASK == pe.STITCH][0]
    end = p.stitches[-1]
    return dict(stitches=cmd.count(pe.STITCH), trims=cmd.count(pe.TRIM), colour_changes=cmd.count(pe.COLOR_CHANGE),
                runs=len(runs), n_len=int(len(L)),
                under_03_pct=round(100 * float((L < 0.295).mean()), 2), upto_03_pct=round(100 * float((L <= 0.305).mean()), 2),
                under_05_pct=round(100 * float((L < 0.5).mean()), 2), zero_len=int((L < 0.005).sum()),
                ge_69=int((L >= 6.895).sum()), ge_70=int((L >= 6.995).sum()), gt_70=int((L > 7.005).sum()), gt_80=int((L > 8.005).sum()),
                longest=round(float(L.max()), 2), header=hdr, bytes=size,
                first_stitch_mm=[first[0] / 10.0, first[1] / 10.0], last_stitch_mm=[last[0] / 10.0, last[1] / 10.0],
                last_record_mm=[end[0] / 10.0, end[1] / 10.0])


def turns(run, min_long=1.5):
    """How fill rows turn inside one stitch run. A row = consecutive long stitches that keep one direction (within
    20 degrees of the run's main fill direction, same sense). Between two rows of opposite sense: count the stitches
    that are not part of either row and their lengths."""
    a = np.array(run)
    v = np.diff(a, axis=0)
    L = np.hypot(v[:, 0], v[:, 1])
    ang = np.degrees(np.arctan2(v[:, 1], v[:, 0]))
    long_ = L >= min_long
    # dominant direction of long stitches, modulo 180, weighted by length
    hist, edges = np.histogram(np.mod(ang[long_], 180.0), bins=180, range=(0, 180), weights=L[long_])
    main = float(edges[hist.argmax()] + 0.5)
    d = np.mod(ang - main + 90.0, 180.0) - 90.0                # deviation from the main direction, modulo 180
    along = long_ & (np.abs(d) <= 20.0)
    sense = np.where(np.cos(np.radians(ang - main)) > 0, 1, -1)
    rows, i, n = [], 0, len(L)
    while i < n:
        if along[i]:
            j = i
            while j + 1 < n and along[j + 1] and sense[j + 1] == sense[i]:
                j += 1
            rows.append((i, j, sense[i]))
            i = j + 1
        else:
            i += 1
    shared = link1 = more = same_sense = 0
    link_len, lean_first = [], []
    pitch = []
    for (i0, j0, s0), (i1, j1, s1) in zip(rows, rows[1:]):
        gap = i1 - j0 - 1                                       # stitches between the two rows
        if s0 == s1:
            same_sense += 1
            continue
        if gap == 0:
            shared += 1
        elif gap == 1:
            link1 += 1
            link_len.append(float(L[j0 + 1]))
        else:
            more += 1
        # distance between the two rows (perpendicular to the main direction), taken at row mid points
        m0 = a[i0:j0 + 2].mean(axis=0)
        m1 = a[i1:j1 + 2].mean(axis=0)
        nx, ny = -math.sin(math.radians(main)), math.cos(math.radians(main))
        pitch.append(abs((m1[0] - m0[0]) * nx + (m1[1] - m0[1]) * ny))
    par = float((np.abs(d[L >= 2.0]) <= 1.5).mean()) if (L >= 2.0).any() else 0.0
    q = lambda x, p: round(float(np.percentile(x, p)), 2) if len(x) else None
    return dict(points=len(run), main_angle=round(main, 1), rows=len(rows), turns_shared_point=shared, turns_one_link_stitch=link1,
                turns_more=more, same_sense_pairs=same_sense,
                link_len_p10_p50_p90=[q(link_len, 10), q(link_len, 50), q(link_len, 90)],
                link_under_05=int(sum(1 for x in link_len if x < 0.5)),
                row_pitch_p10_p50_p90=[q(pitch, 10), q(pitch, 50), q(pitch, 90)],
                long_stitches_parallel_pct=round(100 * par, 1),
                stitch_len_median_long=q(L[long_], 50), short_under_05=int((L < 0.5).sum()), n_stitches=int(len(L)))


def main():
    res = dict(files={}, turns={})
    for side in ("ours", "theirs"):
        for f in sorted((OUT / side).glob("*.dst")):
            res["files"]["%s/%s" % (side, f.stem)] = file_stats(f)
    res["files"]["hand/bull"] = file_stats(ROOT / "samples" / "manual_bull" / "bull_manual.dst")
    # the biggest stitch run of the bull's first colour = its base fill, in all three sources
    for tag, path in (("hand/bull", ROOT / "samples" / "manual_bull" / "bull_manual.dst"),
                      ("ours/bull", OUT / "ours" / "bull.dst"), ("theirs/bull", OUT / "theirs" / "bull.dst"),
                      ("ours/fqs", OUT / "ours" / "fqs.dst"), ("theirs/fqs", OUT / "theirs" / "fqs.dst"),
                      ("ours/badge", OUT / "ours" / "badge.dst"), ("theirs/badge", OUT / "theirs" / "badge.dst")):
        _, runs = runs_of(path)
        big = sorted(runs, key=lambda r: -len(r[1]))[:3]
        res["turns"][tag] = [dict(colour=c, **turns(r)) for c, r in big]
    (OUT / "x-vcritic" / "dst_checks.json").write_text(json.dumps(res, indent=1))
    print("%-20s %7s %5s %3s %7s %7s %7s %5s %5s %5s %5s %6s  %-10s %s" % (
        "file", "stitch", "trims", "cc", "<0.3%", "<=0.3%", "<0.5%", "zero", ">=6.9", ">=7.0", ">7.0", "long", "name", "end record mm"))
    for k, v in res["files"].items():
        print("%-20s %7d %5d %3d %7.2f %7.2f %7.2f %5d %5d %5d %5d %6.2f  %-10s %s  first %s" % (
            k, v["stitches"], v["trims"], v["colour_changes"], v["under_03_pct"], v["upto_03_pct"], v["under_05_pct"], v["zero_len"],
            v["ge_69"], v["ge_70"], v["gt_70"], v["longest"], v["header"].get("LA", "?"), v["last_record_mm"], v["first_stitch_mm"]))
    print()
    for k, rows in res["turns"].items():
        for r in rows:
            print("%-12s colour %d: %5d pts, fill angle %5.1f, rows %4d | turns: shared point %4d, one link stitch %4d (len p10/50/90 %s, %d under 0.5), more %3d | row pitch %s | long stitches parallel %5.1f%% | short<0.5: %d of %d" % (
                k, r["colour"], r["points"], r["main_angle"], r["rows"], r["turns_shared_point"], r["turns_one_link_stitch"],
                r["link_len_p10_p50_p90"], r["link_under_05"], r["turns_more"], r["row_pitch_p10_p50_p90"], r["long_stitches_parallel_pct"],
                r["short_under_05"], r["n_stitches"]))


if __name__ == "__main__":
    main()
