#!/usr/bin/env python3
"""Eye review: production numbers side by side (metrics.json of each run) plus my own machine measures from the stitch plan:
density cells (thread mm per mm2: share over 16, over 20, over 25, the worst cell, the largest connected patch over 20),
needle points per mm2 (worst cell, cells over 10), zig-zag stitches under 0.7 mm, longest stitch in the plan.
    python diag/paint/review-eye/side_by_side.py"""
import json, math, sys
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import paint_bench as pb
RUNS = [("satin", "satin"), ("paint-colour", "paint-colour"), ("paint-layers", "paint-layers"), ("MERGED", "review-eye")]
cases = json.loads((pb.REF / "cases_paint.json").read_text())
COLS = ["colour_err", "wrong_pct", "main_lost", "accent_kept_pct", "ssim", "bare_pct", "spill_pct", "threads", "colour_changes", "stitches", "trims", "tiny_blocks", "overbuilt_pct", "short_stitch_pct", "needle_hot_pct"]
print("%-11s %-13s " % ("case", "engine") + " ".join("%9s" % c[:9] for c in COLS))
M = {}
for name, folder in RUNS:
    d = json.loads((ROOT / "out/paint" / folder / "metrics.json").read_text())
    rows = d["cases"] if isinstance(d, dict) and "cases" in d else d
    if isinstance(rows, dict):
        rows = [dict(v, name=k) for k, v in rows.items()]
    M[name] = {r.get("name", r.get("case")): r for r in rows}
for c in cases:
    for name, _ in RUNS:
        r = M[name].get(c["name"], {})
        print("%-11s %-13s " % (c["name"], name) + " ".join("%9s" % r.get(k, "") for k in COLS))
print()
print("%-11s %-13s %7s %7s %7s %7s %9s %8s %8s %9s %8s" % ("case", "engine", ">16 %", ">20 %", ">25 %", "worst", "patch>20", "ndl max", "ndl>10", "zz<0.7mm", "longest"))
for c in cases:
    rgb, design = pb.target(c)
    hh, ww = int(math.ceil(design.shape[0] / pb.PPM)), int(math.ceil(design.shape[1] / pb.PPM))
    for name, folder in RUNS:
        seq = [k for k in json.loads((ROOT / "out/paint" / folder / (c["name"] + "_stitches.json")).read_text())["colours"] if k["blocks"]]
        shift, _ = pb.register(design, seq)
        thread = np.zeros((hh, ww)); needle = np.zeros((hh, ww)); zz = 0; longest = 0.0
        for k in seq:
            for b in k["blocks"]:
                a = np.array(b, float) + shift
                np.add.at(needle, (np.clip(a[:, 1].astype(int), 0, hh - 1), np.clip(a[:, 0].astype(int), 0, ww - 1)), 1)
                seg = np.diff(a, axis=0)
                L = np.hypot(seg[:, 0], seg[:, 1])
                if len(L):
                    longest = max(longest, L.max())
                for i in np.nonzero(L > 0)[0]:
                    n = max(1, int(L[i] / 0.25)); t = (np.arange(n) + 0.5) / n
                    np.add.at(thread, (np.clip((a[i, 1] + seg[i, 1] * t).astype(int), 0, hh - 1), np.clip((a[i, 0] + seg[i, 0] * t).astype(int), 0, ww - 1)), L[i] / n)
                if len(a) >= 4:
                    ok = L > 1e-6; u = np.zeros_like(seg); u[ok] = seg[ok] / L[ok, None]
                    rev = (u[:-1] * u[1:]).sum(axis=1) < -0.5
                    mid = np.zeros(len(L), bool); mid[1:-1] = rev[:-1] & rev[1:]
                    zz += int((mid & (L >= 0.25) & (L < 0.7)).sum())
        used = thread > 0.5
        n = float(used.sum())
        lab, k = ndi.label(thread > 20)
        patch = int(np.bincount(lab.ravel())[1:].max()) if k else 0
        print("%-11s %-13s %7.2f %7.2f %7.2f %7.1f %9d %8d %8d %9d %8.2f" % (c["name"], name, 100 * (thread > 16).sum() / n, 100 * (thread > 20).sum() / n,
              100 * (thread > 25).sum() / n, thread.max(), patch, needle.max(), (needle > 10).sum(), zz, longest))
