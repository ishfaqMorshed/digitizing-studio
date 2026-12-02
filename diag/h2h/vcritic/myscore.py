#!/usr/bin/env python3
"""Checker's own measurements on the stitch plans, using the lead's ruler functions (h2h/score.py is imported,
never run as a program, so out/h2h/metrics.json and the frames are NOT written).

    .venv/bin/python diag/h2h/vcritic/myscore.py rescore  <case> <side> [...]      current scorer on the stored frame
    .venv/bin/python diag/h2h/vcritic/myscore.py scale1   <case> <side>           same, with the fitted scale forced to 1.000
    .venv/bin/python diag/h2h/vcritic/myscore.py bycolour <case> <side>           lost / extra edges per thread colour
    .venv/bin/python diag/h2h/vcritic/myscore.py scatter  <case> [...]            edge scatter with the half-pixel step taken out
    .venv/bin/python diag/h2h/vcritic/myscore.py thick    <case> [...]            edge wobble with stitches drawn 0.125 / 0.25 / 0.4 mm wide

<side> is a folder under out/h2h (ours, theirs, x-vcritic/<tag>, ...). A side that has no stored frame is registered here.
"""
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
sys.path.insert(0, str(ROOT))
import common
import score as S

PPM = S.PPM


def case_of(name, base=None):
    c = [c for c in json.loads((ROOT / "h2h" / "cases.json").read_text()) if c["name"] == (base or name)][0]
    return c


def load(case, side, name=None):
    f = common.OUT / side / ((name or case["name"]) + "_stitches.json")
    return [c for c in json.loads(f.read_text())["colours"] if c["blocks"]]


def frame_of(case, side, seq, ink, foot, name=None):
    fr = json.loads((common.OUT / "frames" / (case["name"] + ".json")).read_text())
    ff = common.OUT / side / "frame_from.txt"                  # a plan derived from another side keeps that side's frame
    if ff.exists() and ff.read_text().strip() in fr["sides"]:
        s = fr["sides"][ff.read_text().strip()]
        return s["scale"], np.array(s["shift"]), s.get("iou", 0.0)
    if side in fr["sides"] and name in (None, case["name"]):
        s = fr["sides"][side]
        return s["scale"], np.array(s["shift"]), s.get("iou", 0.0)
    return S.register(ink, foot, seq)


def paint(shape, seq, scale, shift, thick_px=2):
    top = np.full(shape, -1, np.int32)
    r = int(0.2 * PPM)
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    for i, c in enumerate(seq):
        layer = np.zeros(shape, np.uint8)
        for b in c["blocks"]:
            if len(b) > 1:
                cv2.polylines(layer, [np.round((np.array(b) * scale + shift) * PPM).astype(np.int32)], False, 1, thickness=thick_px)
        top[cv2.morphologyEx(layer, cv2.MORPH_CLOSE, ker) > 0] = i
    return top


def labels(seq, top):
    cols, key_of = [], {}
    for c in seq:
        k = tuple(c["rgb"])
        if k not in key_of:
            key_of[k] = len(cols)
            cols.append(c.get("art_rgb", c["rgb"]))
    pass_label = np.array([key_of[tuple(c["rgb"])] for c in seq])
    T = np.where(top >= 0, pass_label[np.clip(top, 0, None)], -1)
    return cols, T


def ideal_of(rgb, foot, fabric, cols, T):
    lab = S.to_lab(cv2.GaussianBlur(rgb, (0, 0), 0.1 * PPM))
    pal = S.to_lab(np.array([cols + [list(fabric)]], np.uint8))[0]
    fabric_like = [k for k in range(len(cols)) if np.linalg.norm(pal[k] - pal[-1]) < 10]
    near = ((lab[:, :, None, :] - pal[None, None]) ** 2).sum(axis=3).argmin(axis=2)
    T = T.copy()
    for k in fabric_like:
        near[near == k] = len(cols)
        T = np.where(T == k, -1, T)
    ideal = S.smooth_labels([near == k for k in range(len(pal))], 0.15 * PPM)
    ideal[ideal == len(cols)] = -1
    ideal[~foot] = -1
    return ideal, T, fabric_like


def edge_numbers(ideal, T, ncol, half_step=False, per_colour=False, cols=None):
    ker3 = np.ones((3, 3), np.uint8)
    s_all, extra, lost, n_ideal, rows = [], 0, 0, 0, []
    for k in range(ncol):
        I, M = ideal == k, T == k
        if I.sum() < PPM * PPM or M.sum() < PPM * PPM:
            if per_colour:
                rows.append(dict(colour=cols[k], art_mm2=round(float(I.sum()) / PPM ** 2, 1), thread_mm2=round(float(M.sum()) / PPM ** 2, 1), skipped=True))
            continue
        phi = (ndi.distance_transform_edt(~I) - ndi.distance_transform_edt(I)) / PPM
        if half_step:
            phi = phi - np.sign(phi) * 0.5 / PPM
        mb = M & ~cv2.erode(M.astype(np.uint8), ker3).astype(bool)
        s = phi[mb]
        ok = np.abs(s) <= S.MATCH
        ib = I & ~cv2.erode(I.astype(np.uint8), ker3).astype(bool)
        to_m = ndi.distance_transform_edt(~mb) / PPM
        lk = int((to_m[ib] > S.MATCH).sum())
        s_all.append(s[ok])
        extra += int((~ok).sum())
        lost += lk
        n_ideal += int(ib.sum())
        if per_colour:
            rows.append(dict(colour=cols[k], art_mm2=round(float(I.sum()) / PPM ** 2, 1), thread_mm2=round(float(M.sum()) / PPM ** 2, 1),
                             art_edge_mm=round(float(ib.sum()) / PPM, 0), lost_mm=round(lk / PPM, 0), lost_pct=round(100.0 * lk / max(1, int(ib.sum())), 1),
                             extra_pct=round(100.0 * float((~ok).sum()) / max(1, len(s)), 1)))
    if not s_all:
        return dict(), rows
    s = np.concatenate(s_all)
    med = float(np.median(s))
    dev = np.abs(s - med)
    out = dict(edge_offset_mm=round(med, 3), edge_scatter_mm=round(1.4826 * float(np.median(dev)), 3), mean_abs_dev_mm=round(float(dev.mean()), 3),
               std_mm=round(float(s.std()), 3), edge_p95_mm=round(float(np.percentile(dev, 95)), 3),
               edge_extra_pct=round(100 * extra / max(1, extra + len(s)), 2), edge_lost_pct=round(100 * lost / max(1, n_ideal), 2))
    return out, rows


def fixed_scale_shift(ink, foot, seq, scale):
    pts = np.vstack([np.array(b) for c in seq for b in c["blocks"] if len(b) > 1])
    ys, xs = np.nonzero(ink)
    acx, acy = (xs.min() + xs.max()) / 2 / PPM, (ys.min() + ys.max()) / 2 / PPM
    pcx, pcy = (pts[:, 0].min() + pts[:, 0].max()) / 2, (pts[:, 1].min() + pts[:, 1].max()) / 2
    shift = np.array([acx - pcx * scale, acy - pcy * scale])
    cov = S.paint(ink.shape, seq, scale, shift) >= 0
    best, arg = -1.0, (0, 0)
    for dy in range(-20, 21, 2):
        for dx in range(-20, 21, 2):
            s = np.roll(np.roll(cov, dy, axis=0), dx, axis=1)
            v = max((s & ink).sum() / max(1, (s | ink).sum()), (s & foot).sum() / max(1, (s | foot).sum()))
            if v > best:
                best, arg = v, (dx, dy)
    return shift + np.array(arg) / PPM, best


def main():
    mode, args = sys.argv[1], sys.argv[2:]
    if mode == "rescore":
        case, sides = case_of(args[0]), args[1:]
        fr = json.loads((common.OUT / "frames" / (case["name"] + ".json")).read_text())
        old = json.loads((common.OUT / "metrics.json").read_text()).get(case["name"], {})
        for side in sides:
            m, _ = S.score(case, side, fr["sides"].get(side))
            keys = ("edge_scatter_mm", "edge_wobble_mm", "edge_rough_pct", "edge_rough2_pct", "pinholes_per_cm2", "edge_lost_pct", "bare_pct", "colour_err", "colour_err_art", "satin_pct", "stitches", "trims", "tiny_blocks", "short_stitch_pct", "overbuilt_pct")
            print(case["name"], side)
            for k in keys:
                o = old.get(side, {}).get(k)
                print("   %-18s now %-8s stored %-8s %s" % (k, m.get(k), o, "" if o is None or m.get(k) == o else "  <-- differs"))
    elif mode == "score":
        # score <case> <side> [<side> ...]: the lead's whole ruler on a result folder of mine (registered here, nothing stored)
        case = case_of(args[0])
        if "--width" in args:                                   # the same design ordered at another width
            j = args.index("--width")
            case = dict(case, width_mm=float(args[j + 1]), height_mm=None)
            args = args[:j] + args[j + 2:]
        keys = ("fit_scale", "overlap_iou", "threads", "stitches", "trims", "tiny_blocks", "short_stitch_pct", "satin_pct", "bare_pct", "edge_lost_pct", "edge_extra_pct",
                "edge_wobble_mm", "colour_err_art", "ssim_art", "overbuilt_pct", "longest_stitch_mm", "enclosed_bg_stitched_pct")
        fr = json.loads((common.OUT / "frames" / (case["name"] + ".json")).read_text())
        res = {}
        for side in args[1:]:
            m, _ = S.score(case, side, fr["sides"].get(side) if not side.startswith("x-vcritic") else None)
            res[side] = m
            print("%-10s %-24s %s" % (case["name"], side, "  ".join("%s=%s" % (k[:12], m.get(k)) for k in keys)), flush=True)
        (common.OUT / "x-vcritic" / ("score_%s_%s.json" % (case["name"], args[1].replace("/", "_")))).write_text(json.dumps(res, indent=1))
    elif mode == "scale1":
        case, side = case_of(args[0]), args[1]
        rgb, ink, foot, fabric = S.target(case)
        seq = load(case, side)
        sc, sh, _ = frame_of(case, side, seq, ink, foot)
        for label, scale, shift in (("as fitted (scale %.3f)" % sc, sc, sh),) + ((("forced scale 1.000", 1.0) + (fixed_scale_shift(ink, foot, seq, 1.0)[0],)),):
            top = S.paint(ink.shape, seq, scale, shift)
            cols, T = labels(seq, top)
            ideal, T2, _ = ideal_of(rgb, foot, fabric, cols, T)
            e, _ = edge_numbers(ideal, T2, len(cols))
            cover = top >= 0
            bare = 100 * float((ink & ~cover).sum()) / float(ink.sum())
            print("%-12s %-8s %-24s bare %.2f %%  %s" % (case["name"], side, label, bare, e))
    elif mode == "bycolour":
        case, side = case_of(args[0]), args[1]
        rgb, ink, foot, fabric = S.target(case)
        seq = load(case, side)
        sc, sh, _ = frame_of(case, side, seq, ink, foot)
        top = S.paint(ink.shape, seq, sc, sh)
        cols, T = labels(seq, top)
        ideal, T2, fl = ideal_of(rgb, foot, fabric, cols, T)
        e, rows = edge_numbers(ideal, T2, len(cols), per_colour=True, cols=cols)
        print(case["name"], side, e, " fabric-like threads left out:", [cols[k] for k in fl], "fabric", fabric)
        for r in rows:
            print("   ", r)
    elif mode == "scatter":
        print("%-12s %-7s %8s %8s | %8s %8s %8s" % ("design", "side", "scorer", "offset", "half-fix", "MAD", "std"))
        res = {}
        for name in args:
            case = case_of(name)
            rgb, ink, foot, fabric = S.target(case)
            for side in ("ours", "theirs"):
                seq = load(case, side)
                sc, sh, _ = frame_of(case, side, seq, ink, foot)
                top = S.paint(ink.shape, seq, sc, sh)
                cols, T = labels(seq, top)
                ideal, T2, _ = ideal_of(rgb, foot, fabric, cols, T)
                a, _ = edge_numbers(ideal, T2, len(cols))
                b, _ = edge_numbers(ideal, T2, len(cols), half_step=True)
                res.setdefault(name, {})[side] = dict(scorer=a, half=b)
                print("%-12s %-7s %8s %8s | %8s %8s %8s" % (name, side, a.get("edge_scatter_mm"), a.get("edge_offset_mm"), b.get("edge_scatter_mm"), b.get("mean_abs_dev_mm"), b.get("std_mm")), flush=True)
        (common.OUT / "x-vcritic" / "scatter_check.json").write_text(json.dumps(res, indent=1))
    elif mode == "thick":
        res = {}
        print("%-12s %-22s %s" % ("design", "side", "edge_wobble_mm / edge_rough2_pct with stitches drawn 0.125, 0.25, 0.375 mm wide"))
        i = 0
        sides = ["ours", "theirs"]
        if "--sides" in args:
            j = args.index("--sides")
            sides = args[j + 1].split(",")
            args = args[:j] + args[j + 2:]
        for name in args:
            case = case_of(name)
            rgb, ink, foot, fabric = S.target(case)
            for side in sides:
                if not (common.OUT / side / (name + "_stitches.json")).exists():
                    continue
                seq = load(case, side)
                sc, sh, _ = frame_of(case, side, seq, ink, foot)
                row = []
                for px in (2, 4, 6):
                    top = paint(ink.shape, seq, sc, sh, px)
                    cols, T = labels(seq, top)
                    w = S.wobble(T, len(cols), top >= 0)
                    row.append((w.get("edge_wobble_mm"), w.get("edge_rough2_pct")))
                res.setdefault(name, {})[side] = row
                print("%-12s %-22s %s" % (name, side, "   ".join("%s / %s" % r for r in row)), flush=True)
        (common.OUT / "x-vcritic" / "thick_check.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
