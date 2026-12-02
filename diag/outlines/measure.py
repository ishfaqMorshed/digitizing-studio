"""Measure outline-satin defects from a harness pickle.
    python diag/outlines/measure.py <pickle> [colour-name]
"""
import math
import pickle
import sys
from collections import defaultdict

import numpy as np
from scipy import ndimage as ndi

PPM = 16
MAX_SATIN = 7.5


def resample(pts, step):
    pts = np.asarray(pts, dtype=float)
    seg = np.hypot(*np.diff(pts[:, :2], axis=0).T)
    cum = np.concatenate([[0], np.cumsum(seg)])
    if cum[-1] < 1e-6:
        return pts[:1]
    n = max(1, int(round(cum[-1] / step)))
    t = np.linspace(0, cum[-1], n + 1)
    return np.stack([np.interp(t, cum, pts[:, i]) for i in range(pts.shape[1])], axis=1)


def ray_edge(mask, P, D, tmax, off=(0, 0)):
    steps = int(math.ceil(float(np.max(tmax)) * PPM * 2)) + 1
    t = np.arange(1, steps + 1) * 0.5 / PPM
    x = np.round((P[:, None, 0] + D[:, None, 0] * t) * PPM).astype(int) - off[1]
    y = np.round((P[:, None, 1] + D[:, None, 1] * t) * PPM).astype(int) - off[0]
    h, w = mask.shape
    ok = (x >= 0) & (x < w) & (y >= 0) & (y < h)
    inside = np.zeros(x.shape, bool)
    inside[ok] = mask[y[ok], x[ok]]
    first = np.argmax(~inside, axis=1)
    found = (~inside).any(axis=1) & (t[first] <= tmax)
    return np.where(found, t[first] - 0.25 / PPM, np.inf)


def internals(a, spacing, pull, mask, min_hw, off):
    """Replica of satin_along up to the edge lines; returns everything it computes on the way."""
    fine_step = min(spacing / 16, 0.03)
    r = resample(a, fine_step)
    n, k = len(r), max(1, int(round(1.0 / fine_step)))
    i = np.arange(n)
    t = r[np.minimum(i + k, n - 1), :2] - r[np.maximum(i - k, 0), :2]
    t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
    nrm = np.stack([-t[:, 1], t[:, 0]], axis=1)
    hw = np.clip(r[:, 2], min_hw, MAX_SATIN / 2 + 0.5)
    tmax = np.clip(1.6 * r[:, 2] + 0.3, 0.9, MAX_SATIN / 2 + 0.5)
    raw, sides = [], []
    for sign in (1.0, -1.0):
        e = ray_edge(mask, r[:, :2], nrm * sign, tmax, off)
        raw.append(e)
        sd = np.where(np.isfinite(e) & (e > 0.08), np.maximum(e, min_hw), hw)
        w = int(0.5 / fine_step) | 1
        if n >= w:
            sd = np.convolve(np.pad(sd, w // 2, mode="edge"), np.ones(w) / w, mode="valid")
        sides.append(sd)
    comp = np.where(sides[0] + sides[1] > 1.2, pull, 0.0)
    return dict(r=r, t=t, nrm=nrm, hw=hw, raw=raw, sides=sides, comp=comp, fine_step=fine_step)


def main(path, colour=None):
    rec = pickle.load(open(path, "rb"))
    lab = rec["lab"]
    tot = defaultdict(float)
    per_piece = []
    for p in rec["passes"]:
        if colour and p["name"] != colour:
            continue
        for si in p["strokes"]:
            s = rec["strokes"][si]
            if s["as_run"]:
                continue
            br = s.get("branches", [])
            deg = defaultdict(int)
            for u, v, _ in br:
                deg[u] += 1
                deg[v] += 1
            njunc = sum(1 for d in deg.values() if d >= 3)
            nfree = sum(1 for d in deg.values() if d == 1)
            L = inf_len = comp_len = 0.0
            trans = 0
            wj = []
            for sa in s.get("satin", []):
                if not sa["top"] or len(sa["a"]) < 2:
                    continue
                it = internals(sa["a"], sa["spacing"], sa["pull"], s["mask"], sa["min_hw"], s["off"])
                fs = it["fine_step"]
                n = len(it["r"])
                L += n * fs
                bad = ~np.isfinite(it["raw"][0]) | ~np.isfinite(it["raw"][1])
                inf_len += bad.sum() * fs
                comp_len += (it["comp"] > 0).sum() * fs
                trans += int((np.diff((it["comp"] > 0).astype(int)) != 0).sum())
            per_piece.append(dict(si=si, fine=s["fine"], min_hw=s["min_hw"], branches=len(br), junctions=njunc, free=nfree,
                                  L=L, inf_len=inf_len, comp_len=comp_len, trans=trans, pull=s["fab"]["pull"]))
            for k in ("L", "inf_len", "comp_len"):
                tot[k] += per_piece[-1][k]
            tot["trans"] += trans
            tot["junctions"] += njunc
            tot["free"] += nfree
            tot["branches"] += len(br)
            tot["pieces"] += 1
    print("satin stroke pieces %d, branches %d, junction nodes %d, free ends %d" % (tot["pieces"], tot["branches"], tot["junctions"], tot["free"]))
    print("centreline stitched as top satin: %.1f mm" % tot["L"])
    print("  ray_edge found no edge on a side (falls back to distance-transform width): %.1f mm (%.1f%%)" % (tot["inf_len"], 100 * tot["inf_len"] / max(tot["L"], 1e-9)))
    print("  pull comp applied: %.1f mm (%.1f%%); on/off switches along lines: %d" % (tot["comp_len"], 100 * tot["comp_len"] / max(tot["L"], 1e-9), tot["trans"]))
    return rec, per_piece


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
