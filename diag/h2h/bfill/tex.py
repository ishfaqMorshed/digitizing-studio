#!/usr/bin/env python3
"""Tatami anatomy from stitch data alone (DST or plan): how rows turn, row pitch, stitch length, the
needle offset from row to row, and how regular the needle-point pattern is.

    .venv/bin/python diag/h2h/bfill/tex.py                      (hand bull, Studio bull, Digitizer bull, both fqs, both badge)

A "pass" = a chain of consecutive stitches that keep one direction along the fill axis (the axis is found
per run from its long stitches). Only passes that have another pass within 0.45 mm sideways are kept
(the top layer; underlay rows lie 1 mm and more apart).
"""
import json
import math
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hist

ROOT = hist.ROOT


def axis_of(run, lo=2.5):
    v = np.diff(run, axis=0)
    L = np.hypot(v[:, 0], v[:, 1])
    m = L >= lo
    if m.sum() < 30:
        return None
    ang = np.degrees(np.arctan2(v[m, 1], v[m, 0])) % 180
    h, e = np.histogram(ang, bins=180, range=(0, 180), weights=L[m])
    hs = h + np.roll(h, 1) + np.roll(h, -1) + np.roll(h, 2) + np.roll(h, -2)
    k = int(np.argmax(hs))
    sel = np.abs((ang - (k + 0.5) + 90) % 180 - 90) <= 4
    # length-weighted circular mean of the doubled angle
    a2 = np.radians(2 * ang[sel])
    th = 0.5 * math.degrees(math.atan2((np.sin(a2) * L[m][sel]).sum(), (np.cos(a2) * L[m][sel]).sum())) % 180
    return th, float(hs[k] / max(1e-9, h.sum()))


def passes_of(run, th, min_len=2.0, cos_min=0.80):
    """Chains of same-direction stitches along the axis. Returns list of dicts(i0, i1, sign)."""
    u = np.array([math.cos(math.radians(th)), math.sin(math.radians(th))])
    v = np.diff(run, axis=0)
    L = np.hypot(v[:, 0], v[:, 1])
    c = (v @ u) / np.maximum(L, 1e-9)
    sgn = np.where(L < 1e-9, 0, np.where(c >= cos_min, 1, np.where(c <= -cos_min, -1, 9)))   # 0 = zero length, 9 = off axis
    out, i, n = [], 0, len(L)
    while i < n:
        if sgn[i] in (1, -1):
            j, s = i, sgn[i]
            while j + 1 < n and sgn[j + 1] in (s, 0):
                j += 1
            while sgn[j] == 0:
                j -= 1
            if abs(float((run[j + 1] - run[i]) @ u)) >= min_len:
                out.append(dict(i0=i, i1=j + 1, sign=int(s)))
            i = j + 1
        else:
            i += 1
    return out, u, L


def analyse_run(run, th, tag=""):
    ps, u, L = passes_of(run, th)
    nrm = np.array([-u[1], u[0]])
    T, N = run @ u, run @ nrm
    for p in ps:
        p["n"] = float(np.mean(N[p["i0"]:p["i1"] + 1]))
        p["len"] = float(abs(T[p["i1"]] - T[p["i0"]]))
    # keep the top layer: passes with a sewing-order neighbour closer than 0.45 mm sideways
    keep = []
    for k, p in enumerate(ps):
        near = [abs(ps[j]["n"] - p["n"]) for j in (k - 1, k + 1) if 0 <= j < len(ps)]
        if near and min(near) <= 0.45:
            keep.append(k)
    top = [ps[k] for k in keep]
    multi = [p for p in top if p["i1"] - p["i0"] >= 2]
    if len(top) < 20 or len(multi) < 0.5 * len(top):      # too few rows, or a satin column (one stitch per "pass")
        return None
    res = dict(tag=tag, axis_deg=round(th, 1), passes=len(top))
    # --- turns between consecutive top passes (in sewing order, opposite directions)
    link_n, link_len, gap, pitch_mid = [], [], [], []
    for a, b in zip(top, top[1:]):
        if a["sign"] == b["sign"] or b["i0"] - a["i1"] > 3:
            continue
        nl = b["i0"] - a["i1"]
        link_n.append(nl)
        link_len += [float(x) for x in L[a["i1"]:b["i0"]] if x > 1e-9]
        gap.append(float(np.hypot(*(run[b["i0"]] - run[a["i1"]]))))
        pitch_mid.append(abs(b["n"] - a["n"]))
    link_n = np.array(link_n)
    q = lambda a, ps=(10, 50, 90): [round(float(np.percentile(a, x)), 2) for x in ps] if len(a) else None
    res.update(turns=int(len(link_n)),
               turn_shared_point_pct=round(100 * float((link_n == 0).mean()), 1),
               turn_one_link_stitch_pct=round(100 * float((link_n == 1).mean()), 1),
               turn_more_links_pct=round(100 * float((link_n >= 2).mean()), 1),
               link_len_p10_50_90=q(link_len), link_under_05_pct_of_turns=round(100 * float(sum(1 for x in link_len if x < 0.5)) / max(1, len(link_n)), 1),
               pass_pitch_mean_n_p10_50_90=q(pitch_mid))
    # --- inside the passes
    inner, first, last, drift_f, drift_r, lat_end = [], [], [], [], [], []
    for p in top:
        i0, i1 = p["i0"], p["i1"]
        ls = L[i0:i1]
        ls = ls[ls > 1e-9]
        if len(ls) >= 3:
            inner += [float(x) for x in ls[1:-1]]
        if len(ls) >= 2:
            first.append(float(ls[0]))
            last.append(float(ls[-1]))
        # sideways drift of the pass: end-to-end, and of its inner needle points only
        lat_end.append(abs(float(N[i1] - N[i0])))
        if i1 - i0 >= 5:
            tt, nn = T[i0 + 1:i1], N[i0 + 1:i1]
            if np.ptp(tt) > 6:
                slope = np.polyfit(tt, nn, 1)[0]
                (drift_f if p["sign"] > 0 else drift_r).append(abs(float(slope)) * p["len"])
    res.update(stitch_len_inner_p10_50_90=q(inner), first_last_stitch_p10_50_90=q(first + last),
               first_last_under_05_pct=round(100 * float(np.mean(np.array(first + last) < 0.5)), 1) if first else None,
               first_last_min=round(float(min(first + last)), 2) if first else None,
               pass_sideways_end_to_end_p10_50_90=q(lat_end),
               inner_drift_dir_plus_p50=q(drift_f, (50,)), inner_drift_dir_minus_p50=q(drift_r, (50,)))
    # --- needle offset (phase) from pass to pass, as a share of the stitch length
    Ls = float(np.median(inner)) if inner else 4.0
    ph = []
    for p in top:
        t = T[p["i0"] + 1:p["i1"]]
        if len(t) >= 2:
            a = 2 * np.pi * (t % Ls) / Ls
            ph.append((p["n"], (math.atan2(np.sin(a).mean(), np.cos(a).mean()) / (2 * np.pi)) % 1.0, p["sign"]))
    ph.sort()
    dph = [round(((b[1] - a[1]) % 1.0) * 8) / 8 % 1.0 for a, b in zip(ph, ph[1:]) if 0.1 < b[0] - a[0] < 0.32]
    cnt = Counter(dph)
    res.update(stitch_len_used=round(Ls, 2), phase_step_between_neighbour_passes={str(k): round(v / max(1, len(dph)), 3) for k, v in sorted(cnt.items())},
               phase_sequence_sample=[round(x[1], 2) for x in ph[len(ph) // 2:len(ph) // 2 + 16]])
    # --- regularity of the needle-point pattern (inner points of the top passes only)
    pts = np.vstack([run[p["i0"] + 1:p["i1"]] for p in top if p["i1"] - p["i0"] >= 2])
    tree = cKDTree(pts)
    d, _ = tree.query(pts, k=2)
    nn = d[:, 1]
    nn = nn[nn > 1e-6]
    res.update(needle_points=int(len(pts)), nn_p5_50_95=q(nn, (5, 50, 95)), nn_cv=round(float(nn.std() / nn.mean()), 3),
               crowded_under_035_pct=round(100 * float((nn < 0.35).mean()), 2))
    # lattice test: share of points that have another point at displacement w (+-0.12 mm), for the best w up to 1.6 mm
    R = np.column_stack([pts @ u, pts @ nrm])
    tr = cKDTree(R)
    pairs = tr.query_pairs(1.3, output_type="ndarray")
    dv = R[pairs[:, 1]] - R[pairs[:, 0]]
    dv = np.where((dv[:, 1:2] < 0) | ((dv[:, 1:2] == 0) & (dv[:, 0:1] < 0)), -dv, dv)
    H, xe, ye = np.histogram2d(dv[:, 0], dv[:, 1], bins=[np.arange(-1.32, 1.33, 0.08), np.arange(0, 1.33, 0.08)])
    Hs = H.copy()
    best = []
    for _ in range(4):
        if Hs.max() <= 0:
            break
        i, j = np.unravel_index(int(np.argmax(Hs)), Hs.shape)
        w = np.array([(xe[i] + xe[i + 1]) / 2, (ye[j] + ye[j + 1]) / 2])
        sel = np.hypot(*(dv - w).T) <= 0.2
        w = dv[sel].mean(axis=0)
        hit = int((np.hypot(*(dv - w).T) <= 0.12).sum())
        best.append(dict(along=round(float(w[0]), 2), across=round(float(w[1]), 2), dist=round(float(np.hypot(*w)), 2), share_of_points_pct=round(100.0 * hit / len(R), 1)))
        Hs[max(0, i - 3):i + 4, max(0, j - 3):j + 4] = 0
    res["lattice_vectors"] = sorted(best, key=lambda b: b["dist"])
    return res


def analyse_file(path, tag, min_run=300):
    p, rs = hist.runs(path)
    out = []
    for ri, run in enumerate(rs):
        if len(run) < min_run:
            continue
        ax = axis_of(run)
        if not ax:
            continue
        with np.errstate(all="ignore"):
            r = analyse_run(run, ax[0], "%s run %d (%d stitches)" % (tag, ri, len(run) - 1))
        if r:
            out.append(r)
    return out


if __name__ == "__main__":
    files = [("hand bull", ROOT / "samples/manual_bull/bull_manual.dst"),
             ("studio bull", hist.OUT / "ours/bull.dst"), ("digitizer bull", hist.OUT / "theirs/bull.dst"),
             ("studio fqs", hist.OUT / "ours/fqs.dst"), ("digitizer fqs", hist.OUT / "theirs/fqs.dst"),
             ("studio badge", hist.OUT / "ours/badge.dst"), ("digitizer badge", hist.OUT / "theirs/badge.dst")]
    if len(sys.argv) > 1:
        files = [(Path(a).stem, Path(a)) for a in sys.argv[1:]]
    allres = {}
    for tag, f in files:
        res = analyse_file(f, tag)
        res.sort(key=lambda r: -r["passes"])
        allres[tag] = res[:2]
        for r in res[:2]:
            print(json.dumps(r))
            print()
    (ROOT / "diag/h2h/bfill/tex.json").write_text(json.dumps(allres, indent=1))
