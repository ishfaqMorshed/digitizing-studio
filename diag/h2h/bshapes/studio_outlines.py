"""bshapes scratch: Studio's outlines, in pixel coordinates of the ORIGINAL artwork.

    .venv/bin/python diag/h2h/bshapes/studio_outlines.py fqs tiger saints bull

S1 = the stage-1 vector exactly as stage 2 reads it (svgelements, same curve sampling as digitize.read_svg),
     painted in document order: what is VISIBLE of every path, joined per colour.
S2 = the stage-2 working shapes: read_svg's 16 px/mm label map traced with the engine's own mask_to_polys
     (contour through pixel centres, simplify 0.05 mm): the outline the fill generator really receives.
Both are written as WKB to out/h2h/x-bshapes/<case>_studio.pkl. digitize.py is only imported, never changed.
"""
import pickle
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from shapely import wkb
from shapely.affinity import affine_transform
from shapely.geometry import Polygon
from shapely.ops import unary_union

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(ROOT / "h2h"))
sys.path.insert(0, str(ROOT))
import common  # noqa: E402
import digitize as eng  # noqa: E402

OUT = ROOT / "out" / "h2h" / "x-bshapes"


def parse(path):
    """Same reading as digitize.read_svg: [(rgb, [rings])] in svgelements units, plus units per viewBox pixel."""
    from svgelements import SVG, Shape, Path as SvgPath, Move, Line, Close
    svg = SVG.parse(str(path), ppi=25.4)
    shapes = []
    for e in svg.elements():
        if not isinstance(e, Shape):
            continue
        fill = e.fill if (e.fill is not None and e.fill.value is not None and e.fill.alpha != 0) else None
        if fill is None:
            continue
        sp = e if isinstance(e, SvgPath) else SvgPath(e)
        rings = []
        for sub in sp.as_subpaths():
            pts = []
            for seg in sub:
                if isinstance(seg, Move):
                    continue
                if not pts and seg.start is not None:
                    pts.append((seg.start.x, seg.start.y))
                if isinstance(seg, (Line, Close)):
                    pts.append((seg.end.x, seg.end.y))
                else:
                    ctrl = [seg.start] + [getattr(seg, a) for a in ("control", "control1", "control2") if hasattr(seg, a)] + [seg.end]
                    n = int(np.clip(sum(abs(b - a) for a, b in zip(ctrl, ctrl[1:])) / 2 + 2, 4, 48))
                    pts.extend(map(tuple, seg.npoint(np.linspace(0, 1, n + 1)[1:])))
            if len(pts) >= 3:
                rings.append(np.array(pts, dtype=float))
        if rings:
            shapes.append(((fill.red, fill.green, fill.blue), rings))
    vb = svg.viewbox
    unit = float(svg.width) / float(vb.width)          # svgelements units (mm) per viewBox pixel
    return shapes, unit, (float(vb.width), float(vb.height))


def even_odd(rings):
    g = None
    for r in sorted(rings, key=lambda a: -abs(Polygon(a).area)):
        p = Polygon(r).buffer(0)
        g = p if g is None else g.symmetric_difference(p)
    return g


def polys(g):
    if g is None or g.is_empty:
        return []
    if isinstance(g, Polygon):
        return [g]
    return [p for p in getattr(g, "geoms", []) if isinstance(p, Polygon) and not p.is_empty]


def run(name):
    case = [c for c in common.cases() if c["name"] == name][0]
    svgf = common.OUT / "ours" / (name + "_vector.svg")
    shapes, unit, (vbw, vbh) = parse(svgf)
    ow, oh = Image.open(common.image_path(case)).size
    f = vbw / ow                                       # Studio enlarges small sources to 1000 px before tracing
    tox, toy = 1.0 / (unit * vbw / ow), 1.0 / (unit * vbh / oh)   # svg units -> original pixels (x and y)
    # S1: painter's algorithm, back to front
    geoms = [even_odd(r) for _rgb, r in shapes]
    above, vis = None, [None] * len(geoms)
    for i in range(len(geoms) - 1, -1, -1):
        g = geoms[i]
        vis[i] = g if above is None else g.difference(above)
        above = g if above is None else unary_union([above, g])
    by_col = {}
    for (rgb, _r), v in zip(shapes, vis):
        by_col.setdefault(tuple(int(x) for x in rgb), []).extend(polys(v))
    s1 = []
    for rgb, ps in by_col.items():
        u = unary_union(ps)
        u = affine_transform(u, [tox, 0, 0, toy, 0, 0])
        s1.append((rgb, [wkb.dumps(p) for p in polys(u) if p.area > 0]))
    # S2: the engine's own label map and polygon maker
    w_mm, h_mm = case.get("width_mm"), case.get("height_mm")
    warn = set()
    lab, pal, _size = eng.read_svg(svgf, w_mm, h_mm, warn)
    allp = np.vstack([r for _rgb, rs in shapes for r in rs])
    (x0, y0), (x1, y1) = allp.min(axis=0), allp.max(axis=0)
    if w_mm and h_mm:
        mm = min(w_mm / (x1 - x0), h_mm / (y1 - y0))
    else:
        mm = w_mm / (x1 - x0) if w_mm else h_mm / (y1 - y0)
    pad = 2.0
    s2 = []
    for k, rgb in enumerate(pal):
        ps = eng.mask_to_polys(lab == k)
        out = []
        for p in ps:
            # stage-2 mm -> svg units -> original pixels
            q = affine_transform(p, [tox / mm, 0, 0, toy / mm, (x0 - pad / mm) * tox, (y0 - pad / mm) * toy])
            if q.area > 0:
                out.append(wkb.dumps(q))
        s2.append((tuple(int(v) for v in rgb), out))
    res = dict(case=name, upscale=f, viewbox=(vbw, vbh), orig=(ow, oh), s1=s1, s2=s2, stage2_mm_per_origpx=mm / tox, n_paths=len(shapes))
    with open(OUT / (name + "_studio.pkl"), "wb") as fh:
        pickle.dump(res, fh, protocol=4)
    print("%-8s paths %d  colours S1 %d S2 %d  upscale %.3f  stage-2 mm per original px %.5f  S1 polys %d  S2 polys %d" % (
        name, len(shapes), len(s1), len(s2), f, mm / tox, sum(len(p) for _c, p in s1), sum(len(p) for _c, p in s2)))


if __name__ == "__main__":
    for n in sys.argv[1:]:
        run(n)
