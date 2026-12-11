#!/usr/bin/env python3
"""The digitizer's checklist: read a finished job and say what a hand digitizer would not accept.

    .venv/bin/python rule_check.py <job folder or job id> [...]        # prints the findings
    .venv/bin/python rule_check.py --json <job folder>                 # the same as JSON

The rules and where each comes from are in DIGITIZING_RULES.md. Every figure is read from the stitch plan the engine
wrote (design_stitches.json, design_elements.json, result.json): nothing here has been sewn.

The app adds these findings to a job's checks (app/engine.py). ok: True = follows the rule, False = breaks it,
None = information.
"""
import json
import math
import sys
from pathlib import Path

import numpy as np

THREAD_MM = 0.4          # 40 wt thread
SAFE_COLUMN = 1.0        # mm: a satin column sews cleanly from here (0.8 with care); thinner lines are run stitch
OPEN_GAP = 0.8           # mm: a gap or counter narrower than this closes up when it is sewn
DETAIL_MAX = 5.0         # % of the design that may sit in details finer than thread sews cleanly
SPECK_MM2 = 1.5          # a piece smaller than this is a few stitches: a digitizer merges it into its neighbour or leaves it out
SHORT_CONNECTOR = 1.5    # mm: a move shorter than this is one stitch, not a trim (the engine's NO_TRIM). The sources
                         # range from 1.2 mm ("never needs a trim") to 2 mm (Wilcom); a joining stitch longer than
                         # 1.5 mm can show where it crosses another colour, so between 1.5 and 2 mm the engine still trims
TRIMS_PER_1000 = 6.0
SMALL_STITCH = 0.5       # mm: shorter stitches pile up thread (machines filter under about 0.3 to 0.5 mm)
FAT_LINE = 0.4           # mm: a line stitched this much wider than it is drawn is plainly thicker than the artwork ...
FAT_SHARE = 0.25         # ... when that is also more than this share of its drawn width (a 3 mm satin band carries 0.3 mm of pull compensation by rule)
ALONG_DEG = 30           # a long shape whose stitches lie within this of its long axis is stitched "along" it
LONG_SHAPE = 3.0         # times longer than wide (principal axes): a column, as the engine's across_angle sees it ...
COLUMN_EDGE = 0.5        # ... with at least this share of its outline running along its length (not a group of shapes)


def _poly(rings):
    """Rings of an element (outline and holes, any order) -> area in mm2 and perimeter in mm, even-odd."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    shape, per = None, 0.0
    for r in sorted(rings, key=lambda r: -abs(_area(r))):
        if len(r) < 3:
            continue
        p = Polygon(r)
        if not p.is_valid:
            p = p.buffer(0)
        per += p.length
        shape = p if shape is None else shape.symmetric_difference(p)
    return (shape.area if shape is not None else 0.0), per, shape


def _width(area, per, rings):
    """Mean width in mm of a line-like piece, from its area and perimeter. A closed band (outline plus hole, a
    ring) is exactly 2A/P. An open strip is the short side of the rectangle with that area and perimeter; 2A/P
    is only right for it when it is long and thin (a 26 x 6.3 mm satin bar came out as 5.1 mm and was reported
    as stitched too wide). Never smaller than 2A/P."""
    if not per:
        return 0.0
    if rings > 1:
        return 2 * area / per
    half = per / 2
    disc = half * half - 4 * area
    return (half - math.sqrt(disc)) / 2 if disc > 0 else math.sqrt(area)


def _area(r):
    a = np.asarray(r, float)
    return 0.5 * float(np.dot(a[:, 0], np.roll(a[:, 1], -1)) - np.dot(a[:, 1], np.roll(a[:, 0], -1)))


def _axes(mask):
    """Long axis (degrees, image coordinates) and how many times longer than wide a shape is, from its raster."""
    if mask is None:
        return 0.0, 1.0
    ys, xs = np.nonzero(mask)
    if len(xs) < 8:
        return 0.0, 1.0
    val, vec = np.linalg.eigh(np.cov(np.vstack([xs - xs.mean(), ys - ys.mean()])))
    if val[0] <= 0:
        return 0.0, 1.0
    return math.degrees(math.atan2(vec[1, 1], vec[0, 1])), math.sqrt(val[1] / val[0])


def _along(mask, axis, R):
    """Share of a shape's outline that runs within 30 degrees of its long axis: high for one column (a bar, a swoosh),
    low for a piece that is long only as a group (two ears side by side)."""
    import cv2
    g = cv2.GaussianBlur(np.pad(mask, 8).astype(np.float32), (0, 0), 2.0 * R / 16.0)
    gx, gy = cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1)
    w = np.hypot(gx, gy)
    a = math.radians(axis)
    along = np.abs(gx * math.cos(a) + gy * math.sin(a)) < 0.5 * w
    return float(w[along].sum() / w.sum()) if w.sum() > 0 else 0.0


def rasters(geo):
    """Every element's shape as a small raster (cut out with room round it), the union of all, and pixels per mm."""
    import cv2
    shapes = [g["shape"] for g in geo if g["shape"] is not None and not g["shape"].is_empty]
    if not shapes:
        return [None] * len(geo), None, 1.0
    x0, y0 = min(s.bounds[0] for s in shapes), min(s.bounds[1] for s in shapes)
    x1, y1 = max(s.bounds[2] for s in shapes), max(s.bounds[3] for s in shapes)
    R = min(20.0, 2400.0 / max(x1 - x0, y1 - y0, 1.0))           # pixels per mm
    pad = int(2 * R)
    W, H = int((x1 - x0) * R) + 2 * pad, int((y1 - y0) * R) + 2 * pad
    masks, union = [], np.zeros((H, W), np.uint8)
    for g in geo:
        shape = g["shape"]
        if shape is None or shape.is_empty:
            masks.append(None)
            continue
        m = np.zeros((H, W), np.uint8)
        for poly in getattr(shape, "geoms", [shape]):
            if poly.is_empty or poly.geom_type != "Polygon":
                continue
            rings = [poly.exterior] + list(poly.interiors)
            cv2.fillPoly(m, [np.round((np.asarray(r.coords) - (x0, y0)) * R + pad).astype(np.int32) for r in rings], 1)
        ys, xs = np.nonzero(m)
        if len(xs) == 0:
            masks.append(None)
            continue
        union |= m
        masks.append(m[max(0, ys.min() - pad):ys.max() + pad, max(0, xs.min() - pad):xs.max() + pad].copy())
    return masks, union, R


def fine_detail(masks, union, R, scales=(1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0, 4.0, 5.0)):
    """How much of the design is finer than thread can sew cleanly, at this size and at larger ones.
    For each scale: (scale, % of the design's area in parts narrower than SAFE_COLUMN, % in gaps narrower than
    OPEN_GAP). A part is narrower than w where a disc of that diameter does not fit inside the shape."""
    import cv2
    masks = [m for m in masks if m is not None]
    if not masks or union is None:
        return []
    total = float(sum(int(m.sum()) for m in masks)) or 1.0
    disc = lambda r: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * int(round(r)) + 1,) * 2)
    out = []
    for sc in scales:
        thin = 0
        k = disc(0.5 * SAFE_COLUMN * R / sc)
        for m in masks:
            thin += int(m.sum()) - int(cv2.morphologyEx(m, cv2.MORPH_OPEN, k).sum())
        gaps = int(cv2.morphologyEx(union, cv2.MORPH_CLOSE, disc(0.5 * OPEN_GAP * R / sc)).sum()) - int(union.sum())
        out.append((sc, 100.0 * thin / total, 100.0 * gaps / total))
    return out


def load(job):
    job = Path(job)
    st = json.loads((job / "design_stitches.json").read_text())
    el = json.loads((job / "design_elements.json").read_text())
    sheet = None
    if (job / "design_worksheet.json").exists():     # written by the engine with the stitches: never from an older run
        sheet = json.loads((job / "design_worksheet.json").read_text())
    elif (job / "result.json").exists():
        sheet = json.loads((job / "result.json").read_text()).get("sheet")
    elif (job / "sheet.json").exists():
        sheet = json.loads((job / "sheet.json").read_text())
    return st, el, sheet or {}


def per_element(st, el):
    """For every element: its stitches by stage. Returns {element index: {stage: [(p, q), ...]}} and points per stage."""
    segs, pts = {}, {}
    for c, tags in zip(st["colours"], el["tags"]):
        for b, rle in zip(c["blocks"], tags):
            lab = [(-1, 3)] * len(b)
            for j, (i0, k, s) in enumerate(rle):
                i1 = rle[j + 1][0] if j + 1 < len(rle) else len(b)
                for i in range(i0, i1):
                    lab[i] = (k, s)
            for i, (k, s) in enumerate(lab):
                pts.setdefault(k, {}).setdefault(s, 0)
                pts[k][s] += 1
                if i:
                    segs.setdefault(k, {}).setdefault(s, []).append((b[i - 1], b[i]))
    return segs, pts


def findings(job):
    """All checks for one job: a list of dicts (name, value, target, ok, detail)."""
    st, el, sheet = load(job)
    segs, pts = per_element(st, el)
    els = el["elements"]
    out = []
    width = sheet.get("width_mm") or 0.0
    geo = []
    for e in els:
        area, per, shape = _poly(e["outline"])
        geo.append(dict(area=area, per=per, shape=shape, mean_w=_width(area, per, sum(1 for r in e["outline"] if len(r) >= 3))))

    # 1. Detail against size ------------------------------------------------------------------------------
    specks = [i for i, g in enumerate(geo) if 0 < g["area"] < SPECK_MM2]
    masks, union, R = rasters(geo)
    fine = fine_detail(masks, union, R)
    thin_now, gap_now = (fine[0][1], fine[0][2]) if fine else (0.0, 0.0)
    ok = thin_now + gap_now <= DETAIL_MAX
    # both shares are of the design's stitched area; gaps lie outside it, so the sum is capped for the headline
    value = "%.0f%% of the design is finer than thread sews cleanly at this size (%.0f%% in lines under %.1f mm, gaps under %.1f mm worth another %.0f%%)" % (
        min(100.0, thin_now + gap_now), thin_now, SAFE_COLUMN, OPEN_GAP, gap_now)
    good = None
    if not ok and width:
        good = next((sc for sc, t, g in fine if t + g <= DETAIL_MAX), None)
        value += ("; clean from about %.0f mm wide (%.2gx)" % (math.ceil(width * good / 5.0) * 5, good) if good
                  else "; still too fine at %.0f mm wide: the artwork needs simplifying" % (width * fine[-1][0]))
    # the same finding as numbers, for the app's size note: how much is too fine, and the size that sews cleanly
    size = dict(width_mm=round(width, 1), fine_pct=round(min(100.0, thin_now + gap_now), 1), factor=good,
                clean_width_mm=math.ceil(width * good / 5.0) * 5 if good else None,
                checked_to_mm=round(width * fine[-1][0]) if fine else None) if width else None
    out.append(dict(name="Detail against size", value=value,
                    target="%.0f%% or less: lines of %.1f mm and gaps of %.1f mm are the least thread can show" % (DETAIL_MAX, SAFE_COLUMN, OPEN_GAP),
                    ok=bool(ok), detail=[], size=size))
    out.append(dict(name="Tiny pieces", value="%d of %d pieces are under %.1f mm2 (a few stitches each)" % (len(specks), len(els), SPECK_MM2),
                    target="none: a digitizer merges a speck into its neighbour or leaves it out", ok=bool(not specks),
                    detail=["piece %d (%s, %s): %.1f mm2" % (els[i]["id"], els[i]["name"], els[i]["kind"], geo[i]["area"]) for i in specks[:12]]))

    # 2. Trims on short moves ----------------------------------------------------------------------------
    short, moves = [], 0
    for c in st["colours"]:
        for a, b in zip(c["blocks"], c["blocks"][1:]):
            d = math.dist(a[-1], b[0])
            moves += 1
            if d < SHORT_CONNECTOR:
                short.append(d)
    out.append(dict(name="Trims on short moves",
                    value="%d of %d trims are on moves shorter than %.1f mm%s" % (
                        len(short), moves, SHORT_CONNECTOR, " (%s mm)" % ", ".join("%.1f" % d for d in sorted(short)[:8]) if short else ""),
                    target="none: a move that short is stitched or left as a connector", ok=bool(not short), detail=[]))

    # 3. One thread, one stop -----------------------------------------------------------------------------
    stops = [c["name"] + " " + ("#%02x%02x%02x" % tuple(c["rgb"])) for c in st["colours"] if c["blocks"]]
    twice = sorted({s for s in stops if stops.count(s) > 1})
    out.append(dict(name="Colour stops", value="%d stops for %d threads%s" % (
                        len(stops), len(set(stops)), "; stitched in more than one stop: " + ", ".join(t.split()[0] for t in twice) if twice else ""),
                    target="each thread once where the layering allows it", ok=None if twice else True, detail=[]))

    # 4. Stitch lengths -----------------------------------------------------------------------------------
    lens = [math.dist(p, q) for k in segs for s in segs[k] for p, q in segs[k][s]]
    n = max(1, len(lens))
    tiny = sum(1 for v in lens if v < SMALL_STITCH)
    out.append(dict(name="Small stitches", value="%.1f%% of stitches are under %.1f mm (%d)" % (100.0 * tiny / n, SMALL_STITCH, tiny),
                    target="under 5%: tiny stitches pile up thread and cut the fabric", ok=bool(100.0 * tiny / n < 5.0), detail=[]))

    # 5. Long, narrow shapes are stitched across ----------------------------------------------------------
    along = []
    for i, e in enumerate(els):
        g = geo[i]
        if e["kind"] != "fill" or g["area"] < 4.0:
            continue
        axis, ratio = _axes(masks[i])
        top = [(p, q) for p, q in segs.get(i, {}).get(2, []) if math.dist(p, q) >= 1.5]
        if ratio < LONG_SHAPE or len(top) < 6 or _along(masks[i], axis, R) < COLUMN_EDGE:
            continue
        sx = sum(math.dist(p, q) * math.cos(2 * math.atan2(q[1] - p[1], q[0] - p[0])) for p, q in top)
        sy = sum(math.dist(p, q) * math.sin(2 * math.atan2(q[1] - p[1], q[0] - p[0])) for p, q in top)
        ang = math.degrees(0.5 * math.atan2(sy, sx))
        off = abs((ang - axis + 90) % 180 - 90)
        if off < ALONG_DEG:
            along.append("piece %d (%s): %.0f x longer than wide, stitches run %d degrees off its length" % (e["id"], e["name"], ratio, round(off)))
    out.append(dict(name="Stitch direction", value="%d long, narrow shape%s stitched along its length" % (len(along), "" if len(along) == 1 else "s") if along
                    else "long, narrow shapes are stitched across their narrow side",
                    target="across the narrow side: short stitches, smooth long edges", ok=bool(not along), detail=along[:8]))

    # 6. Lines stitched wider than drawn ------------------------------------------------------------------
    fat = []
    for i, e in enumerate(els):
        if e["kind"] not in ("satin column", "keyline") or geo[i]["area"] <= 0:
            continue
        top = [math.dist(p, q) for p, q in segs.get(i, {}).get(2, [])]
        top = [v for v in top if v >= 0.6]
        if len(top) < 6:
            continue
        drawn, sewn = geo[i]["mean_w"], float(np.median(top))
        if sewn - drawn > FAT_LINE and sewn - drawn > FAT_SHARE * drawn:
            fat.append((sewn - drawn, "piece %d (%s): drawn %.1f mm, stitched %.1f mm" % (e["id"], e["name"], drawn, sewn)))
    fat.sort(reverse=True)
    out.append(dict(name="Line width", value="%d line%s stitched more than %.1f mm wider than drawn" % (len(fat), "" if len(fat) == 1 else "s", FAT_LINE) if fat
                    else "lines are stitched at their drawn width",
                    target="a line under %.1f mm is run stitch or a narrow satin, not a fat one" % SAFE_COLUMN, ok=bool(not fat),
                    detail=[t for _, t in fat[:8]]))

    # 7. Underlay where it is needed ----------------------------------------------------------------------
    bare = []
    for i, e in enumerate(els):
        has = pts.get(i, {}).get(0, 0) + pts.get(i, {}).get(1, 0)
        if e["kind"] in ("fill", "ground fill") and geo[i]["area"] >= 15.0 and not has:
            bare.append("piece %d (%s fill, %.0f mm2)" % (e["id"], e["name"], geo[i]["area"]))
        if e["kind"] in ("satin column", "letter") and not has:
            top = [math.dist(p, q) for p, q in segs.get(i, {}).get(2, [])]
            if len(top) >= 6 and float(np.median([v for v in top if v >= 0.6] or [0])) >= 1.5:
                bare.append("piece %d (%s satin)" % (e["id"], e["name"]))
    out.append(dict(name="Underlay", value="%d piece%s without underlay" % (len(bare), "" if len(bare) == 1 else "s") if bare
                    else "every fill and satin column that needs underlay has it",
                    target="edge run and underlay under fills, a centre run or zig-zag under satin", ok=bool(not bare), detail=bare[:8]))
    return out


def main(argv):
    as_json = "--json" in argv
    jobs = [a for a in argv if not a.startswith("--")]
    root = Path(__file__).resolve().parent / "jobs"
    for j in jobs:
        jd = Path(j) if Path(j).exists() else root / j
        f = findings(jd)
        if as_json:
            print(json.dumps(dict(job=str(jd), checks=f), indent=1))
            continue
        print("\n%s" % jd)
        for c in f:
            mark = "ok  " if c["ok"] is True else "FIX " if c["ok"] is False else "note"
            print("  [%s] %-22s %s" % (mark, c["name"], c["value"]))
            for d in c["detail"]:
                print("           - %s" % d)


if __name__ == "__main__":
    main(sys.argv[1:])
