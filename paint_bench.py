#!/usr/bin/env python3
"""Benchmark for COMPLEX artwork (painterly, textured, many colours).

    python paint_bench.py --engine engines/<name> --out out/paint/<name> [--only muuu_127]

bench.py scores a stitch plan against a clean reference vector, which is right for flat logos. For
complex artwork the engine's own simplification is the thing under test, so here the stitch plan
is scored against the ORIGINAL IMAGE, with code that is independent of the engine:

  * the target is the original artwork scaled to the ordered size (frozen copy, SHA-256 checked);
  * the stitch-out is simulated here (which thread ends up on top at every point, in the colour
    the stitch plan names for that thread) and laid over the artwork by matching silhouettes;
  * colour is compared at viewing distance (both pictures blurred by 0.35 mm) as CIE Lab distance;
  * the artwork's own colours come from a frozen clustering of the artwork (bench_ref), so every
    engine is asked the same question: is each colour of the drawing still there?
  * production numbers are read from the exported DST and the stitch plan.

Cases are in bench_ref/cases_paint.json. Per case it writes <case>_paint_sheet.png (artwork, stitch
render, top-thread colours, colour-error map), close-ups <case>__<crop>.png (artwork on top,
stitch-out below) and one metrics.json for the run.

Reading the numbers (nothing here has been sewn; all of it is simulation):
  colour_err      mean Lab distance to the artwork inside the design. Under 10 reads as the same picture.
  wrong_pct       share of the design more than 20 Lab units off (a visibly different colour).
  main_lost       how many of the artwork's main colours (2 % of the design or more) come out wrong.
  accent_kept_pct share of the small strong colours (leaves, tongues...) that keep their colour.
  ssim            structure kept at viewing distance, 1.0 = identical (shapes and shading).
  bare_pct        design left without thread.     spill_pct  thread more than 0.3 mm outside the design.
  threads         thread colours used (a 12-needle machine takes 12).
  trims, tiny_blocks (12 stitches or fewer), stitches, stitches_over_7mm: production cost.
"""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as ndi
from skimage.metrics import structural_similarity

import bench

ROOT = Path(__file__).resolve().parent
REF = ROOT / "bench_ref"
PPM = 16                      # scoring resolution, pixels per mm
FABRIC = (221, 221, 221)      # garment colour behind the design in every picture
PAD = 4.0                     # mm of fabric round the design in the scoring frame
VIEW = 0.35                   # mm, blur that stands for viewing distance and thread fuzz
WRONG, LOST = 20.0, 25.0      # Lab distance: a visibly different colour / a colour that is gone


def to_lab(rgb):
    lab = cv2.cvtColor(np.clip(rgb, 0, 255).astype(np.uint8), cv2.COLOR_RGB2LAB).astype(np.float32)
    lab[..., 0] *= 100.0 / 255.0
    lab[..., 1:] -= 128.0
    return lab


def target(case):
    """The artwork at the ordered size on fabric: (rgb, design mask), both in the scoring frame."""
    im = Image.open(ROOT / case.get("reference", case["image"])).convert("RGBA")
    a = np.asarray(im).astype(np.float32)
    if a[..., 3].min() > 250:                       # no transparency: the background is the border colour where it touches the border
        border = np.concatenate([a[0, :, :3], a[-1, :, :3], a[:, 0, :3], a[:, -1, :3]])
        colour = np.median(border, axis=0)
        if (np.linalg.norm(border - colour, axis=1) < 30).mean() > 0.6:
            near, _ = ndi.label(np.linalg.norm(a[..., :3] - colour, axis=2) < 30)
            edge = np.unique(np.concatenate([near[0], near[-1], near[:, 0], near[:, -1]]))
            a[..., 3] = np.where(np.isin(near, edge[edge > 0]), 0.0, 255.0)
    alpha = a[..., 3] / 255.0
    ys, xs = np.nonzero(alpha >= 0.5)
    x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    w_mm, h_mm = case["args"].get("width_mm"), case["args"].get("height_mm")
    mm = min(w_mm / (x1 - x0), h_mm / (y1 - y0)) if (w_mm and h_mm) else (w_mm / (x1 - x0) if w_mm else h_mm / (y1 - y0))
    W, H = int(round((x1 - x0) * mm * PPM)), int(round((y1 - y0) * mm * PPM))
    crop = a[y0:y1, x0:x1]
    prem = np.dstack([crop[..., :3] * crop[..., 3:] / 255.0, crop[..., 3:]])       # premultiplied: no colour bleeds out of clear pixels
    small = cv2.resize(prem, (W, H), interpolation=cv2.INTER_AREA)
    al = small[..., 3:] / 255.0
    rgb = small[..., :3] + np.array(FABRIC, np.float32) * (1 - al)                  # over fabric
    pad = int(PAD * PPM)
    out = np.empty((H + 2 * pad, W + 2 * pad, 3), np.float32)
    out[:] = FABRIC
    out[pad:pad + H, pad:pad + W] = rgb
    design = np.zeros(out.shape[:2], bool)
    design[pad:pad + H, pad:pad + W] = al[..., 0] >= 0.5
    return np.clip(out, 0, 255).astype(np.uint8), design


def paint(shape, seq, shift, thickness=2):
    """Index of the pass whose thread is on top at every point (-1 = bare): each pass drawn thin,
    then the gaps between neighbouring rows closed, as bench.simulate does."""
    top = np.full(shape, -1, np.int32)
    r = int(0.2 * PPM)
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    for i, c in enumerate(seq):
        layer = np.zeros(shape, np.uint8)
        for b in c["blocks"]:
            if len(b) > 1:
                cv2.polylines(layer, [np.round((np.array(b) + shift) * PPM).astype(np.int32)], False, 1, thickness=thickness)
        top[cv2.morphologyEx(layer, cv2.MORPH_CLOSE, ker) > 0] = i
    return top


def register(design, seq):
    """Shift (mm) that lays the stitch plan over the artwork: start from matching the two bounding
    boxes, then slide for the best overlap of thread and design (the engine may trim or grow edges)."""
    pts = np.vstack([np.array(b) for c in seq for b in c["blocks"] if len(b) > 1])
    ys, xs = np.nonzero(design)
    shift = np.array([(xs.min() + xs.max()) / 2 / PPM - (pts[:, 0].min() + pts[:, 0].max()) / 2,
                      (ys.min() + ys.max()) / 2 / PPM - (pts[:, 1].min() + pts[:, 1].max()) / 2])
    for step, reach in ((4, 12), (1, 5)):                                # px: +-3 mm coarse, then +-0.3 mm fine
        cov = paint(design.shape, seq, shift) >= 0
        d, c = design[::step, ::step], cov[::step, ::step]
        best, arg = -1.0, (0, 0)
        for dy in range(-reach, reach + 1):
            for dx in range(-reach, reach + 1):
                s = np.roll(np.roll(c, dy, axis=0), dx, axis=1)
                iou = (s & d).sum() / max(1, (s | d).sum())
                if iou > best:
                    best, arg = iou, (dx, dy)
        shift = shift + np.array(arg) * step / PPM
    return shift, best


def art_colours(case, rgb, design):
    """The artwork's own colours: a clustering of the artwork, frozen in bench_ref on first use."""
    frozen = case.get("frozen", True)               # False: an order scored on the fly (the app), nothing stored
    f = REF / (case["name"] + "_artcolours.json")
    if frozen and f.exists():
        return np.array(json.loads(f.read_text())["lab"], np.float32)
    cv2.setRNGSeed(7)
    px = to_lab(cv2.GaussianBlur(rgb, (0, 0), 0.15 * PPM))[design][::7]
    _, _, cen = cv2.kmeans(px, min(24, len(px)), None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 60, 0.2), 5, cv2.KMEANS_PP_CENTERS)
    if frozen:
        f.write_text(json.dumps(dict(lab=[[round(float(v), 2) for v in c] for c in cen])))
    return cen


def score(case, out):
    rgb, design = target(case)
    data = json.loads((out / (case["name"] + "_stitches.json")).read_text())
    seq = [c for c in data["colours"] if c["blocks"]]
    shift, iou = register(design, seq)
    top = paint(design.shape, seq, shift)
    threads = np.array([c["rgb"] for c in seq], np.uint8)
    sim = np.empty(rgb.shape, np.uint8)
    sim[:] = FABRIC
    sim[top >= 0] = threads[top[top >= 0]]
    cover = top >= 0
    s = VIEW * PPM
    lt, ls = to_lab(cv2.GaussianBlur(rgb, (0, 0), s)), to_lab(cv2.GaussianBlur(sim, (0, 0), s))
    dE = np.linalg.norm(lt - ls, axis=2)
    n = float(design.sum())
    edge = ndi.distance_transform_edt(~design) / PPM
    m = dict(colour_err=round(float(dE[design].mean()), 2), wrong_pct=round(100 * float((dE[design] > WRONG).mean()), 2),
             badly_wrong_pct=round(100 * float((dE[design] > 2 * WRONG).mean()), 2),
             bare_pct=round(100 * float((design & ~cover).sum() / n), 2),
             spill_pct=round(100 * float((cover & (edge > 0.3)).sum() / n), 2), overlap_iou=round(float(iou), 3))
    # is each colour of the drawing still there?
    cen = art_colours(case, rgb, design)
    sharp = to_lab(cv2.GaussianBlur(rgb, (0, 0), 0.15 * PPM))
    lab_of = np.argmin(((sharp[design][:, None, :] - cen[None]) ** 2).sum(axis=2), axis=1)
    share = np.bincount(lab_of, minlength=len(cen)) / len(lab_of)
    err = np.array([dE[design][lab_of == k].mean() if (lab_of == k).any() else 0.0 for k in range(len(cen))])
    chroma = np.hypot(cen[:, 1], cen[:, 2])
    main = share >= 0.02
    accent = (share >= 0.0015) & (share < 0.02) & (chroma >= 20)
    hexs = ["#%02x%02x%02x" % tuple(int(v) for v in cv2.cvtColor(np.array([[[c[0] * 2.55, c[1] + 128, c[2] + 128]]], np.float32).astype(np.uint8),
                                                                    cv2.COLOR_LAB2RGB)[0, 0]) for c in cen]
    m["main_colours"], m["main_lost"] = int(main.sum()), int((main & (err > LOST)).sum())
    m["main_lost_list"] = [dict(colour=hexs[k], share_pct=round(100 * float(share[k]), 1), err=round(float(err[k]), 1))
                           for k in np.argsort(-share) if main[k] and err[k] > LOST]
    acc_px = np.isin(lab_of, np.nonzero(accent)[0])
    m["accent_colours"] = int(accent.sum())
    m["accent_kept_pct"] = round(100 * float((dE[design][acc_px] <= LOST).mean()), 1) if acc_px.any() else 100.0
    m["accent_list"] = [dict(colour=hexs[k], share_pct=round(100 * float(share[k]), 2), err=round(float(err[k]), 1))
                        for k in np.argsort(-share) if accent[k]]
    ys, xs = np.nonzero(design)
    box = (slice(ys.min(), ys.max() + 1), slice(xs.min(), xs.max() + 1))
    Lt, Ls = cv2.GaussianBlur(rgb, (0, 0), 0.2 * PPM), cv2.GaussianBlur(sim, (0, 0), 0.2 * PPM)
    _, smap = structural_similarity(to_lab(Lt)[..., 0][box], to_lab(Ls)[..., 0][box], data_range=100.0, full=True,
                                    gaussian_weights=True, sigma=0.5 * PPM, use_sample_covariance=False)
    m["ssim"] = round(float(smap[design[box]].mean()), 3)
    # production
    m.update(bench.dst_stats(out / (case["name"] + ".dst")))
    sizes = [len(b) for c in seq for b in c["blocks"]]
    m.update(threads=len({tuple(c["rgb"]) for c in seq}), passes=len(seq), blocks=len(sizes),
             tiny_blocks=int(sum(1 for v in sizes if v <= 12)))
    m.update(bench.density(design.shape, seq, shift, PPM, design))
    # pictures
    pv = bench.render(design.shape, seq, shift, PPM)
    heat = np.clip(dE / 50.0, 0, 1)
    hm = (np.stack([255 * np.ones_like(heat), 255 * (1 - heat), 255 * (1 - heat)], axis=2) * 0.85 + 0.15 * rgb).astype(np.uint8)
    hm[~design & ~cover] = 245
    h, w = design.shape
    k = pv.width / w
    tiles = [Image.fromarray(rgb).resize(pv.size, Image.LANCZOS), pv, Image.fromarray(sim).resize(pv.size, Image.NEAREST),
             Image.fromarray(hm).resize(pv.size, Image.LANCZOS)]
    labels = ["Original artwork", "Stitch render", "Top thread colours (simulation)", "Colour error: white = same, red = 50 or more"]
    sheet = Image.new("RGB", (4 * pv.width + 50, pv.height + 44), "white")
    dr = ImageDraw.Draw(sheet)
    for i, (im, label) in enumerate(zip(tiles, labels)):
        sheet.paste(im, (10 + i * (pv.width + 10), 36))
        dr.text((14 + i * (pv.width + 10), 6), label, fill="black", font=ImageFont.load_default(size=22))
    sheet.resize((sheet.width // 2, sheet.height // 2), Image.LANCZOS).save(out / (case["name"] + "_paint_sheet.png"))
    pv.save(out / (case["name"] + "_paint_render.png"))
    bx0, by0, bx1, by1 = xs.min() * k, ys.min() * k, xs.max() * k, ys.max() * k
    for cname, (fx0, fy0, fx1, fy1) in case.get("crops", {}).items():
        bb = (int(bx0 + fx0 * (bx1 - bx0)), int(by0 + fy0 * (by1 - by0)), int(bx0 + fx1 * (bx1 - bx0)), int(by0 + fy1 * (by1 - by0)))
        a, b = tiles[0].crop(bb), pv.crop(bb)
        z = max(1, round(1100 / max(a.width, 1)))
        a, b = a.resize((a.width * z, a.height * z), Image.LANCZOS), b.resize((b.width * z, b.height * z), Image.LANCZOS)
        pair = Image.new("RGB", (a.width, a.height * 2 + 8), "white")
        pair.paste(a, (0, 0)); pair.paste(b, (0, a.height + 8))
        pair.save(out / ("%s__%s.png" % (case["name"], cname)))          # artwork on top, stitch-out below
    return m


COLS = ["colour_err", "wrong_pct", "main_lost", "accent_kept_pct", "ssim", "bare_pct", "spill_pct", "threads", "colour_changes",
        "stitches", "trims", "tiny_blocks", "stitches_over_7mm", "overbuilt_pct", "seconds"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    engine, out = Path(a.engine).resolve(), Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(engine))
    eng = bench.load_module(engine / "digitize.py", "digitize")
    only = {x for x in a.only.split(",") if x}
    results = {}
    for case in json.loads((REF / "cases_paint.json").read_text()):
        if only and case["name"] not in only:
            continue
        got = hashlib.sha256((ROOT / case["image"]).read_bytes()).hexdigest()
        if case.get("image_sha256") and got != case["image_sha256"]:
            results[case["name"]] = dict(error="input file changed: %s" % case["image"])
            continue
        t0 = time.time()
        try:
            eng.digitize(str(ROOT / case["image"]), str(out / case["name"]), **case["args"])
            secs = round(time.time() - t0, 1)
            m = score(case, out)
            m["seconds"] = secs                     # the engine's own time, without the scoring
        except BaseException as e:                  # an engine that crashes scores as a failure, not a stop
            m = dict(error="%s: %s" % (type(e).__name__, e), seconds=round(time.time() - t0, 1))
        results[case["name"]] = m
    (out / "metrics.json").write_text(json.dumps(results, indent=2))
    print("%-12s" % "case" + "".join("%-10s" % c[:9] for c in COLS))
    for name, m in results.items():
        if "error" in m:
            print("%-12sERROR %s" % (name, m["error"]))
            continue
        print("%-12s" % name + "".join("%-10s" % m.get(c, "") for c in COLS))
        for row in m["main_lost_list"]:
            print("    main colour lost: %s  %.1f %% of the design, error %.1f" % (row["colour"], row["share_pct"], row["err"]))
        print("    accents: " + ", ".join("%s %.2f%% err %.0f" % (r["colour"], r["share_pct"], r["err"]) for r in m["accent_list"]))
    print("\ncolumns:", ", ".join(COLS))


if __name__ == "__main__":
    main()
