"""bshapes scratch: run Digitizer with trial changes to its FRONT END, patched in memory only.

    <ED python> diag/h2h/bshapes/run_variant.py --variant fixA --cases saints,tiger,bull

The real package is imported read-only; the trial versions below replace module attributes for this process.
Results go to out/h2h/x-bshapes/<variant>/ in the same neutral form h2h/run_theirs.py writes.

Trial switches (a variant is a set of them):
  core_blend   _is_blend drops a colour only when it has no solid core (under 10 % of its area deeper than 0.5 mm)
  thin_shade   a colour with no solid core at all that is a near shade (dE < 40) of a bigger kept colour is merged into it
  dot_small    classify: a "small dot" must be small (longest side of its box <= 2.5 mm)
  sat_keep     satinize never throws a shape away (a ragged thin fill with no wide core is kept as it was)
  halo_bg      drop_halos: the background-coloured area is not a neighbour a shape can be a halo of
  run06        RUN_MAX_WIDTH 1.0 -> 0.6 (strokes 0.6-1.0 mm become satin, widened by pull compensation)
  crumbs       islands under 0.3 mm2 are always merged into their surroundings; 'busy' counts only islands of 0.3-2 mm2
  true_size    traced outlines moved out by half a working pixel (0.05 mm): undo the contour-through-pixel-centres shrink
  lab_true     pixels of a dropped colour go to the nearest kept colour in real CIE Lab units (not OpenCV's stretched 8-bit Lab)
  page_shade   a solid colour that is a near shade of the page colour stays a thread colour (cream on white)
  vote08       majority vote on the label map with sigma 0.8 px instead of 1.6
  push_small   open satin ends stop 0.15 mm short of the art instead of 0.4 mm (stitch setting, tried for small lettering only)
"""
import argparse
import json
import math
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bfront as bf  # noqa: E402  (puts h2h/ and the Digitizer folder on the path, read-only)

import cv2  # noqa: E402
import numpy as np  # noqa: E402
from shapely.ops import unary_union  # noqa: E402

import run_theirs  # noqa: E402  (h2h/run_theirs.py: the app's own analyse -> project -> build)
from digitizer import pipeline, prep, shapes, threads  # noqa: E402

VARIANTS = {
    "base": [],
    "fixA": ["core_blend", "thin_shade"],
    "fixB": ["core_blend", "thin_shade", "dot_small", "sat_keep", "halo_bg"],
    "fixC": ["core_blend", "thin_shade", "dot_small", "sat_keep", "halo_bg", "run06"],
    "fixD": ["core_blend", "thin_shade", "dot_small", "sat_keep", "halo_bg", "run06", "crumbs"],
    "only_blend": ["core_blend"],
    "only_run06": ["dot_small", "sat_keep", "run06"],
    "only_shapes": ["dot_small", "sat_keep", "halo_bg"],
    "only_crumbs": ["crumbs"],
    "only_size": ["true_size"],
    "fixE": ["core_blend", "thin_shade", "dot_small", "sat_keep", "halo_bg", "run06", "true_size", "push_small"],
    "only_lab": ["lab_true"],
    "only_page": ["page_shade"],
    "only_vote": ["vote08"],
    "fixF": ["core_blend", "thin_shade", "dot_small", "sat_keep", "halo_bg", "run06", "true_size"],
}
STATE = {"background": None, "log": []}
from digitizer import stitches as _st  # noqa: E402
_BUILD = _st.Settings.build.__func__
ORIG_MAJ = prep.majority_filter
ORIG = dict(quantize=prep.quantize, classify=shapes.classify, satinize=shapes.satinize, drop_halos=shapes.drop_halos,
            absorb=prep.absorb_islands, trace=shapes.trace, run_max=shapes.RUN_MAX_WIDTH)


def core_share(mask, depth_px):
    if not mask.any():
        return 0.0, 0.0
    dt = cv2.distanceTransform(mask.astype(np.uint8), cv2.DIST_L2, 5)
    return float((dt > depth_px).sum()) / float(mask.sum()), float(mask.sum()) / 100.0


def make_is_blend(core_blend, thin_shade, depth_mm=0.5, min_core=0.10, shade_de=40.0, merge_de=22.0):
    """The trial colour test. A candidate's own area = the pixels that are nearest to it, or to a smaller
    candidate that would be merged into it, among ALL k-means candidates (so the answer does not depend on which
    colours happen to have been kept already)."""
    memo = {}

    def own_area(i, centres, ctx):
        key = id(ctx["lab"])
        if memo.get("key") != key:
            memo.clear()
            memo["key"] = key
            L = prep.nearest_centre(ctx["lab"], centres)
            L[ctx["transparent"]] = -1
            memo["L"] = L
            memo["shades"] = []
        order = list(np.argsort(-ctx["share"]))
        later = order[order.index(i):]
        group = [j for j in later if np.linalg.norm(centres[j] - centres[i]) < merge_de]
        return np.isin(memo["L"], group)

    def test(i, centres, kept, ctx):
        kc = [centres[j] for j in kept]
        bl = bf.blend_info(centres[i], kc)
        near = min((float(np.linalg.norm(centres[i] - c)), j) for c, j in zip(kc, kept)) if kept else (1e9, None)
        mask = own_area(i, centres, ctx)
        if thin_shade:
            for c0, target in memo["shades"]:          # a near-duplicate of a shade that was just merged away goes with it
                if np.linalg.norm(centres[i] - c0) < merge_de:
                    return "near-duplicate of a merged thin shade"
        if not bl and not (thin_shade and near[0] < shade_de):
            return None
        cs, area = core_share(mask, depth_mm * 10)
        if bl:
            if core_blend and cs >= min_core:
                STATE["log"].append("kept %s although it lies between two colours: %.0f%% of its %.0f mm2 is solid (deeper than %.1f mm)" % (
                    bf.hexof(bf.lab2rgb(centres[i])), 100 * cs, area, depth_mm))
            else:
                return bl
        if thin_shade and near[0] < shade_de and cs < 0.02:
            STATE["log"].append("merged %s into its near shade %s (dE %.0f): only thin bands, %.1f%% solid of %.0f mm2" % (
                bf.hexof(bf.lab2rgb(centres[i])), bf.hexof(bf.lab2rgb(centres[near[1]])), near[0], 100 * cs, area))
            memo["shades"].append((centres[i].copy(), near[1]))
            return "thin shade of %s" % bf.hexof(bf.lab2rgb(centres[near[1]]))
        return None
    return test


def true_lab_assign(lab, centres_k):
    """Nearest colour in real CIE Lab units (OpenCV's 8-bit Lab stretches lightness 2.55 times)."""
    sc = np.array([100.0 / 255.0, 1.0, 1.0], np.float32)
    return prep.nearest_centre(lab * sc, centres_k * sc)


def page_shade(i, centres, kept, share, hit):
    """A solid, sizeable colour that is only a near shade of the PAGE colour (the largest one) stays a thread colour:
    cream fur on a white page is thread, the page is not."""
    d, j = hit
    keep = j == kept[0] and d > 6.0 and share[i] > 0.03
    if keep:
        STATE["log"].append("kept %s as its own colour (dE %.0f from the page colour %s, %.0f%% of the flat pixels)" % (
            bf.hexof(bf.lab2rgb(centres[i])), d, bf.hexof(bf.lab2rgb(centres[j])), 100 * share[i]))
    return keep


def quantize_v(switches):
    blend = make_is_blend("core_blend" in switches, "thin_shade" in switches) if ("core_blend" in switches or "thin_shade" in switches) else None

    def quantize(rgb, transparent, max_colors=8, merge_de=22.0, min_share=0.0015):
        log = {}
        labels, palette, background = bf.quantize_traced(rgb, transparent, max_colors, merge_de, min_share, is_blend=blend, log=log,
                                                         keep_shade=page_shade if "page_shade" in switches else None,
                                                         assign=true_lab_assign if "lab_true" in switches else None)
        STATE["background"] = background
        STATE["decisions"] = log["decisions"]
        return labels, palette, background
    return quantize


def classify_v(regions, dot_max=2.5):
    for r in regions:
        r.width = shapes.max_width(r.poly)
        rect = r.poly.minimum_rotated_rectangle
        xs, ys = rect.exterior.coords.xy
        sides = sorted(math.dist((xs[i], ys[i]), (xs[i + 1], ys[i + 1])) for i in range(2))
        dot = sides[1] < 2.5 * max(sides[0], 0.1) and sides[1] <= dot_max          # CHANGED: a dot is small
        if r.width < shapes.RUN_MAX_WIDTH and dot and r.width >= 0.6:
            r.kind = "fill"
            r.notes.append("small dot")
        elif r.width < shapes.RUN_MAX_WIDTH:
            r.kind = "run"
            r.notes.append(f"only {r.width:.1f}mm wide - sewn as running stitch")
        elif r.width <= shapes.SATIN_MAX_WIDTH:
            r.kind = "satin"
            r.angle = shapes.long_axis_angle(r.poly) + 90.0
        else:
            r.kind = "fill"
    return regions


def satinize_v(regions):
    """shapes.satinize, except that a shape it cannot cut up is kept instead of vanishing."""
    out = ORIG["satinize"](regions)
    by = {}
    for r in out:
        by.setdefault(r.color, []).append(r.poly)
    un = {c: unary_union(ps) for c, ps in by.items()}
    back = 0
    for r in regions:
        cov = un[r.color].intersection(r.poly).area / r.poly.area if r.color in un else 0.0
        if cov < 0.5:
            out.append(r)
            back += 1
    if back:
        STATE["log"].append("satinize would have thrown away %d shape(s): kept" % back)
    return out


def drop_halos_v(regions):
    bg = STATE["background"]
    keep, removed = [], 0
    for r in regions:
        if r.poly.area < 4.0 and r.width < 1.2:
            hug = r.poly.buffer(0.35)
            touching = sum(hug.intersection(o.poly).area for o in regions if o is not r and o.color != r.color
                           and o.color != bg and o.poly.area > 4 * r.poly.area)      # CHANGED: fabric-coloured areas don't count
            if touching > 0.5 * r.poly.area:
                removed += 1
                continue
        keep.append(r)
    return keep, removed


def absorb_v(labels, n, min_mm2=2.0, busy_at=300, keep=None, crumb_mm2=0.3):
    """prep.absorb_islands in two steps: crumbs always go; the 'busy' test looks only at islands a needle could sew."""
    px = prep.PX_PER_MM ** 2
    small, crumbs = [], []
    for c in range(n):
        if c == keep:
            continue
        k, comp, stats, _ = cv2.connectedComponentsWithStats((labels == c).astype(np.uint8), connectivity=4)
        for j in range(1, k):
            a = stats[j, cv2.CC_STAT_AREA]
            if a < crumb_mm2 * px:
                crumbs.append((c, j, stats[j], comp))
            elif a < min_mm2 * px:
                small.append((c, j, stats[j], comp))
    todo = crumbs + (small if len(small) >= busy_at else [])
    out = labels.copy()
    H, W = labels.shape
    merged = 0
    for c, j, (x, y, w, h, area), comp in sorted(todo, key=lambda s: s[2][cv2.CC_STAT_AREA]):
        x0, y0, x1, y1 = max(0, x - 2), max(0, y - 2), min(W, x + w + 2), min(H, y + h + 2)
        mask = comp[y0:y1, x0:x1] == j
        ring = cv2.dilate(mask.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool) & ~mask
        around = out[y0:y1, x0:x1][ring]
        around = around[(around >= 0) & (around != c)]
        if around.size:
            out[y0:y1, x0:x1][mask] = np.bincount(around).argmax()
            merged += 1
    STATE["log"].append("islands: %d crumbs under %.1f mm2 merged; %d islands of %.1f-%.1f mm2 -> %s" % (
        len(crumbs), crumb_mm2, len(small), crumb_mm2, min_mm2, "busy: merged too" if len(small) >= busy_at else "kept (not a busy picture)"))
    return out, (merged if len(small) >= busy_at else 0)


def trace_v(labels, n_colors, background, smooth_mm=0.2, src_px_mm=0.1):
    regions, dropped = ORIG["trace"](labels, n_colors, background, smooth_mm, src_px_mm)
    for r in regions:
        g = shapes.grow(r.poly, 0.5 / prep.PX_PER_MM)
        g = max(shapes._polys(g), key=lambda p: p.area, default=r.poly)
        r.poly = g
    return regions, dropped


def apply(switches):
    prep.quantize = quantize_v(switches) if any(k in switches for k in ("core_blend", "thin_shade", "halo_bg", "page_shade", "lab_true")) else ORIG["quantize"]
    if "vote08" in switches:           # majority vote with half the reach (sigma 1.6 px -> 0.8 px)
        prep.majority_filter = lambda labels, n, sigma=1.6: ORIG_MAJ(labels, n, 0.8)
    else:
        prep.majority_filter = ORIG_MAJ
    shapes.classify = classify_v if "dot_small" in switches else ORIG["classify"]
    shapes.satinize = satinize_v if "sat_keep" in switches else ORIG["satinize"]
    shapes.drop_halos = drop_halos_v if "halo_bg" in switches else ORIG["drop_halos"]
    shapes.RUN_MAX_WIDTH = 0.6 if "run06" in switches else ORIG["run_max"]
    prep.absorb_islands = absorb_v if "crumbs" in switches else ORIG["absorb"]
    shapes.trace = trace_v if "true_size" in switches else ORIG["trace"]
    if "push_small" in switches:      # open satin ends: 0.4 mm short of the art -> 0.15 mm (trial for small lettering)
        def build(cls, fabric=None, cap=False):
            st = _BUILD(cls, fabric, cap)
            st.push_comp = 0.15
            return st
        _st.Settings.build = classmethod(build)
    else:
        _st.Settings.build = classmethod(_BUILD)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", required=True)
    ap.add_argument("--cases", required=True)
    ap.add_argument("--switches", default="", help="comma list, instead of a named variant's set")
    a = ap.parse_args()
    switches = [s for s in a.switches.split(",") if s] or VARIANTS[a.variant]
    apply(switches)
    out = bf.OUT / a.variant
    out.mkdir(parents=True, exist_ok=True)
    charts = threads.Charts(bf.OUT / "thread-charts")
    for name in a.cases.split(","):
        case = bf.case_by_name(name)
        STATE["log"] = []
        t0 = time.time()
        m = run_theirs.run(case, out, charts)
        st = m["stats"]
        print("%-12s [%s] %6d stitches %4d trims %2d colours %5.1fs kinds %s" % (name, a.variant, st["stitches"], st["trims"], st["colors"], time.time() - t0,
              {k: v["objects"] for k, v in m["kinds"].items()}), flush=True)
        print("             palette %s -> threads %s" % (m["palette"], m["threads"]))
        for line in STATE["log"]:
            print("             ", line)
        (out / (name + "_switches.json")).write_text(json.dumps(dict(switches=switches, log=STATE["log"])))


if __name__ == "__main__":
    main()
