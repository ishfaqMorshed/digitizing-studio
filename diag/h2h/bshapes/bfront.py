"""bshapes scratch: an instrumented replica of Digitizer's front end (pipeline.analyse up to the shapes).

Run with the Digitizer's own Python. The real package is imported READ-ONLY (no bytecode written);
every function here is either the real one or a copy with logging, and `front_end(..., verify=True)`
checks that the copy gives exactly what the real pipeline.analyse gives.

Nothing is written into the Digitizer folder.
"""
import math
import sys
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
from sklearn.cluster import KMeans  # noqa: E402

from digitizer import lettering, machines, placements, prep, shapes, stitches  # noqa: E402
from digitizer.pipeline import analyse, fit_box  # noqa: E402

OUT = ROOT / "out" / "h2h" / "x-bshapes"
OUT.mkdir(parents=True, exist_ok=True)
PX = prep.PX_PER_MM


def case_by_name(name):
    return [c for c in common.cases() if c["name"] == name][0]


def case_scale(case):
    """mm per source pixel, exactly as h2h/run_theirs.py asks for it."""
    img = common.image_path(case)
    rgb, transparent = prep.load(img)
    _, _, (ink_w, ink_h) = prep.crop_to_content(rgb, transparent)
    w, h = case.get("width_mm"), case.get("height_mm")
    mm = min(w / ink_w, h / ink_h) if (w and h) else (w / ink_w if w else h / ink_h)
    return img, ink_w, ink_h, mm


def lab2rgb(c):
    return cv2.cvtColor(np.clip(np.asarray(c, np.float32), 0, 255).astype(np.uint8).reshape(1, 1, 3), cv2.COLOR_LAB2RGB).reshape(3)


def hexof(rgb):
    return "#%02x%02x%02x" % tuple(int(v) for v in rgb)


def blend_info(c, kept, tol=14.0, lo=0.08, hi=0.92):
    """Like prep._is_blend but reports the pair: (a index in kept, b index in kept, t, distance) or None."""
    best = None
    for a in range(len(kept)):
        for b in range(a + 1, len(kept)):
            ab = kept[b] - kept[a]
            t = float(np.dot(c - kept[a], ab) / max(np.dot(ab, ab), 1e-9))
            d = float(np.linalg.norm(kept[a] + t * ab - c))
            if lo < t < hi and d < tol:
                return (a, b, t, d)
    return best


def quantize_traced(rgb, transparent, max_colors=8, merge_de=22.0, min_share=0.0015, is_blend=None, log=None,
                    tol=14.0, keep_shade=None, assign=None):
    """Copy of prep.quantize with a decision log. `is_blend(i, centres, kept, ctx)` may replace the blend test
    (ctx carries the per-pixel nearest-candidate map, for tests that look at WHERE a colour occurs)."""
    log = log if log is not None else {}
    if transparent.all():
        raise ValueError("transparent")
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    grad = cv2.Sobel(lab[..., 0], cv2.CV_32F, 1, 0) ** 2 + cv2.Sobel(lab[..., 0], cv2.CV_32F, 0, 1) ** 2
    core = grad <= cv2.erode(grad, np.ones((5, 5), np.uint8)) + 1e-3
    flat = ((grad < np.percentile(grad, 85)) | core) & ~transparent
    sample = lab[flat] if flat.sum() > 500 else lab[~transparent].reshape(-1, 3)
    if len(sample) > 60000:
        sample = sample[np.random.default_rng(0).choice(len(sample), 60000, replace=False)]
    k = min(max_colors + 4, max(2, len(np.unique(sample.astype(np.int32), axis=0))))
    km = KMeans(n_clusters=k, n_init=4, random_state=0).fit(sample)
    centres = km.cluster_centers_
    share = np.bincount(km.labels_, minlength=k) / len(km.labels_)
    order = np.argsort(-share)
    ctx = dict(lab=lab, centres=centres, transparent=transparent, flat=flat, share=share)
    kept, decisions = [], []
    for i in order:
        rec = dict(i=int(i), lab=[round(float(v), 1) for v in centres[i]], rgb=hexof(lab2rgb(centres[i])), share=round(float(share[i]), 5))
        if share[i] < min_share:
            rec.update(verdict="drop", why="min_share (%.4f < %.4f)" % (share[i], min_share))
            decisions.append(rec)
            continue
        near = [(float(np.linalg.norm(centres[i] - centres[j])), int(j)) for j in kept]
        hit = [x for x in near if x[0] < merge_de]
        if hit and keep_shade is not None and keep_shade(int(i), centres, kept, share, min(hit)):
            hit = []                                   # trial hook: this near shade stays a colour of its own
        if hit:
            d, j = min(hit)
            rec.update(verdict="drop", why="merge_de: dE %.1f < %.0f to kept %d %s" % (d, merge_de, j, hexof(lab2rgb(centres[j]))), into=j)
            decisions.append(rec)
            continue
        kc = [centres[j] for j in kept]
        if is_blend is None:
            bl = blend_info(centres[i], kc, tol)
        else:
            bl = is_blend(int(i), centres, kept, ctx)
        if bl:
            if isinstance(bl, tuple):
                a, b, t, d = bl
                rec.update(verdict="drop", why="_is_blend: lies %.0f%% of the way from kept %d %s to kept %d %s, %.1f off the line (tol %.0f)" % (
                    100 * t, kept[a], hexof(lab2rgb(centres[kept[a]])), kept[b], hexof(lab2rgb(centres[kept[b]])), d, tol), between=(kept[a], kept[b]))
            else:
                rec.update(verdict="drop", why="blend test: %s" % (bl,))
            decisions.append(rec)
            continue
        rec.update(verdict="keep", why="")
        if near:
            rec["nearest_kept_dE"] = round(min(near)[0], 1)
        decisions.append(rec)
        kept.append(int(i))
    extra = 1 if transparent.mean() <= 0.05 else 0
    for n_keep in (max_colors + extra, max_colors):
        sel = kept[:max(1, n_keep)]
        centres_k = centres[sel]
        labels_near = prep.nearest_centre(lab, centres_k) if assign is None else assign(lab, centres_k)
        labels = prep.majority_filter(labels_near, len(centres_k)).copy()
        labels[transparent] = -1
        background = prep.find_background(labels, transparent)
        threads = len(centres_k) - (background is not None)
        if threads <= max_colors or n_keep == max_colors:
            break
    cut = [j for j in kept if j not in sel]
    for rec in decisions:
        if rec["i"] in cut:
            rec.update(verdict="drop", why="max_colors: only the %d largest are kept" % len(sel))
    palette_lab = centres_k.astype(np.uint8).reshape(-1, 1, 3)
    palette = cv2.cvtColor(palette_lab, cv2.COLOR_LAB2RGB).reshape(-1, 3)
    labels_all = labels.copy()
    if background is not None:
        n, comp = cv2.connectedComponents((labels == background).astype(np.uint8))
        edge = np.unique(np.concatenate([comp[0], comp[-1], comp[:, 0], comp[:, -1]]))
        outside = np.isin(comp, edge[edge > 0])
        labels[outside] = -1
    log.update(k=int(k), n_sample=int(len(sample)), flat_share=float(flat.mean()), decisions=decisions, kept=kept, sel=[int(s) for s in sel],
               centres=centres, share=share, labels_near=labels_near, labels_majority=labels_all, lab=lab, sample_labels=km.labels_)
    return labels, palette, background


def trace_traced(labels, n_colors, background, smooth_mm=0.2, src_px_mm=0.1, log=None):
    """Copy of shapes.trace that also records what it throws away (specks and holes)."""
    regions, dropped = [], 0
    specks, holes_dropped = [], []
    for c in range(n_colors):
        mask = (labels == c).astype(np.uint8)
        if not mask.any():
            continue
        contours, hier = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
        if hier is None:
            continue
        hier = hier[0]
        for i, cnt in enumerate(contours):
            if hier[i][3] != -1 or len(cnt) < 3:
                if hier[i][3] == -1:
                    specks.append((c, 0.0, None))
                continue
            shell = shapes._to_mm(shapes._smooth_ring(cnt, smooth_mm, src_px_mm))
            holes = []
            child = hier[i][2]
            while child != -1:
                if len(contours[child]) >= 3:
                    h = shapes._to_mm(shapes._smooth_ring(contours[child], smooth_mm, src_px_mm))
                    if Polygon(h).area >= shapes.MIN_HOLE_MM2:
                        holes.append(h)
                    else:
                        holes_dropped.append((c, Polygon(h).area, Polygon(h).representative_point().coords[0] if Polygon(h).is_valid and Polygon(h).area > 0 else tuple(h[0])))
                child = hier[child][0]
            poly = Polygon(shell, holes).buffer(0)
            for p in shapes._polys(poly):
                p = p.simplify(0.03, preserve_topology=True)
                if p.area < shapes.MIN_AREA_MM2:
                    dropped += 1
                    specks.append((c, p.area, p))
                    continue
                regions.append(shapes.Region(color=c, poly=p))
    if log is not None:
        log.update(specks=specks, holes_dropped=holes_dropped)
    return regions, dropped


def front_end(case, max_colors=None, verify=False, quant_kw=None, upto="satinize", trace_kw=None):
    """Replica of pipeline.analyse with every intermediate kept. Returns a dict."""
    t = case["theirs"]
    img, ink_w, ink_h, mm = case_scale(case)
    width_mm = ink_w * mm
    max_colors = int(max_colors if max_colors is not None else t.get("max_colors", 8))
    place = placements.get(t["placement"])
    mach = machines.get(t["machine"])
    rgb0, transparent0 = prep.load(img)
    # crop offset (copy of prep.crop_to_content's arithmetic, pad=8)
    border = np.concatenate([rgb0[0], rgb0[-1], rgb0[:, 0], rgb0[:, -1]])
    bgc = np.median(border, axis=0)
    ink = (np.abs(rgb0.astype(np.int16) - bgc).max(-1) > 40) & ~transparent0
    ys, xs = np.nonzero(ink)
    crop_xy = (max(0, xs.min() - 8), max(0, ys.min() - 8))
    rgb, transparent, (iw, ih) = prep.crop_to_content(rgb0, transparent0)
    assert (iw, ih) == (ink_w, ink_h)
    src_h, src_w = rgb.shape[:2]
    mm_per_px = width_mm / ink_w
    w_mm, h_mm = src_w * mm_per_px, src_h * mm_per_px
    work, tmask = prep.resample(rgb, transparent, w_mm, h_mm)
    qlog = {}
    labels, palette, background = quantize_traced(work, tmask, max_colors=max_colors, log=qlog, **(quant_kw or {}))
    labels_q = labels.copy()
    labels, simplified = prep.absorb_islands(labels, len(palette), keep=background)
    smooth = min(0.8, max(0.2, 0.9 * mm_per_px))
    tlog = {}
    regions, dropped = trace_traced(labels, len(palette), background, smooth, mm_per_px, log=tlog, **(trace_kw or {}))
    res = dict(case=case["name"], img=str(img), mm_per_px=mm_per_px, crop_xy=crop_xy, src_wh=(src_w, src_h), work_wh=(work.shape[1], work.shape[0]),
               w_mm=w_mm, h_mm=h_mm, work=work, tmask=tmask, qlog=qlog, labels_q=labels_q, labels=labels, palette=palette, background=background,
               simplified=simplified, smooth=smooth, tlog=tlog, traced=[(r.color, r.poly) for r in regions], dropped_specks=dropped,
               max_colors=max_colors, rgb=rgb, transparent=transparent)
    if upto == "trace":
        return res
    shapes.classify(regions)
    res["classified"] = [(r.color, r.poly, r.kind, r.width) for r in regions]
    before = list(regions)
    regions, halos = shapes.drop_halos(regions)
    res["halos"] = [(r.color, r.poly, r.kind, r.width) for r in before if all(r is not k for k in regions)]
    before = list(regions)
    regions, inner = shapes.keep_enclosed_background(regions, background, "auto")
    res["bg_left_as_fabric"] = [(r.color, r.poly, r.kind, r.width) for r in before if all(r is not k for k in regions)]
    res["bg_stitched"] = inner
    order = shapes.color_order(regions, len(palette))
    for i, c in enumerate(order):
        for r in regions:
            if r.color == c and r.kind == "fill":
                r.angle = 45.0 if i % 2 == 0 else 135.0
                rect = r.poly.minimum_rotated_rectangle
                xs_, ys_ = rect.exterior.coords.xy
                sides = sorted(math.dist((xs_[k], ys_[k]), (xs_[k + 1], ys_[k + 1])) for k in range(2))
                if sides[0] > 0 and sides[1] / sides[0] >= 1.6:
                    r.angle = shapes.long_axis_angle(r.poly) % 180
    s = stitches.Settings.build(t.get("fabric"), place.cap)
    res.update(order=order, settings=s, pre_letter=[(r.color, r.poly, r.kind, r.width) for r in regions])
    if upto == "order":
        res["regions"] = regions
        return res
    text = lettering.unify(regions, s)
    res["text"] = text
    res["pre_satinize"] = [(r.color, r.poly, r.kind, r.width, getattr(r, "text_line", None), list(r.notes)) for r in regions]
    regions = shapes.satinize(regions)
    res["regions"] = regions
    if verify:
        an = analyse(img, t["placement"], t["machine"], t.get("fabric"), width_mm, max_colors)
        same = (len(an.regions) == len(regions) and np.array_equal(an.labels, labels) and np.array_equal(an.palette, palette)
                and all(a.color == b.color and a.kind == b.kind and a.poly.equals_exact(b.poly, 1e-9) for a, b in zip(an.regions, regions)))
        res["verified"] = bool(same)
        res["an_counts"] = (len(an.regions), len(regions), an.dropped, dropped + len(res["halos"]))
    return res


def to_src_px(res, xy_mm):
    """Digitizer mm (its own frame) -> pixel coordinates of the ORIGINAL (uncropped) image, continuous
    (pixel i covers [i, i+1))."""
    xy = np.asarray(xy_mm, float)
    sx = res["src_wh"][0] / res["work_wh"][0]
    sy = res["src_wh"][1] / res["work_wh"][1]
    return np.column_stack([xy[:, 0] * PX * sx + res["crop_xy"][0], xy[:, 1] * PX * sy + res["crop_xy"][1]])
