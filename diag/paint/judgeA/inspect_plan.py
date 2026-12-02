#!/usr/bin/env python3
"""Judge A: what a machine would punish that paint_bench.py does not print.

    python diag/paint/judgeA/inspect_plan.py <out dir> [case ...]

Reads <case>_stitches.json and <case>.dst from an output folder of paint_bench.py and measures, with
paint_bench's own target / registration / top-thread simulation:
  * the thread list in stitch order (colour, lightness, blocks, stitches, area laid, area still on top)
  * hidden thread (laid, then covered by a later pass) and stacks of 3 or more layers
  * bare fabric inside the design (0.6 mm or more from the silhouette) against bare at the rim
  * thin thread on top (single runs / satin under about 0.7 mm): how many mm show, how many mm lie on a
    part of the drawing of a visibly different colour ("stray"), how many mm cross open fabric
  * narrow satin: zig-zag stitches shorter than 1.0 mm and shorter than 0.7 mm
  * fragments: blocks whose thread is under 8 mm long or whose extent is under 2.5 mm
Nothing here is tuned to a prototype; it is the same code for every folder.
"""
import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import paint_bench as pb          # noqa: E402
import pyembroidery as pe         # noqa: E402

PPM = pb.PPM


def disc(r_mm):
    r = max(1, int(round(r_mm * PPM)))
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))


def lab_of(rgb):
    return pb.to_lab(np.array([[rgb]], np.uint8))[0, 0]


def samples(block, shift, step=0.1):
    """Points every `step` mm along a block, with the length each stands for."""
    a = np.array(block, float) + shift
    seg = np.diff(a, axis=0)
    L = np.hypot(seg[:, 0], seg[:, 1])
    pts, w = [], []
    for i in np.nonzero(L > 0)[0]:
        n = max(1, int(math.ceil(L[i] / step)))
        t = (np.arange(n) + 0.5) / n
        pts.append(np.stack([a[i, 0] + seg[i, 0] * t, a[i, 1] + seg[i, 1] * t], axis=1))
        w.append(np.full(n, L[i] / n))
    if not pts:
        return np.zeros((0, 2)), np.zeros(0), L
    return np.vstack(pts), np.concatenate(w), L


def zigzag(block):
    """Lengths of the stitches that sit between two reversals (a satin column)."""
    a = np.array(block, float)
    if len(a) < 4:
        return np.zeros(0)
    v = np.diff(a, axis=0)
    L = np.hypot(v[:, 0], v[:, 1])
    ok = L > 1e-6
    u = np.zeros_like(v)
    u[ok] = v[ok] / L[ok, None]
    cos = (u[:-1] * u[1:]).sum(axis=1)                 # turn between stitch k and k+1
    rev = cos < -0.5
    mid = np.zeros(len(L), bool)
    mid[1:-1] = rev[:-1] & rev[1:]
    return L[mid]


def analyse(case, out):
    rgb, design = pb.target(case)
    data = json.loads((out / (case["name"] + "_stitches.json")).read_text())
    seq = [c for c in data["colours"] if c["blocks"]]
    shift, iou = pb.register(design, seq)
    shape = design.shape
    n_design = float(design.sum())
    close = disc(0.2)
    thin_ker = disc(0.3)
    top = np.full(shape, -1, np.int32)
    layers = np.zeros(shape, np.uint8)
    closed, thin = [], []
    for i, c in enumerate(seq):
        layer = np.zeros(shape, np.uint8)
        for b in c["blocks"]:
            if len(b) > 1:
                cv2.polylines(layer, [np.round((np.array(b) + shift) * PPM).astype(np.int32)], False, 1, thickness=2)
        cl = cv2.morphologyEx(layer, cv2.MORPH_CLOSE, close) > 0
        solid = cv2.morphologyEx(cl.astype(np.uint8), cv2.MORPH_OPEN, thin_ker) > 0
        closed.append(cl)
        thin.append(cl & ~solid)
        top[cl] = i
        layers += cl
    cover = top >= 0
    edge_out = ndi.distance_transform_edt(~design) / PPM          # mm outside the design
    edge_in = ndi.distance_transform_edt(design) / PPM            # mm inside the design
    sharp = pb.to_lab(cv2.GaussianBlur(rgb, (0, 0), 0.15 * PPM))
    passes = []
    tot = dict(thin_mm=0.0, stray_mm=0.0, open_mm=0.0, open_runs_over_2mm=0, narrow_1mm=0, narrow_07mm=0, zig=0,
               frag_short=0, frag_small=0, stitches=0, blocks=0, hidden_mm2=0.0, laid_mm2=0.0, longest_open_mm=0.0)
    for i, c in enumerate(seq):
        tl = lab_of(c["rgb"])
        st = sum(len(b) for b in c["blocks"])
        laid = closed[i].sum() / PPM ** 2
        seen = (top == i).sum() / PPM ** 2
        p = dict(n=i, rgb="#%02x%02x%02x" % tuple(c["rgb"]), name=c.get("name", ""), L=round(float(tl[0]), 0),
                 blocks=len(c["blocks"]), stitches=st, tiny=sum(1 for b in c["blocks"] if len(b) <= 12),
                 laid_mm2=round(laid, 0), on_top_mm2=round(seen, 0), thin_mm=0.0, stray_mm=0.0, open_mm=0.0)
        for b in c["blocks"]:
            if len(b) < 2:
                continue
            pts, w, L = samples(b, shift)
            a = np.array(b, float)
            ext = math.hypot(*(a.max(axis=0) - a.min(axis=0)))
            tot["frag_short"] += L.sum() < 8.0
            tot["frag_small"] += ext < 2.5
            z = zigzag(b)
            tot["zig"] += len(z)
            tot["narrow_1mm"] += int(((z >= 0.25) & (z < 1.0)).sum())
            tot["narrow_07mm"] += int(((z >= 0.25) & (z < 0.7)).sum())
            if not len(pts):
                continue
            xi = np.clip(np.round(pts[:, 0] * PPM).astype(int), 0, shape[1] - 1)
            yi = np.clip(np.round(pts[:, 1] * PPM).astype(int), 0, shape[0] - 1)
            is_thin = thin[i][yi, xi] & (top[yi, xi] == i)
            dE = np.linalg.norm(sharp[yi, xi] - tl[None], axis=1)
            inside = design[yi, xi]
            p["thin_mm"] += float(w[is_thin].sum())
            p["stray_mm"] += float(w[is_thin & inside & (dE > 25)].sum())
            out_far = edge_out[yi, xi] > 0.5
            p["open_mm"] += float(w[out_far].sum())
            # contiguous stretches over open fabric
            run = 0.0
            for flag, ww in zip(out_far, w):
                if flag:
                    run += ww
                else:
                    if run > 2.0:
                        tot["open_runs_over_2mm"] += 1
                    tot["longest_open_mm"] = max(tot["longest_open_mm"], run)
                    run = 0.0
            if run > 2.0:
                tot["open_runs_over_2mm"] += 1
            tot["longest_open_mm"] = max(tot["longest_open_mm"], run)
        for k in ("thin_mm", "stray_mm", "open_mm"):
            tot[k] += p[k]
            p[k] = round(p[k], 0)
        tot["stitches"] += st
        tot["blocks"] += len(c["blocks"])
        tot["laid_mm2"] += laid
        tot["hidden_mm2"] += laid - seen
        passes.append(p)
    bare = design & ~cover
    # threads: nearest pair
    uniq = sorted({tuple(c["rgb"]) for c in seq})
    labs = np.array([lab_of(u) for u in uniq])
    pairs = []
    for a in range(len(uniq)):
        for b in range(a + 1, len(uniq)):
            pairs.append((float(np.linalg.norm(labs[a] - labs[b])), "#%02x%02x%02x" % uniq[a], "#%02x%02x%02x" % uniq[b]))
    pairs.sort()
    # the machine file itself
    pat = pe.read(str(out / (case["name"] + ".dst")))
    cmd = [s[2] & pe.COMMAND_MASK for s in pat.stitches]
    jumps = cmd.count(pe.JUMP)
    res = dict(
        case=case["name"], overlap_iou=round(float(iou), 3), threads=len(uniq), passes=len(seq),
        hidden_thread_pct=round(100 * tot["hidden_mm2"] / max(1.0, tot["laid_mm2"]), 1),
        layers2_pct=round(100 * float((layers[design] >= 2).mean()), 1),
        layers3_pct=round(100 * float((layers[design] >= 3).mean()), 1),
        layers4_pct=round(100 * float((layers[design] >= 4).mean()), 2),
        bare_pct=round(100 * float(bare.sum() / n_design), 2),
        bare_inside_pct=round(100 * float((bare & (edge_in > 0.6)).sum() / n_design), 2),
        bare_rim_pct=round(100 * float((bare & (edge_in <= 0.6)).sum() / n_design), 2),
        thin_on_top_mm=round(tot["thin_mm"]), stray_thin_mm=round(tot["stray_mm"]),
        open_fabric_mm=round(tot["open_mm"]), open_runs_over_2mm=int(tot["open_runs_over_2mm"]),
        longest_open_run_mm=round(tot["longest_open_mm"], 1),
        zigzag_stitches=int(tot["zig"]), satin_under_1mm=int(tot["narrow_1mm"]), satin_under_07mm=int(tot["narrow_07mm"]),
        satin_under_1mm_pct=round(100 * tot["narrow_1mm"] / max(1, tot["stitches"]), 1),
        blocks=int(tot["blocks"]), blocks_thread_under_8mm=int(tot["frag_short"]), blocks_extent_under_2_5mm=int(tot["frag_small"]),
        dst_stitches=cmd.count(pe.STITCH), dst_trims=cmd.count(pe.TRIM), dst_colour_changes=cmd.count(pe.COLOR_CHANGE), dst_jumps=jumps,
        nearest_threads=[(round(d, 1), a, b) for d, a, b in pairs[:4]],
        passes_list=passes)
    return res


def main():
    out = Path(sys.argv[1]).resolve()
    want = set(sys.argv[2:])
    cases = json.loads((pb.REF / "cases_paint.json").read_text())
    allres = {}
    for case in cases:
        if want and case["name"] not in want:
            continue
        if not (out / (case["name"] + "_stitches.json")).exists():
            continue
        r = analyse(case, out)
        allres[case["name"]] = r
        print("\n=== %s  %s" % (out.name, case["name"]))
        for k, v in r.items():
            if k not in ("passes_list", "case"):
                print("  %-28s %s" % (k, v))
        print("  %-3s %-8s %-18s %4s %6s %8s %5s %9s %10s %8s %8s %8s" % ("n", "rgb", "name", "L", "blocks", "stitches", "tiny", "laid_mm2", "on_top_mm2", "thin_mm", "stray_mm", "open_mm"))
        for p in r["passes_list"]:
            print("  %-3d %-8s %-18s %4.0f %6d %8d %5d %9.0f %10.0f %8.0f %8.0f %8.0f" % (
                p["n"], p["rgb"], p["name"][:18], p["L"], p["blocks"], p["stitches"], p["tiny"], p["laid_mm2"], p["on_top_mm2"],
                p["thin_mm"], p["stray_mm"], p["open_mm"]))
    dest = Path(__file__).resolve().parent / ("inspect_%s.json" % out.name)
    old = json.loads(dest.read_text()) if dest.exists() else {}
    old.update(allres)
    dest.write_text(json.dumps(old, indent=1))


if __name__ == "__main__":
    main()
