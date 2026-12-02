#!/usr/bin/env python3
"""Checker's own runner for the Studio engine (digitize.py is loaded unchanged; variants are patched in memory).

    nice -n 10 .venv/bin/python diag/h2h/vcritic/run_studio.py --variant ground0 --only tiger

Variants (comma separated):
  shipped     no change (must reproduce out/h2h/ours)
  ground0     digitize(ground=False)            the engine's own switch
  nobase      digitize(base_fill=False)         the engine's own switch
  merge35     detect_palette merge distance 35 instead of 30 (RGB)
  pagefirst   the fringe-colour test is done with the page (border-connected border colour) left out
  phase       tatami needle offset steps a quarter per pass (0, 1/4, 1/2, 3/4)
  par         return pass keeps its inner needle points on the half-spacing line (parallel to the rows)
Extra case fields can be overridden with --width / --height / --image (for the size and low-resolution checks).
Output: out/h2h/x-vcritic/<tag>/<case>_*.  Nothing else is written.
"""
import argparse
import json
import math
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
sys.path.insert(0, str(ROOT))
import common
import bench
import numpy as np
from scipy import ndimage as ndi


def patch(eng, variants):
    kw = {}
    if "ground0" in variants:
        kw["ground"] = False
    if "nobase" in variants:
        kw["base_fill"] = False
    if "merge35" in variants:
        orig = eng.detect_palette
        eng.detect_palette = lambda rgb, flat, max_colors=12, merge_dist=30: orig(rgb, flat, max_colors, 35)
    if "pagefirst" in variants:
        orig_merge = eng.merge_fringe_colours

        def separate_colours(rgb, alpha):
            lo = ndi.minimum_filter(rgb, size=(3, 3, 1)).astype(np.int16)
            hi = ndi.maximum_filter(rgb, size=(3, 3, 1)).astype(np.int16)
            flat = (hi - lo).max(axis=2) <= 18
            pal = eng.detect_palette(rgb, flat)
            d = np.stack([np.linalg.norm(rgb.astype(np.float32) - c.astype(np.float32), axis=2) for c in pal], axis=2)
            lab = d.argmin(axis=2)
            sure = flat | (d.min(axis=2) < 30)
            idx = ndi.distance_transform_edt(~sure, return_distances=False, return_indices=True)
            lab = lab[idx[0], idx[1]]
            # checker's change: find the page first and keep it out of the fringe test
            bg = alpha < 0.5
            border = np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])
            vals, counts = np.unique(border, return_counts=True)
            page = None
            if counts.max() > 0.6 * border.size:
                page = vals[counts.argmax()]
                cc, _ = ndi.label(lab == page)
                edge = np.unique(np.concatenate([cc[0], cc[-1], cc[:, 0], cc[:, -1]]))
                bg |= np.isin(cc, edge[edge > 0])
            r = max(2, int(round(0.008 * max(lab.shape))))
            count = [((lab == k) & ~bg).sum() for k in range(len(pal))]
            remap = list(range(len(pal)))
            for k in sorted(range(len(pal)), key=lambda i: count[i]):
                if count[k] == 0 or ndi.binary_erosion((lab == k) & ~bg, iterations=r).sum() > 0.12 * count[k]:
                    continue
                others = [j for j in range(len(pal)) if j != k and remap[j] == j and count[j] > count[k]]
                if others:
                    j = min(others, key=lambda i: np.linalg.norm(pal[k] - pal[i]))
                    if np.linalg.norm(pal[k] - pal[j]) < 110:
                        remap[k] = j
            for k in range(len(pal)):
                while remap[remap[k]] != remap[k]:
                    remap[k] = remap[remap[k]]
            print("   pagefirst: page label", page, "palette", [tuple(int(v) for v in c) for c in pal], "remap", remap, flush=True)
            lab2 = np.array(remap)[lab]
            keep = [k for k in range(len(pal)) if remap[k] == k and ((lab2 == k).sum() > 0)]
            index = {k: i for i, k in enumerate(keep)}
            lut = np.array([index.get(remap[k], 0) for k in range(len(pal))])
            out = lut[lab]
            out = out.copy()
            out[bg] = eng.BG
            return out, pal[keep]
        eng.separate_colours = separate_colours
    if "phase" in variants or "par" in variants:
        quarter, par = "phase" in variants, "par" in variants

        def section_points(sec, L, from_top, from_left):
            rows = sec if from_top else sec[::-1]
            margin = 0.8

            def between(a, b, n, flat_y=None):
                (xa, ya), (xb, yb) = a, b
                lo, hi = min(xa, xb) + margin, max(xa, xb) - margin
                phase = (((n % 4) / 4.0) if quarter else (0.0, 0.5, 0.25, 0.75)[n % 4]) * L
                xs, x = [], math.ceil((lo - phase) / L) * L + phase
                while x < hi:
                    xs.append(x)
                    x += L
                if xb < xa:
                    xs.reverse()
                if flat_y is not None:
                    return [(x, flat_y) for x in xs]
                return [(x, ya + (yb - ya) * (x - xa) / (xb - xa)) for x in xs]

            pts = []
            for i, (k, y, x0, x1) in enumerate(rows):
                a, b = ((x0, y), (x1, y)) if from_left else ((x1, y), (x0, y))
                if not pts:
                    pts.append(a)
                pts += between(a, b, 2 * k) + [b]
                if i + 1 < len(rows):
                    k2, y2, x02, x12 = rows[i + 1]
                    a2 = (x02, y2) if from_left else (x12, y2)
                    n = 2 * min(k, k2) + 1 if quarter else 2 * k + 1
                    pts += between(b, a2, n, (y + y2) / 2 if par else None) + [a2]
                elif len(rows) > 1:
                    a2 = (a[0], y + (y - rows[i - 1][1]) / 2)
                    pts += between(b, a2, 2 * k + 1) + [a2]
            return pts
        eng.section_points = section_points
    return kw


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", default="shipped")
    ap.add_argument("--only", default="")
    ap.add_argument("--tag", default="")
    ap.add_argument("--width", type=float)
    ap.add_argument("--height", type=float)
    ap.add_argument("--image")
    ap.add_argument("--name")
    a = ap.parse_args()
    variants = set(a.variant.split(","))
    out = ROOT / "out" / "h2h" / "x-vcritic" / (a.tag or a.variant.replace(",", "+"))
    out.mkdir(parents=True, exist_ok=True)
    eng = bench.load_module(ROOT / "digitize.py", "digitize")
    kw = patch(eng, variants)
    for case in common.cases(a.only, "ours"):
        name = a.name or case["name"]
        t0 = time.time()
        try:
            args = dict(case["ours"])
            for k in ("width_mm", "height_mm"):
                if case.get(k):
                    args[k] = case[k]
            if a.width or a.height:
                args.pop("width_mm", None), args.pop("height_mm", None)
                if a.width:
                    args["width_mm"] = a.width
                if a.height:
                    args["height_mm"] = a.height
            args.update(kw)
            img = a.image or str(common.image_path(case))
            eng.digitize(img, str(out / name), **args)
            secs = round(time.time() - t0, 1)
            st = bench.dst_stats(out / (name + ".dst"))
            sheet = json.loads((out / (name + "_worksheet.json")).read_text())
            plan = json.loads((out / (name + "_stitches.json")).read_text())
            threads = len({tuple(c["rgb"]) for c in plan["colours"] if c["blocks"]})
            tiny = sum(1 for c in plan["colours"] for b in c["blocks"] if len(b) <= 12)
            meta = dict(seconds=secs, stats=st, warnings=sheet.get("warnings", []), notes=sheet.get("notes", []), args={k: v for k, v in args.items()})
            print("%-12s %-22s %6d stitches %4d trims %2d colour changes %2d threads %3d tiny  short %.2f%%  longest %.1f  %sx%s mm  %5.1fs" % (
                name, a.variant, st["stitches"], st["trims"], st["colour_changes"], threads, tiny, st["short_stitch_pct"],
                st["longest_stitch_mm"], st["width_mm"], st["height_mm"], secs), flush=True)
        except BaseException as e:
            traceback.print_exc()
            meta = dict(error="%s: %s" % (type(e).__name__, e), seconds=round(time.time() - t0, 1))
            print("%-12s ERROR %s: %s" % (name, type(e).__name__, e), flush=True)
        (out / (name + "_meta.json")).write_text(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main()
