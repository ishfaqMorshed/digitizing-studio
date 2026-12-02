#!/usr/bin/env python3
"""How evenly do the rows of a tatami lie side by side? Cut the top layer with lines ACROSS the rows and
measure the gap from every thread to the next one (centre to centre), near the row ends and in the middle.

    .venv/bin/python diag/h2h/bfill/gaps.py <file.dst | plan.json> ...

Parallel rows give one gap everywhere (0.2 mm at "0.40" density). Rows that fan out from a shared end point
(a straight return row) give gaps from 0 to twice the nominal value.
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hist
import tex


def load_runs(path):
    path = Path(path)
    if path.suffix == ".dst":
        return hist.runs(path)[1]
    return [np.array(b, float) for c in json.loads(path.read_text())["colours"] for b in c["blocks"] if len(b) > 1]


def gaps_of_run(run, th):
    ps, u, L = tex.passes_of(run, th)
    nrm = np.array([-u[1], u[0]])
    T, N = run @ u, run @ nrm
    for p in ps:
        p["n"] = float(np.mean(N[p["i0"]:p["i1"] + 1]))
    top = [p for k, p in enumerate(ps) if any(abs(ps[j]["n"] - p["n"]) <= 0.45 for j in (k - 1, k + 1) if 0 <= j < len(ps))]
    if len(top) < 20 or np.median([p["i1"] - p["i0"] for p in top]) < 3:      # too few rows, or satin (1-2 stitches a "row")
        return None
    segs = []                                              # (t0, n0, t1, n1, distance of the stitch's middle from the nearer pass end)
    for p in top:
        t_a, t_b = T[p["i0"]], T[p["i1"]]
        for i in range(p["i0"], p["i1"]):
            if abs(T[i + 1] - T[i]) < 1e-6:
                continue
            segs.append((T[i], N[i], T[i + 1], N[i + 1], min(t_a, t_b), max(t_a, t_b)))
    segs = np.array(segs)
    lo, hi = np.minimum(segs[:, 0], segs[:, 2]), np.maximum(segs[:, 0], segs[:, 2])
    out = dict(end=[], mid=[])
    for t in np.arange(segs[:, [0, 2]].min() + 0.35, segs[:, [0, 2]].max(), 0.7):
        hit = (lo <= t) & (hi > t)
        if hit.sum() < 3:
            continue
        s = segs[hit]
        n = s[:, 1] + (s[:, 3] - s[:, 1]) * (t - s[:, 0]) / (s[:, 2] - s[:, 0])
        d_end = np.minimum(t - s[:, 4], s[:, 5] - t)       # how far this crossing is from the end of its own row
        order = np.argsort(n)
        g = np.diff(n[order])
        de = np.minimum(d_end[order][:-1], d_end[order][1:])
        ok = g < 0.7
        out["end"] += [float(x) for x in g[ok & (de < 1.5)]]
        out["mid"] += [float(x) for x in g[ok & (de >= 3.0)]]
    return out, len(top)


def main():
    res = {}
    for f in sys.argv[1:]:
        runs = load_runs(f)
        best = None
        for run in runs:
            if len(run) < 200:
                continue
            ax = tex.axis_of(run)
            if not ax:
                continue
            with np.errstate(all="ignore"):
                r = gaps_of_run(run, ax[0])
            if r and (best is None or r[1] > best[1]):
                best = r
        if not best:
            print(f, "no tatami found")
            continue
        g, n = best
        row = {}
        for k in ("end", "mid"):
            a = np.array(g[k])
            if len(a) < 20:
                continue
            row[k] = dict(n=int(len(a)), p10=round(float(np.percentile(a, 10)), 3), p50=round(float(np.percentile(a, 50)), 3),
                          p90=round(float(np.percentile(a, 90)), 3), under_005_pct=round(100 * float((a < 0.05).mean()), 1),
                          over_032_pct=round(100 * float((a > 0.32).mean()), 1), cv=round(float(a.std() / a.mean()), 2))
        tag = "/".join(Path(f).parts[-2:])
        res[tag] = row
        print("%-40s passes %4d  " % (tag, n) + "   ".join("%s: p10 %.2f p50 %.2f p90 %.2f  <0.05: %4.1f%%  >0.32: %4.1f%%  cv %.2f" % (
            "within 1.5 mm of a row end" if k == "end" else "3 mm and more inside", v["p10"], v["p50"], v["p90"], v["under_005_pct"], v["over_032_pct"], v["cv"]) for k, v in row.items()))
    Path(hist.ROOT / "diag/h2h/bfill/gaps.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
