#!/usr/bin/env python3
"""One neutral ruler for both engines: score each stitch plan against the customer's ORIGINAL artwork.

    .venv/bin/python h2h/score.py [--only tiger,fqs] [--sides ours,theirs]

Reads out/h2h/<side>/<case>_stitches.json (+ .dst) written by run_ours.py / run_theirs.py and writes
out/h2h/metrics.json, out/h2h/frames/<case>.json (the common picture frame both renders use) and
out/h2h/frames/<case>_art.png. Nothing in here comes from either engine: the artwork is the reference.

How a plan is laid over the artwork: scaled and shifted for the best overlap (each engine handles the
ordered size and pull allowance a little differently, so a small scale difference is fitted, not punished).

Numbers (all simulation - nothing here has been sewn):
  edge_scatter_mm   how unevenly the stitched edges follow the artwork's edges (robust spread of the signed
                    distance between every stitched colour edge and the same edge in the artwork; a constant
                    pull allowance does NOT count, wobble and steps do). Lower = cleaner edges.
  edge_p95_mm       95 % of the stitched edge lies within this distance of where it should be (after the
                    constant offset is taken out).
  edge_offset_mm    the constant part: positive = stitched shapes are fatter than drawn (pull allowance).
  edge_wobble_mm    how far the stitched colour edges wander from their own smooth outline: mean distance between
                    each visible thread shape's edge and the same shape smoothed by 0.25 mm (pinholes under 0.5 mm2
                    filled first, hairline shapes left out). Saw-teeth and frayed row ends, whatever the artwork
                    looks like. Lower = cleaner.  edge_wobble_p95_mm: the worst 5 % of the edge is further than this.
  edge_rough2_pct   the same idea as extra edge length (%), on the same cleaned shapes.
  pinholes_per_cm2  specks of bare fabric (0.03 to 0.5 mm2) inside the stitched area, per cm2 of stitching.
                    Smaller gaps are below what this simulation can tell from thread loft.
  edge_rough_pct    COARSE, kept for reference only: extra edge length that disappears when the raw visible shapes are
                    smoothed by 0.25 mm. It also counts pinholes and hairline slivers of an under colour, so one thin
                    sliver can dominate it. Prefer edge_wobble_mm.
  edge_extra_pct    stitched edges with no artwork edge within 1 mm (invented or badly misplaced shapes).
  edge_lost_pct     artwork edges with no stitched edge of that colour within 1 mm (detail that is gone).
  bare_pct          drawn (non-background) artwork left without thread.
  spill_pct         thread more than 0.3 mm outside the artwork's silhouette, as % of the drawn area.
  colour_err        mean CIE Lab distance to the artwork at viewing distance, in the thread colours delivered.
  colour_err_art    the same with each thread shown in the artwork colour it stands for (takes thread-chart
                    snapping out of the comparison).
  wrong_pct         share of the design more than 20 Lab units off.      ssim  structure kept, 1 = identical.
                    (wrong_pct_art / ssim_art: the same in the artwork colour each thread stands for)
  satin_pct         share of stitches that lie in satin columns (zig-zag runs); the rest is fill and running.
  trims_per_1000, tiny_blocks (runs of 12 stitches or fewer), short_stitch_pct (< 0.5 mm), longest_stitch_mm,
  overbuilt_pct (cells with more than 16 mm of thread per mm2), stitches, trims, colour_changes, seconds.
"""
import argparse
import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps
from scipy import ndimage as ndi
from skimage.metrics import structural_similarity

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common

sys.path.insert(0, str(common.ROOT))
import bench

PPM = 16
PAD = 4.0
VIEW = 0.35
FABRIC = (221, 221, 221)
MATCH = 1.0          # mm: an edge further than this from its partner is "extra" / "lost", not wobble


def to_lab(rgb):
    lab = cv2.cvtColor(np.clip(rgb, 0, 255).astype(np.uint8), cv2.COLOR_RGB2LAB).astype(np.float32)
    lab[..., 0] *= 100.0 / 255.0
    lab[..., 1:] -= 128.0
    return lab


def target(case):
    """The artwork at the ordered size in the scoring frame.
    Returns rgb, ink (drawn pixels), foot (silhouette: ink plus enclosed background), fabric colour."""
    im = ImageOps.exif_transpose(Image.open(common.image_path(case))).convert("RGBA")
    a = np.asarray(im).astype(np.float32)
    opaque = a[..., 3].min() > 250
    if opaque:
        border = np.concatenate([a[0, :, :3], a[-1, :, :3], a[:, 0, :3], a[:, -1, :3]])
        bg = np.median(border, axis=0)
        like = np.abs(a[..., :3] - bg).max(axis=2) <= 40
        lab, _ = ndi.label(like)
        edge = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
        outside = np.isin(lab, edge[edge > 0])
        ink, foot, fabric = ~like, ~outside, bg
    else:
        alpha = a[..., 3] / 255.0
        ink = foot = alpha >= 0.5
        fabric = np.array(FABRIC, np.float32)
        a[..., :3] = a[..., :3] * alpha[..., None] + fabric * (1 - alpha[..., None])
    ys, xs = np.nonzero(ink)
    x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    w_mm, h_mm = case.get("width_mm"), case.get("height_mm")
    mm = min(w_mm / (x1 - x0), h_mm / (y1 - y0)) if (w_mm and h_mm) else (w_mm / (x1 - x0) if w_mm else h_mm / (y1 - y0))
    W, H = int(round((x1 - x0) * mm * PPM)), int(round((y1 - y0) * mm * PPM))
    pad = int(PAD * PPM)

    def fit(arr, fill):
        small = cv2.resize(arr[y0:y1, x0:x1].astype(np.float32), (W, H), interpolation=cv2.INTER_AREA)
        out = np.empty((H + 2 * pad, W + 2 * pad) + small.shape[2:], np.float32)
        out[:] = fill
        out[pad:pad + H, pad:pad + W] = small
        return out
    rgb = np.clip(fit(a[..., :3], fabric), 0, 255).astype(np.uint8)
    return rgb, fit(ink, 0) >= 0.5, fit(foot, 0) >= 0.5, tuple(int(round(v)) for v in fabric)


def paint(shape, seq, scale, shift):
    """Index of the pass whose thread is on top at every point (-1 = bare)."""
    top = np.full(shape, -1, np.int32)
    r = int(0.2 * PPM)
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    for i, c in enumerate(seq):
        layer = np.zeros(shape, np.uint8)
        for b in c["blocks"]:
            if len(b) > 1:
                cv2.polylines(layer, [np.round((np.array(b) * scale + shift) * PPM).astype(np.int32)], False, 1, thickness=2)
        top[cv2.morphologyEx(layer, cv2.MORPH_CLOSE, ker) > 0] = i
    return top


def register(ink, foot, seq):
    """Scale and shift (mm) that lay the stitch plan over the artwork."""
    pts = np.vstack([np.array(b) for c in seq for b in c["blocks"] if len(b) > 1])
    ys, xs = np.nonzero(ink)
    acx, acy = (xs.min() + xs.max()) / 2 / PPM, (ys.min() + ys.max()) / 2 / PPM
    pcx, pcy = (pts[:, 0].min() + pts[:, 0].max()) / 2, (pts[:, 1].min() + pts[:, 1].max()) / 2
    step = 4
    d_ink, d_foot = ink[::step, ::step], foot[::step, ::step]

    def iou(scale, shift, reach):
        cov = (paint(ink.shape, seq, scale, shift) >= 0)[::step, ::step]
        best, arg = -1.0, (0, 0)
        for dy in range(-reach, reach + 1):
            for dx in range(-reach, reach + 1):
                s = np.roll(np.roll(cov, dy, axis=0), dx, axis=1)
                v = max((s & d_ink).sum() / max(1, (s | d_ink).sum()), (s & d_foot).sum() / max(1, (s | d_foot).sum()))
                if v > best:
                    best, arg = v, (dx, dy)
        return best, shift + np.array(arg) * step / PPM
    best = (-1.0, 1.0, None)
    for scale in np.arange(0.955, 1.0451, 0.005):
        shift = np.array([acx - pcx * scale, acy - pcy * scale])
        v, sh = iou(scale, shift, 8)
        if v > best[0] + 1e-4:
            best = (v, float(scale), sh)
    v, scale, shift = best
    # fine shift at full resolution, +-0.25 mm
    cov = paint(ink.shape, seq, scale, shift) >= 0
    fb, fa = -1.0, (0, 0)
    for dy in range(-4, 5):
        for dx in range(-4, 5):
            s = np.roll(np.roll(cov, dy, axis=0), dx, axis=1)
            val = max((s & ink).sum() / max(1, (s | ink).sum()), (s & foot).sum() / max(1, (s | foot).sum()))
            if val > fb:
                fb, fa = val, (dx, dy)
    return scale, shift + np.array(fa) / PPM, fb


def smooth_labels(score_maps, sigma):
    best = np.full(score_maps[0].shape, -1.0, np.float32)
    out = np.zeros(score_maps[0].shape, np.int32)
    for i, m in enumerate(score_maps):
        s = cv2.GaussianBlur(m.astype(np.float32), (0, 0), sigma)
        better = s > best
        best[better], out[better] = s[better], i
    return out


def perimeter(mask):
    cs, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    return float(sum(cv2.arcLength(c, True) for c in cs))


def edges(rgb, foot, fabric, seq, top):
    """Signed distance between every stitched colour edge and the same edge in the artwork."""
    cols = []                                           # distinct thread colours, in the artwork's own colour where known
    key_of = {}
    for i, c in enumerate(seq):
        k = tuple(c["rgb"])
        if k not in key_of:
            key_of[k] = len(cols)
            cols.append(c.get("art_rgb", c["rgb"]))
    pass_label = np.array([key_of[tuple(c["rgb"])] for c in seq])
    T = np.where(top >= 0, pass_label[np.clip(top, 0, None)], -1)
    lab = to_lab(cv2.GaussianBlur(rgb, (0, 0), 0.1 * PPM))
    pal = to_lab(np.array([cols + [list(fabric)]], np.uint8))[0]
    # a thread in the fabric's own colour (white on a white sheet) cannot be told from bare fabric in the
    # artwork: such threads are left out of the edge comparison instead of being guessed at
    fabric_like = [k for k in range(len(cols)) if np.linalg.norm(pal[k] - pal[-1]) < 10]
    near = ((lab[:, :, None, :] - pal[None, None]) ** 2).sum(axis=3).argmin(axis=2)
    for k in fabric_like:
        near[near == k] = len(cols)
        T = np.where(T == k, -1, T)
    ideal = smooth_labels([near == k for k in range(len(pal))], 0.15 * PPM)
    ideal[ideal == len(cols)] = -1
    ideal[~foot] = -1
    ker3 = np.ones((3, 3), np.uint8)
    r = max(1, int(round(0.25 * PPM)))
    disk = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    s_all, extra, lost, n_ideal, rough_a, rough_b = [], 0, 0, 0, 0.0, 0.0
    for k in range(len(cols)):
        I, M = ideal == k, T == k
        if I.sum() < PPM * PPM or M.sum() < PPM * PPM:
            continue
        phi = (ndi.distance_transform_edt(~I) - ndi.distance_transform_edt(I)) / PPM          # + outside the drawn shape
        mb = M & ~cv2.erode(M.astype(np.uint8), ker3).astype(bool)
        s = phi[mb]
        ok = np.abs(s) <= MATCH
        s_all.append(s[ok])
        extra += int((~ok).sum())
        ib = I & ~cv2.erode(I.astype(np.uint8), ker3).astype(bool)
        to_m = ndi.distance_transform_edt(~mb) / PPM
        lost += int((to_m[ib] > MATCH).sum())
        n_ideal += int(ib.sum())
        sm = cv2.morphologyEx(cv2.morphologyEx(M.astype(np.uint8), cv2.MORPH_CLOSE, disk), cv2.MORPH_OPEN, disk)
        rough_a += perimeter(M)
        rough_b += perimeter(sm)
    w = wobble(T, len(cols), T >= 0)
    if not s_all:
        return w, ideal, T
    s = np.concatenate(s_all)
    med = float(np.median(s))
    dev = np.abs(s - med)
    out = dict(edge_offset_mm=round(med, 3), edge_scatter_mm=round(1.4826 * float(np.median(dev)), 3),
               edge_p95_mm=round(float(np.percentile(dev, 95)), 3),
               edge_within_02_pct=round(100 * float((dev <= 0.2).mean()), 1),
               edge_extra_pct=round(100 * extra / max(1, extra + len(s)), 2),
               edge_lost_pct=round(100 * lost / max(1, n_ideal), 2),
               edge_rough_pct=round(100 * (rough_a / max(1.0, rough_b) - 1), 2))
    out.update(w)
    return out, ideal, T


def wobble(T, n_labels, cover):
    """How far the stitched colour edges wander from their own smoothed outline (see the docstring)."""
    r = max(1, int(round(0.25 * PPM)))
    disk = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    r2 = max(1, int(round(0.5 * PPM)))
    disk2 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r2 + 1, 2 * r2 + 1))
    ker3 = np.ones((3, 3), np.uint8)
    small = int(0.5 * PPM * PPM)

    def small_parts(mask):
        """Connected parts of mask under 0.5 mm2 that do not touch the picture border."""
        lab, _ = ndi.label(mask)
        size = np.bincount(lab.ravel())
        pick = size < small
        pick[0] = False
        pick[np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))] = False
        return pick[lab], int(pick.sum())
    d_all, pa, pb = [], 0.0, 0.0
    for k in range(n_labels):
        M = T == k
        if M.sum() < PPM * PPM:
            continue
        holes, _ = small_parts(~M)
        M1 = M | holes
        specks, _ = small_parts(M1)
        M1 = M1 & ~specks
        sm = cv2.morphologyEx(cv2.morphologyEx(M1.astype(np.uint8), cv2.MORPH_CLOSE, disk), cv2.MORPH_OPEN, disk).astype(bool)
        if not sm.any():
            continue
        sb = sm & ~cv2.erode(sm.astype(np.uint8), ker3).astype(bool)
        to_sb = ndi.distance_transform_edt(~sb) / PPM
        mb = M1 & ~cv2.erode(M1.astype(np.uint8), ker3).astype(bool)
        d = to_sb[mb]
        d_all.append(d[d <= 0.5])                       # edges of hairline shapes (gone after smoothing) are left out
        M2 = M1 & (cv2.dilate(sm.astype(np.uint8), disk2) > 0)
        pa += perimeter(M2)
        pb += perimeter(sm)
    if not d_all:
        return {}
    d = np.concatenate(d_all)
    lab, _ = ndi.label(~cover)                          # bare specks big enough to see: 0.03 to 0.5 mm2
    size = np.bincount(lab.ravel())[1:]
    n_holes = int(((size >= 0.03 * PPM * PPM) & (size < small)).sum())
    return dict(edge_wobble_mm=round(float(d.mean()), 3), edge_wobble_p95_mm=round(float(np.percentile(d, 95)), 3),
                edge_rough2_pct=round(100 * (pa / max(1.0, pb) - 1), 2),
                pinholes_per_cm2=round(n_holes / max(1e-6, float(cover.sum()) / PPM / PPM / 100.0), 2))


def satin_share(seq):
    """Share of stitches inside zig-zag (satin) runs: four or more direction reversals in a row."""
    n_all = n_sat = 0
    for c in seq:
        for b in c["blocks"]:
            a = np.array(b, float)
            if len(a) < 3:
                n_all += max(0, len(a) - 1)
                continue
            v = np.diff(a, axis=0)
            L = np.hypot(v[:, 0], v[:, 1])
            n_all += len(L)
            cosang = (v[:-1] * v[1:]).sum(axis=1) / np.maximum(L[:-1] * L[1:], 1e-9)
            rev = (cosang < -0.80) & (L[:-1] >= 0.8) & (L[1:] >= 0.8)
            run = 0
            for flag in list(rev) + [False]:
                if flag:
                    run += 1
                else:
                    if run >= 4:
                        n_sat += run + 1
                    run = 0
    return 100.0 * n_sat / max(1, n_all)


def score(case, side, reuse=None):
    d = common.OUT / side
    f = d / (case["name"] + "_stitches.json")
    if not f.exists():
        meta = d / (case["name"] + "_meta.json")
        return dict(error=json.loads(meta.read_text()).get("error", "no result") if meta.exists() else "not run"), None
    rgb, ink, foot, fabric = target(case)
    seq = [c for c in json.loads(f.read_text())["colours"] if c["blocks"]]
    if reuse:
        scale, shift, iou = reuse["scale"], np.array(reuse["shift"]), reuse.get("iou", 0.0)
    else:
        scale, shift, iou = register(ink, foot, seq)
    top = paint(ink.shape, seq, scale, shift)
    cover = top >= 0
    n = float(ink.sum())
    out_d = ndi.distance_transform_edt(~foot) / PPM
    m = dict(fit_scale=round(scale, 3), overlap_iou=round(float(iou), 3),
             bare_pct=round(100 * float((ink & ~cover).sum()) / n, 2),
             spill_pct=round(100 * float((cover & (out_d > 0.3)).sum()) / n, 2))
    enclosed = foot & ~ink
    if enclosed.sum() > 0.01 * n:
        m["enclosed_bg_stitched_pct"] = round(100 * float((enclosed & cover).sum()) / float(enclosed.sum()), 1)
    s = VIEW * PPM
    lt = to_lab(cv2.GaussianBlur(rgb, (0, 0), s))
    region = foot | cover
    for key, field in (("colour_err", "rgb"), ("colour_err_art", "art_rgb")):
        sim = np.empty(rgb.shape, np.uint8)
        sim[:] = fabric
        th = np.array([c.get(field, c["rgb"]) for c in seq], np.uint8)
        sim[cover] = th[top[cover]]
        dE = np.linalg.norm(lt - to_lab(cv2.GaussianBlur(sim, (0, 0), s)), axis=2)
        m[key] = round(float(dE[region].mean()), 2)
        m["wrong_pct" if field == "rgb" else "wrong_pct_art"] = round(100 * float((dE[region] > 20).mean()), 2)
        ys, xs = np.nonzero(foot)
        box = (slice(ys.min(), ys.max() + 1), slice(xs.min(), xs.max() + 1))
        Lt, Ls = cv2.GaussianBlur(rgb, (0, 0), 0.2 * PPM), cv2.GaussianBlur(sim, (0, 0), 0.2 * PPM)
        _, smap = structural_similarity(to_lab(Lt)[..., 0][box], to_lab(Ls)[..., 0][box], data_range=100.0, full=True,
                                        gaussian_weights=True, sigma=0.5 * PPM, use_sample_covariance=False)
        m["ssim" if field == "rgb" else "ssim_art"] = round(float(smap[foot[box]].mean()), 3)
    e, ideal, T = edges(rgb, foot, fabric, seq, top)
    m.update(e)
    m.update(bench.dst_stats(d / (case["name"] + ".dst")))
    sizes = [len(b) for c in seq for b in c["blocks"]]
    m.update(threads=len({tuple(c["rgb"]) for c in seq}), blocks=len(sizes), tiny_blocks=int(sum(1 for v in sizes if v <= 12)),
             trims_per_1000=round(1000.0 * m["trims"] / max(1, m["stitches"]), 1), satin_pct=round(satin_share(seq), 1))
    scaled = [dict(c, blocks=[(np.array(b) * scale).tolist() for b in c["blocks"]]) for c in seq]
    m.update({k: v for k, v in bench.density(ink.shape, scaled, shift, PPM, ink).items() if k in ("overbuilt_pct", "thin_pct", "thread_mm_per_mm2_median")})
    meta = d / (case["name"] + "_meta.json")
    if meta.exists():
        m["seconds"] = json.loads(meta.read_text()).get("seconds")
    frame = dict(scale=scale, shift=[float(shift[0]), float(shift[1])], iou=float(iou))
    return m, frame


COLS = ["edge_scatter_mm", "edge_p95_mm", "edge_wobble_mm", "edge_rough2_pct", "pinholes_per_cm2", "edge_offset_mm", "edge_extra_pct", "edge_lost_pct", "bare_pct", "spill_pct",
        "colour_err", "colour_err_art", "wrong_pct_art", "ssim_art", "satin_pct", "stitches", "trims", "trims_per_1000", "colour_changes",
        "tiny_blocks", "short_stitch_pct", "longest_stitch_mm", "overbuilt_pct", "seconds"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--sides", default="ours,theirs")
    ap.add_argument("--reuse", action="store_true", help="keep the scale and shift already stored in out/h2h/frames (fast re-score)")
    a = ap.parse_args()
    frames = common.OUT / "frames"
    frames.mkdir(parents=True, exist_ok=True)
    mfile = common.OUT / "metrics.json"
    results = json.loads(mfile.read_text()) if mfile.exists() else {}
    for case in common.cases(a.only):
        rgb, ink, foot, fabric = target(case)
        Image.fromarray(rgb).save(frames / (case["name"] + "_art.png"))
        ys, xs = np.nonzero(ink)
        fr = dict(ppm=PPM, shape=list(ink.shape), fabric=list(fabric), crops=case.get("crops", {}),
                  ink_box_mm=[xs.min() / PPM, ys.min() / PPM, (xs.max() + 1) / PPM, (ys.max() + 1) / PPM], sides={})
        old = frames / (case["name"] + ".json")
        if old.exists():
            fr["sides"] = json.loads(old.read_text()).get("sides", {})
        for side in a.sides.split(","):
            if case.get("only") and case["only"] != side:
                continue
            try:
                m, frame = score(case, side, fr["sides"].get(side) if a.reuse else None)
            except BaseException as e:
                import traceback
                traceback.print_exc()
                m, frame = dict(error="scoring failed: %s: %s" % (type(e).__name__, e)), None
            results.setdefault(case["name"], {})[side] = m
            if frame:
                fr["sides"][side] = frame
            print("%-12s %-7s %s" % (case["name"], side, m.get("error") or "  ".join("%s=%s" % (c[:14], m.get(c)) for c in COLS[:9])), flush=True)
        old.write_text(json.dumps(fr, indent=1))
        mfile.write_text(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()
