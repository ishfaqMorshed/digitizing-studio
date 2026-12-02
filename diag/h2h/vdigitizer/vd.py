#!/usr/bin/env python3
"""vdigitizer (checker): the Embroidery Digitizer run through the harness with my OWN run-time wrappers.

    PYTHONDONTWRITEBYTECODE=1 nice -n 10 <ED python> diag/h2h/vdigitizer/vd.py --variant NAME [--fixes a,b] [--cases x,y]

The Digitizer package is imported read-only; single functions are wrapped or replaced in this process only, nothing is
written in its folder. Results go to out/h2h/x-vdigitizer/<variant>/ in the harness's neutral form (written by
h2h/run_theirs.run): <case>_stitches.json, <case>.dst, <case>_meta.json, plus <case>_log.json (what my wrappers saw and
did) and <case>_shapes.json (the shapes before satinize, for the hand-over to Studio's stitch stage).

Every wrapper always OBSERVES (so the plain run is an instrumented baseline); a fix switch makes it also ACT:

  blend[=depth,share]   prep._is_blend: a colour lying between two kept colours is dropped only when it has no solid core
                        (default: under 10 % of its own area lies deeper than 0.5 mm)
  dot[=mm]              shapes.classify: a 'small dot' must be small (longest side of its box <= 2.5 mm), otherwise it is a line
  sliver                shapes.satinize: a shape it would throw away is kept as it was
  halo_bg               shapes.drop_halos: an area in the fabric colour is not a neighbour a shape can be a halo of
  halo_thin[=mm]        shapes.drop_halos: only shapes narrower than this (default 0.6 mm) can be halos
  run=mm                shapes.RUN_MAX_WIDTH (shipped 1.0): strokes down to this width are satin instead of a running stitch
  inner_thread          the app's own option inner_background = "thread"
  inner_colour[=dE]     shapes.keep_enclosed_background: an enclosed 'background' area whose artwork colour is more than dE
                        (default 6, real CIE Lab) from the page colour is thread
  inner_match[=dE]      the same, but only when most of the enclosed 'background' the shipped rule already sews has that same
                        off-page colour (within 3 Lab): cream teeth beside cream fur, not a tinted letter hole
  link[=mm]             stitches.fill_paths: a fill row starts on the needle point where the row before ended; the separate
                        link stitch stays only where it would be this long or longer (default 0.5 mm)
  linkouter[=mm]        the same, but the shared point is whichever of the two row ends lies further out, so no row stops short
"""
import argparse
import json
import math
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent.parent
sys.path.insert(0, str(ROOT / "h2h"))
import common  # noqa: E402

sys.path.insert(0, str(common.ED))
import cv2  # noqa: E402
import numpy as np  # noqa: E402
from shapely.geometry import Polygon  # noqa: E402
from shapely.ops import unary_union  # noqa: E402

import run_theirs  # noqa: E402  (the harness: analyse -> project -> build, as the app does)
from digitizer import pipeline, prep, shapes, stitches, threads  # noqa: E402

OUT = common.OUT / "x-vdigitizer"
PX = prep.PX_PER_MM
ORIG = dict(quantize=prep.quantize, is_blend=prep._is_blend, kmeans=prep.KMeans, classify=shapes.classify,
            satinize=shapes.satinize, drop_halos=shapes.drop_halos, keep=shapes.keep_enclosed_background,
            fill_paths=stitches.fill_paths, analyse=run_theirs.analyse)
RUN_MAX0 = shapes.RUN_MAX_WIDTH
FIX = {}        # switch -> parameter (None = default)
CTX = {}        # per-case working data
LOG = {}        # per-case log, written as <case>_log.json


def hexof(rgb):
    return "#%02x%02x%02x" % tuple(int(round(float(v))) for v in rgb)


def lab8_to_rgb(c):
    return cv2.cvtColor(np.clip(np.asarray(c, np.float32), 0, 255).astype(np.uint8).reshape(1, 1, 3), cv2.COLOR_LAB2RGB).reshape(3)


def true_lab(lab8):
    """OpenCV 8-bit Lab -> CIE Lab units (L 0-100, a/b centred)."""
    a = np.asarray(lab8, np.float32).copy()
    a[..., 0] *= 100.0 / 255.0
    a[..., 1:] -= 128.0
    return a


# ------------------------------------------------------------------ colours: the blend rule
class RecKMeans(ORIG["kmeans"]):
    def fit(self, X, y=None, sample_weight=None):
        r = super().fit(X, y, sample_weight)
        CTX["centres"] = self.cluster_centers_
        CTX["share"] = np.bincount(self.labels_, minlength=self.n_clusters) / len(self.labels_)
        return r


def quantize_w(rgb, transparent, max_colors=8, merge_de=22.0, min_share=0.0015):
    CTX.update(lab=cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32), transparent=transparent, work=rgb, cand=None)
    LOG["blend"] = []
    labels, palette, background = ORIG["quantize"](rgb, transparent, max_colors, merge_de, min_share)
    CTX.update(labels=labels, palette=palette, background=background)
    cen, sh = CTX["centres"], CTX["share"]
    LOG["candidates"] = [dict(colour=hexof(lab8_to_rgb(cen[i])), share_pct=round(100 * float(sh[i]), 2)) for i in np.argsort(-sh)]
    LOG["palette"] = [hexof(p) for p in palette]
    LOG["background"] = None if background is None else hexof(palette[background])
    return labels, palette, background


def core_of(i, depth_mm):
    """Area (mm2), share deeper than depth_mm and widest point (mm) of the pixels nearest to k-means candidate i."""
    if CTX["cand"] is None:
        L = prep.nearest_centre(CTX["lab"], CTX["centres"])
        L[CTX["transparent"]] = -1
        CTX["cand"] = L
    mask = (CTX["cand"] == i).astype(np.uint8)
    n = int(mask.sum())
    if not n:
        return 0.0, 0.0, 0.0
    dt = cv2.distanceTransform(mask, cv2.DIST_L2, 5)
    return n / PX ** 2, float((dt > depth_mm * PX).sum()) / n, 2.0 * float(dt.max()) / PX


def is_blend_w(c, kept, tol=14.0):
    if not ORIG["is_blend"](c, kept, tol):
        return False
    cen = CTX["centres"]
    i = int(((cen - c) ** 2).sum(1).argmin())
    pair = None
    for a in range(len(kept)):
        for b in range(a + 1, len(kept)):
            ab = kept[b] - kept[a]
            t = float(np.dot(c - kept[a], ab) / max(np.dot(ab, ab), 1e-9))
            off = float(np.linalg.norm(kept[a] + t * ab - c))
            if 0.08 < t < 0.92 and off < tol and pair is None:
                pair = (hexof(lab8_to_rgb(kept[a])), hexof(lab8_to_rgb(kept[b])), round(t, 2), round(off, 1))
    depth, share = FIX.get("blend") or (0.5, 0.10)
    area, core, widest = core_of(i, depth)
    keep = "blend" in FIX and core >= share
    if "blend_share" in FIX:                       # the other proposal (eye1/eye3): no blend test for a colour with a real share of the flat pixels
        keep = float(CTX["share"][i]) >= (FIX["blend_share"] or 0.02)
    LOG["blend"].append(dict(colour=hexof(lab8_to_rgb(c)), flat_share_pct=round(100 * float(CTX["share"][i]), 2), between=pair,
                             area_mm2=round(area, 1), core_share_pct=round(100 * core, 1), depth_mm=depth, widest_mm=round(widest, 2),
                             decision="KEPT" if keep else "dropped as a blend"))
    return not keep


# ------------------------------------------------------------------ shapes: dot rule, satinize, halos, enclosed background
def box_sides(poly):
    xs, ys = poly.minimum_rotated_rectangle.exterior.coords.xy
    return sorted(math.dist((xs[i], ys[i]), (xs[i + 1], ys[i + 1])) for i in range(2))


def describe(r, palette=None):
    palette = CTX.get("palette") if palette is None else palette
    c = r.poly.representative_point()
    s = box_sides(r.poly)
    return dict(colour=hexof(palette[r.color]), kind=r.kind, area_mm2=round(r.poly.area, 2), width_mm=round(r.width, 2),
                box_mm=[round(s[0], 1), round(s[1], 1)], at_mm=[round(c.x, 1), round(c.y, 1)],
                ragged=round(r.poly.length ** 2 / (4 * math.pi * max(r.poly.area, 1e-9)), 1), notes=list(r.notes))


def classify_w(regions):
    ORIG["classify"](regions)
    LOG["dots"] = []
    limit = FIX.get("dot") or 2.5
    for r in regions:
        if "small dot" in r.notes:
            d = describe(r)
            big = box_sides(r.poly)[1] > limit
            d["big"] = bool(big)
            if "dot" in FIX and big:
                r.kind = "run"
                r.notes = [n for n in r.notes if n != "small dot"] + [f"only {r.width:.1f}mm wide - sewn as running stitch"]
                d["fixed"] = "line (running stitch)"
            LOG["dots"].append(d)
    return regions


def drop_halos_w(regions):
    kept, removed = ORIG["drop_halos"](regions)
    bg = CTX.get("background")
    ok = {id(r) for r in kept}
    LOG["halos"] = []
    back = set()
    thin = FIX.get("halo_thin") or 0.6
    for r in regions:
        if id(r) in ok:
            continue
        hug = r.poly.buffer(0.35)
        big = [o for o in regions if o is not r and o.color != r.color and o.poly.area > 4 * r.poly.area]
        t_all = sum(hug.intersection(o.poly).area for o in big)
        t_thread = sum(hug.intersection(o.poly).area for o in big if o.color != bg)
        d = describe(r)
        d.update(hug_all=round(t_all / r.poly.area, 2), hug_without_fabric=round(t_thread / r.poly.area, 2), is_fabric_colour=bool(r.color == bg))
        if "halo_bg" in FIX and t_thread <= 0.5 * r.poly.area:
            back.add(id(r))
            d["fixed"] = "kept (it only hugged the fabric colour)"
        if "halo_thin" in FIX and r.width >= thin:
            back.add(id(r))
            d["fixed"] = "kept (wide enough to sew)"
        LOG["halos"].append(d)
    if back:
        kept = [r for r in regions if id(r) in ok or id(r) in back]
        removed -= len(back)
    return kept, removed


def keep_w(regions, background, mode="auto"):
    out, stitched = ORIG["keep"](regions, background, mode)
    LOG["enclosed"] = []
    if background is None:
        return out, stitched
    ok = {id(r) for r in out}
    page = None
    lab, labels = CTX.get("lab"), CTX.get("labels")
    if lab is not None:
        outside = (labels == -1) & ~CTX["transparent"]
        if outside.any():
            page = np.median(true_lab(lab[outside]), axis=0)
    limit = FIX.get("inner_colour") or FIX.get("inner_match") or 6.0
    rows = []
    for r in regions:
        if r.color != background:
            continue
        d = describe(r)
        d["decision"] = "thread" if id(r) in ok else "fabric"
        col = None
        if page is not None:
            m = np.zeros(labels.shape, np.uint8)
            cv2.fillPoly(m, [np.round(np.array(r.poly.exterior.coords) * PX - 0.5).astype(np.int32)], 1)
            for h in r.poly.interiors:
                cv2.fillPoly(m, [np.round(np.array(h.coords) * PX - 0.5).astype(np.int32)], 0)
            inner = cv2.erode(m, np.ones((3, 3), np.uint8)).astype(bool)
            inner = inner if inner.sum() >= 20 else m.astype(bool)
            if inner.any():
                col = np.median(true_lab(lab[inner]), axis=0)
                d["art_colour"] = hexof(np.median(CTX["work"][inner], axis=0))
                d["dE_to_page"] = round(float(np.linalg.norm(col - page)), 1)
        rows.append((r, d, col))
        LOG["enclosed"].append(d)
    if mode == "auto" and ("inner_colour" in FIX or "inner_match" in FIX):
        # colours of the enclosed areas the shipped rule already sews, weighted by area: 'the thread these areas stand for'
        sewn = [(c, r.poly.area) for r, d, c in rows if c is not None and d["decision"] == "thread"]
        for r, d, col in rows:
            if col is None or d["decision"] == "thread" or d["dE_to_page"] <= limit:
                continue
            if "inner_match" in FIX:      # only when the same off-page colour is already sewn elsewhere in the design
                like = sum(a for c, a in sewn if np.linalg.norm(c - col) < 3.0)
                if like < 0.5 * sum(a for _c, a in sewn) or not sewn:
                    continue
            out.append(r)
            stitched += 1
            d["decision"] = "thread"
            d["fixed"] = "thread (drawn in its own colour, not the page colour)"
    return out, stitched


def satinize_w(regions):
    CTX["pre_satinize"] = [(r.color, r.poly, r.kind, r.width) for r in regions]
    out = ORIG["satinize"](regions)
    same = {id(r) for r in out}
    by = {}
    for r in out:
        by.setdefault(r.color, []).append(r.poly)
    un = {c: unary_union(ps) for c, ps in by.items()}
    LOG["satinize_lost"] = []
    for r in regions:
        if id(r) in same:
            continue
        cov = un[r.color].intersection(r.poly).area / r.poly.area if r.color in un else 0.0
        if cov < 0.98:
            d = describe(r)
            d["kept_share"] = round(cov, 2)
            if "sliver" in FIX and cov < 0.5:
                out.append(r)
                d["fixed"] = "kept as it was"
            LOG["satinize_lost"].append(d)
    return out


# ------------------------------------------------------------------ stitches: the turn between fill rows
TURNS = dict(turns=0, shared=0, link_kept=0)


def make_fill_paths(mode, keep_link):
    scan_rows, row_points, rotate = stitches.scan_rows, stitches.row_points, stitches.rotate
    from shapely.geometry import LineString

    def fill_paths(poly, angle, spacing, step, max_join=None, split=None, pull=0.0):
        """stitches.fill_paths with ONE change, marked below: how a row is joined to the row before."""
        rows, ys = scan_rows(poly, angle, spacing)
        if pull:
            rows = [[(x0 - pull, x1 + pull) for x0, x1 in segs] for segs in rows]
        max_join = max_join or min(max(spacing * 6, 1.0), 3.0)
        todo = {(r, i) for r, segs in enumerate(rows) for i in range(len(segs))}
        paths = []
        while todo:
            r, i = min(todo)
            todo.remove((r, i))
            reverse = False
            path = []
            while True:
                x0, x1 = rows[r][i]
                off = (r % 4) * (step / 4) if step else 0
                seg = row_points(x0, x1, ys[r], step, off, reverse, split)
                if path and math.dist(path[-1], seg[0]) > max_join:
                    todo.add((r, i))
                    break
                if path:                                   # ---- the change: the turn
                    TURNS["turns"] += 1
                    if math.dist(path[-1], seg[0]) < keep_link:
                        TURNS["shared"] += 1
                        if mode == "outer":                # the row end that lies further out becomes the one turning point
                            new_out = seg[0][0] > path[-1][0] if reverse else seg[0][0] < path[-1][0]
                            if new_out:
                                path[-1] = seg[0]
                        seg = seg[1:]                      # this row starts on the needle point where the last one ended
                    else:
                        TURNS["link_kept"] += 1
                path.extend(seg)
                end_x = seg[-1][0] if seg else path[-1][0]
                nxt = None
                if r + 1 < len(rows):
                    cands = [(abs((s[1] if not reverse else s[0]) - end_x), j) for j, s in enumerate(rows[r + 1])
                             if (r + 1, j) in todo and s[0] < x1 and s[1] > x0]
                    if cands:
                        nxt = min(cands)[1]
                if nxt is None:
                    break
                r, i = r + 1, nxt
                todo.remove((r, i))
                reverse = not reverse
            if path:
                paths.append([tuple(p) for p in np.array(rotate(LineString(path), angle).coords)] if len(path) > 1 else path)
        return paths
    return fill_paths


# ------------------------------------------------------------------ run
def analyse_w(*a, **k):
    if "inner_thread" in FIX:
        k["inner_background"] = "thread"
    an = ORIG["analyse"](*a, **k)
    CTX["an"] = an
    return an


def install(fixes):
    FIX.clear()
    for f in fixes:
        name, _, par = f.partition("=")
        vals = [float(v) for v in par.split(",") if v]
        FIX[name] = (tuple(vals) if len(vals) > 1 else vals[0]) if vals else None
    known = {"hider", "inner_match", "run", "blend", "blend_share", "dot", "sliver", "halo_bg", "halo_thin", "inner_thread", "inner_colour", "link", "linkouter"}
    if set(FIX) - known:
        raise SystemExit("unknown fix: %s" % (set(FIX) - known))
    prep.KMeans = RecKMeans
    prep.quantize = quantize_w
    prep._is_blend = is_blend_w
    shapes.classify = classify_w
    shapes.drop_halos = drop_halos_w
    shapes.keep_enclosed_background = keep_w
    shapes.satinize = satinize_w
    run_theirs.analyse = analyse_w
    pipeline.Hider.__init__.__defaults__ = (FIX.get("hider") or 0.5, 0.4)   # hider=0.8: the walk planner draws stitch lines 0.8 mm wide (shipped 0.5)
    shapes.RUN_MAX_WIDTH = FIX["run"] if FIX.get("run") else RUN_MAX0      # run=0.6: strokes of 0.6-1.0 mm become satin, not a running stitch
    if "link" in FIX or "linkouter" in FIX:
        mode = "outer" if "linkouter" in FIX else "prev"
        stitches.fill_paths = make_fill_paths(mode, FIX.get("link") or FIX.get("linkouter") or 0.5)
    else:
        stitches.fill_paths = ORIG["fill_paths"]


def shapes_json(an):
    regs = []
    for col, poly, kind, width in CTX.get("pre_satinize", []):
        regs.append(dict(colour=int(col), rgb=[int(v) for v in an.palette[col]], kind=kind, width=round(float(width), 3), area=round(poly.area, 3),
                         shell=[[round(x, 4), round(y, 4)] for x, y in poly.exterior.coords],
                         holes=[[[round(x, 4), round(y, 4)] for x, y in h.coords] for h in poly.interiors]))
    return dict(w_mm=an.w_mm, h_mm=an.h_mm, order=[int(c) for c in an.order], palette=[[int(v) for v in p] for p in an.palette], regions=regs)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", required=True)
    ap.add_argument("--fixes", default="")
    ap.add_argument("--cases", default="")
    ap.add_argument("--skip", default="muuu_c12")
    a = ap.parse_args()
    fixes = [f for f in a.fixes.split(";") if f]
    install(fixes)
    out = OUT / a.variant
    out.mkdir(parents=True, exist_ok=True)
    charts = threads.Charts(out / "thread-charts")
    skip = {s for s in a.skip.split(",") if s}
    for case in common.cases(a.cases, "theirs"):
        name = case["name"]
        if name in skip and not a.cases:
            continue
        LOG.clear()
        CTX.clear()
        for k in TURNS:
            TURNS[k] = 0
        t0 = time.time()
        try:
            m = run_theirs.run(case, out, charts)
        except BaseException as e:
            import traceback
            traceback.print_exc()
            (out / (name + "_meta.json")).write_text(json.dumps(dict(error="%s: %s" % (type(e).__name__, e))))
            print("%-12s ERROR %s: %s" % (name, type(e).__name__, e), flush=True)
            continue
        an = CTX["an"]
        st = m["stats"]
        LOG.update(fixes=fixes, turns=dict(TURNS), threads=m["threads"], kinds=m["kinds"], dropped=an.dropped, inner=an.inner,
                   simplified=getattr(an, "simplified", 0), size_mm=m["size_mm"], warnings=m["warnings"])
        (out / (name + "_log.json")).write_text(json.dumps(LOG, indent=1))
        (out / (name + "_shapes.json")).write_text(json.dumps(shapes_json(an)))
        print("%-12s [%s] %6d stitches %4d trims %2d colours %5.1fs  kinds %s" % (
            name, a.variant, st["stitches"], st["trims"], st["colors"], time.time() - t0, {k: v["objects"] for k, v in m["kinds"].items()}), flush=True)


if __name__ == "__main__":
    main()
