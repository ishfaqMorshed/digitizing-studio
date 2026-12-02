#!/usr/bin/env python3
"""Quality benchmark for the digitizing engine.

    python bench.py --engine engines/baseline --out out/bench/baseline [--only saints,bull]

Runs every case in bench_ref/cases.json through the engine in --engine (a folder holding
digitize.py), then scores the result with code that is INDEPENDENT of the engine under test:

  * the target artwork is a frozen reference vector per case (bench_ref/<case>_vector.svg),
    rasterised by the frozen reference reader (bench_ref/digitize.py);
  * the stitch-out is simulated here (which thread ends up on top at every point);
  * stitch statistics are read back from the exported DST file.

So an engine cannot improve its score by changing its own report code. Per case it writes
<case>_bench_preview.png, <case>_bench_match.png, zoomed crops <case>__<crop>.png, and one
metrics.json for the run. Lower is better for every column except the two match columns.
"""
import argparse
import importlib.util
import json
import math
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import pyembroidery as pe
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
REF = ROOT / "bench_ref"
TOL = 0.3            # mm; edge differences inside this are treated as pull allowance


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def nearest(pal, rgb):
    return min(range(len(pal)), key=lambda i: sum((a - b) ** 2 for a, b in zip(pal[i], rgb)))


def simulate(shape, seq, shift, pal, ppm):
    """Top-thread map: draw each pass thin, then close the gaps between neighbouring rows."""
    top = np.full(shape, -1, np.int32)
    r = int(0.2 * ppm)
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    for c in seq:
        layer = np.zeros(shape, np.uint8)
        for b in c["blocks"]:
            pts = np.round((np.array(b) + shift) * ppm).astype(np.int32)
            cv2.polylines(layer, [pts], False, 1, thickness=2)
        top[cv2.morphologyEx(layer, cv2.MORPH_CLOSE, ker) > 0] = nearest(pal, c["rgb"])
    return top


def render(shape, seq, shift, ppm, scale=14, ss=2):
    """Realistic preview in the reference frame (same canvas for every engine, so crops line up)."""
    s = scale * ss
    W, H = int(shape[1] / ppm * s), int(shape[0] / ppm * s)
    img = Image.new("RGB", (W, H), (221, 221, 221))
    d = ImageDraw.Draw(img)
    w_out, w_in = max(2, round(0.44 * s)), max(1, round(0.26 * s))
    for c in seq:
        rgb = c["rgb"]
        dark, light = tuple(int(v * 0.80) for v in rgb), tuple(min(255, int(v * 0.97 + 8)) for v in rgb)
        for b in c["blocks"]:
            pts = [((x + shift[0]) * s, (y + shift[1]) * s) for x, y in b]
            for p, q in zip(pts, pts[1:]):
                d.line([p, q], fill=dark, width=w_out)
                d.line([p, q], fill=light, width=w_in)
    return img.resize((W // ss, H // ss), Image.LANCZOS)


def density(shape, seq, shift, ppm, design):
    """Thread length and needle points per 1 mm cell, inside the design."""
    hh, ww = int(math.ceil(shape[0] / ppm)), int(math.ceil(shape[1] / ppm))
    thread = np.zeros((hh, ww)); needle = np.zeros((hh, ww))
    for c in seq:
        for b in c["blocks"]:
            a = np.array(b) + shift
            np.add.at(needle, (np.clip(a[:, 1].astype(int), 0, hh - 1), np.clip(a[:, 0].astype(int), 0, ww - 1)), 1)
            seg = np.diff(a, axis=0)
            L = np.hypot(seg[:, 0], seg[:, 1])
            for i in np.nonzero(L > 0)[0]:
                n = max(1, int(L[i] / 0.25))
                t = (np.arange(n) + 0.5) / n
                px = a[i, 0] + seg[i, 0] * t; py = a[i, 1] + seg[i, 1] * t
                np.add.at(thread, (np.clip(py.astype(int), 0, hh - 1), np.clip(px.astype(int), 0, ww - 1)), L[i] / n)
    inside = cv2.resize(design.astype(np.float32), (ww, hh), interpolation=cv2.INTER_AREA) > 0.5
    t, n = thread[inside], needle[inside]
    return dict(thread_mm_per_mm2_median=round(float(np.median(t)), 1), thread_mm_per_mm2_p99=round(float(np.percentile(t, 99)), 1),
                overbuilt_pct=round(100 * float((t > 16).mean()), 2), thin_pct=round(100 * float((t < 2.5).mean()), 2),
                needle_per_mm2_p99=round(float(np.percentile(n, 99)), 1), needle_hot_pct=round(100 * float((n > 10).mean()), 2))


def dst_stats(path):
    p = pe.read(str(path))
    cmd = [s[2] & pe.COMMAND_MASK for s in p.stitches]
    steps, prev = [], None
    for x, y, c in p.stitches:
        if c & pe.COMMAND_MASK == pe.STITCH:
            if prev is not None:
                steps.append(math.hypot(x - prev[0], y - prev[1]) / 10)
            prev = (x, y)
        else:
            prev = None
    steps = np.array(steps) if steps else np.array([0.0])
    b = p.bounds()
    return dict(stitches=cmd.count(pe.STITCH), trims=cmd.count(pe.TRIM), colour_changes=cmd.count(pe.COLOR_CHANGE),
                width_mm=round((b[2] - b[0]) / 10, 1), height_mm=round((b[3] - b[1]) / 10, 1),
                longest_stitch_mm=round(float(steps.max()), 1), stitches_over_7mm=int((steps > 7).sum()),
                short_stitch_pct=round(100 * float((steps < 0.5).mean()), 2))


def score(case, out, ref):
    ppm = ref.PPM
    vec = REF / (case.get("vector", case["name"]) + "_vector.svg")
    lab, pal, _ = ref.read_svg(vec, case.get("width_mm"), case.get("height_mm"), set())
    data = json.loads((out / (case["name"] + "_stitches.json")).read_text())
    seq = data["colours"]
    shift = np.array([lab.shape[1] / ppm / 2 - data["centre"][0], lab.shape[0] / ppm / 2 - data["centre"][1]])
    top = simulate(lab.shape, seq, shift, pal, ppm)
    design = lab != -1
    wrong, spill, bare = design & (top != lab), ~design & (top != -1), design & (top == -1)
    edges = np.zeros(lab.shape, bool)
    edges[:, 1:] |= lab[:, 1:] != lab[:, :-1]
    edges[1:] |= lab[1:] != lab[:-1]
    from scipy import ndimage as ndi
    depth = ndi.distance_transform_edt(~edges) / ppm
    n = float(design.sum())
    off = wrong | spill
    m = dict(exact_match_pct=round(100 * (1 - wrong.sum() / n), 2),
             match_within_tol_pct=round(100 * (1 - (wrong & (depth > TOL)).sum() / n), 2),
             wrong_beyond_tol_pct=round(100 * (wrong & (depth > TOL)).sum() / n, 2),
             bare_fabric_pct=round(100 * bare.sum() / n, 2),
             spill_beyond_tol_pct=round(100 * (spill & (depth > TOL)).sum() / n, 2),
             mean_edge_shift_mm=round(float(off.sum() / max(edges.sum(), 1) / ppm), 3),
             worst_edge_dev_mm=round(float(np.percentile(depth[off], 99.5)), 2) if off.any() else 0.0,
             blocks=sum(len(c["blocks"]) for c in seq), passes=len(seq),
             threads=len({tuple(c["rgb"]) for c in seq}))
    m.update(dst_stats(out / (case["name"] + ".dst")))
    m.update(density(lab.shape, seq, shift, ppm, design))
    # pictures
    cols = np.array([(221, 221, 221)] + [tuple(c) for c in pal], np.uint8)
    art, sim = cols[lab + 1], cols[top + 1]
    diff = (0.35 * art + 0.65 * 255).astype(np.uint8)
    diff[off & (depth <= TOL)] = (255, 170, 0)
    diff[off & (depth > TOL)] = (230, 0, 160)
    diff[bare] = (0, 110, 255)
    h, w = lab.shape
    sheet = Image.new("RGB", (3 * w + 40, h + 44), "white")
    dr = ImageDraw.Draw(sheet)
    for i, (im, label) in enumerate(((art, "Reference artwork"), (sim, "Stitch simulation (top thread)"),
                                     (diff, "Orange: within %.1f mm. Magenta: beyond. Blue: bare fabric" % TOL))):
        sheet.paste(Image.fromarray(im), (10 + i * (w + 10), 36))
        dr.text((14 + i * (w + 10), 6), label, fill="black", font=ImageFont.load_default(size=22))
    sheet.resize((sheet.width // 2, sheet.height // 2), Image.LANCZOS).save(out / (case["name"] + "_bench_match.png"))
    pv = render(lab.shape, seq, shift, ppm)
    pv.save(out / (case["name"] + "_bench_preview.png"))
    ys, xs = np.where(design)
    k = pv.width / lab.shape[1]
    bx0, by0, bx1, by1 = xs.min() * k, ys.min() * k, xs.max() * k, ys.max() * k
    artim = Image.fromarray(art).resize(pv.size, Image.LANCZOS)
    for cname, (fx0, fy0, fx1, fy1) in case.get("crops", {}).items():
        box = (int(bx0 + fx0 * (bx1 - bx0)), int(by0 + fy0 * (by1 - by0)), int(bx0 + fx1 * (bx1 - bx0)), int(by0 + fy1 * (by1 - by0)))
        a, b = artim.crop(box), pv.crop(box)
        z = max(1, round(1100 / max(a.width, 1)))
        a, b = a.resize((a.width * z, a.height * z), Image.LANCZOS), b.resize((b.width * z, b.height * z), Image.LANCZOS)
        pair = Image.new("RGB", (a.width, a.height * 2 + 8), "white")
        pair.paste(a, (0, 0)); pair.paste(b, (0, a.height + 8))
        pair.save(out / ("%s__%s.png" % (case["name"], cname)))      # artwork on top, stitch-out below
    return m


COLS = ["match_within_tol_pct", "exact_match_pct", "wrong_beyond_tol_pct", "bare_fabric_pct", "mean_edge_shift_mm",
        "worst_edge_dev_mm", "stitches", "trims", "colour_changes", "blocks", "stitches_over_7mm", "short_stitch_pct",
        "overbuilt_pct", "thin_pct", "needle_hot_pct", "seconds"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", default=str(ROOT / "engines" / "baseline"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    engine, out = Path(a.engine).resolve(), Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    ref = load_module(REF / "digitize.py", "digitize_ref")
    sys.path.insert(0, str(engine))
    eng = load_module(engine / "digitize.py", "digitize")
    cases = json.loads((REF / "cases.json").read_text())
    only = {x for x in a.only.split(",") if x}
    results = {}
    for case in cases:
        if only and case["name"] not in only:
            continue
        t0 = time.time()
        try:
            eng.digitize(str(ROOT / case["image"]), str(out / case["name"]), **case["args"])
            m = score(case, out, ref)
        except BaseException as e:               # an engine that crashes scores as a failure, not a stop
            m = dict(error="%s: %s" % (type(e).__name__, e))
        m["seconds"] = round(time.time() - t0, 1)
        results[case["name"]] = m
    (out / "metrics.json").write_text(json.dumps(results, indent=2))
    print("%-12s" % "case" + "".join("%-9s" % c[:8] for c in COLS))
    for name, m in results.items():
        if "error" in m:
            print("%-12sERROR %s" % (name, m["error"]))
            continue
        print("%-12s" % name + "".join("%-9s" % m.get(c, "") for c in COLS))
    print("\ncolumns:", ", ".join(COLS))


if __name__ == "__main__":
    main()
