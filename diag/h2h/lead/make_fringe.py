#!/usr/bin/env python3
"""The soft edge of a shape against the page is never a colour of its own (9 Dec 2026).
Applies to an engine that has make_bands.py.

    .venv/bin/python diag/h2h/lead/make_fringe.py <source digitize.py> <target digitize.py>

Why. The owner saw "stitches going out of the outline border" on the duck badge; measured, it is the duck at
70 mm and more (the 90 mm job shows it best). The picture (350 px, clear background) has a black shield and,
inside it, a dark grey keyline. The shield's edge is anti-aliased: its outermost pixels are a blend of black
and the page, and that blend is the keyline's grey. separate_colours() trusts any pixel within 30 of a palette
colour, so 64 % of the design's outermost 3 px were read as grey: 105 hairline pieces all round the shield.
From 70 mm they were wide enough to stitch (32 grey runs and satins outside the black border at 90 mm, each
with its own trims), and the notches they cut into the border put steps in its satin (needle points up to
0.68 mm outside the outline).
Any logo with a dark shape, a grey and a white or clear page has this; so has any ink whose colour lies
between another ink's and the page's (a pink between red and white).

What. page_fringe(), called by separate_colours() once the colours are final: a connected piece of a colour that
  - touches the page and has (next to) no solid pixel of its own (PAGE_FRINGE_SOLID; `flat`, the same test
    the palette is read with),
  - is no thicker than a soft edge (PAGE_FRINGE_THICK, its deepest point at most 4 px from its own edge: the
    duck's strips are 1 to 2 px deep at 350 px, 3.2 px on a 1,400 px copy of it; a strip without a solid pixel
    cannot be much thicker, the palette test sees to that),
  - lies along the page on one side and along ONE other ink on the other (each at least PAGE_FRINGE_RING of
    what surrounds it: a thin detail that only touches a shape somewhere is left alone), and
  - whose colour is a blend of that ink's and the page's (within FRINGE_BLEND of the line between them)
is that ink's edge. A real border of that colour keeps its solid pixels and stays.
Pictures without a page, and edges whose blend is no ink of the design, are untouched.

How it is applied: in the paint, not in the tracing. The colour map that is traced stays exactly what it was;
vectorize() draws every shape where it drew it before and only FILLS such a strip with the colour of the shape
it is the edge of (the tracer draws each connected piece on its own, so a strip traced apart from the rest of
its layer comes out point for point the same; checked on every layer of the duck and the badge). A first
version changed the colour map before tracing. That moved the traced outline by a fraction of a pixel, with it
the scale of the whole design by 0.1 %, and every size-dependent choice inside the design was taken again:
at 45 mm the duck's beak rim fell back from satin to a flat fill, at 35 mm a hair tuft came out with a gap.
Now nothing but the strip changes: a design without such strips is stitch for stitch what it was, and on the
duck only the black thread and what is ordered round it move.

One stop per thread. With its edge read as its own colour, an outline that runs along the outside of the design
is recognised as a border (build_passes: `outer`, stitched last) - before, the grey strip lay between it and
the page. On the duck that left black line work in two places: the inner outlines among the other line colours
(smallest first) and the border at the very end. Now a thread that has a border has its other line work
stitched last of the line work, directly before the border, so the two are one pass. Designs where no thread
has both stay stitch for stitch what they were.
How it was checked: DIGITIZING_RULES.md, section 13.
"""
import sys
from pathlib import Path

src = Path(sys.argv[1]).read_text()


def rep(old, new, count=1):
    global src
    assert src.count(old) == count, (src.count(old), old[:90])
    src = src.replace(old, new)


rep('''NEAR_THREAD_DE = 12.0   # CIE Lab units''', '''PAGE_FRINGE = True      # the soft edge of a shape against the page is painted in the shape's colour, whatever ink its blend resembles
PAGE_FRINGE_SOLID = 0.05   # such a strip has at most this share of solid (flat) pixels; a real border has a solid middle
PAGE_FRINGE_THICK = 4.0    # px: its deepest point lies no further than this from its own edge (a strip up to about 8 px wide; the duck's are 2 to 6)
PAGE_FRINGE_RING = 0.25    # of what surrounds it, at least this share is page and at least this share is the one ink it is the edge of
EDGE_INK = [None]       # the last separate_colours(): its colour map with every soft-edge strip in the colour of the shape it is the edge of (None: no such strip)
NEAR_THREAD_DE = 12.0   # CIE Lab units''')

rep('''def separate_colours(rgb, alpha):
''', '''def page_fringe(lab, pal, flat, page):
    """The soft edge of a shape against the page is a blend of the shape's colour and the page's. When the
    design has an ink close to that blend (a grey keyline, a black shield, a white or clear page), the edge
    pixels were read as that ink: a hairline of it all round the outside of the shape, stitched as lines of
    its own from about 70 mm. A piece of colour that lies along the page, has no solid pixel, is no thicker
    than a soft edge and whose colour is a blend of the page's and of the ink's on its other side is that
    ink's edge. Returns the colour map with those pieces in their ink's label (what vectorize() paints them
    in), or None when there are none. page: the page's colour as the pixels were read (white for a clear one)."""
    bgm = lab == BG
    if not bgm.any() or bgm.all():
        return None
    page = np.asarray(page, float)
    eight = np.ones((3, 3), bool)
    near = ndi.binary_dilation(bgm, structure=eight)
    drop = np.zeros(lab.shape, bool)
    for k in range(len(pal)):
        m = lab == k
        if not (m & near).any():
            continue
        cc, n = ndi.label(m, structure=eight)
        idx = np.arange(1, n + 1)
        size = ndi.sum(m, cc, idx)
        ok = (ndi.sum(m & near, cc, idx) > 0) & (ndi.sum(m & flat, cc, idx) <= PAGE_FRINGE_SOLID * size)
        if not ok.any():
            continue
        ok &= ndi.maximum(ndi.distance_transform_edt(m), cc, idx) <= PAGE_FRINGE_THICK
        for i, sl in enumerate(ndi.find_objects(cc), 1):
            if not ok[i - 1]:
                continue
            sl = tuple(slice(max(0, a.start - 2), a.stop + 2) for a in sl)
            piece = cc[sl] == i
            nb = lab[sl][ndi.binary_dilation(piece, structure=eight) & ~piece]
            ink = nb[(nb != BG) & (nb != k)]
            if not ink.size or (nb == BG).sum() < PAGE_FRINGE_RING * nb.size:
                continue
            vals, cnts = np.unique(ink, return_counts=True)
            if cnts.max() < PAGE_FRINGE_RING * nb.size:
                continue
            a, c = np.asarray(pal[int(vals[cnts.argmax()])], float), np.asarray(pal[k], float)
            ab = page - a
            t = float(np.dot(c - a, ab) / max(float(np.dot(ab, ab)), 1e-9))
            if 0.03 < t < 0.97 and float(np.linalg.norm(a + t * ab - c)) < FRINGE_BLEND:
                drop[sl] |= piece
    if not drop.any() or (drop | bgm).all():
        return None
    idx = ndi.distance_transform_edt(drop | bgm, return_distances=False, return_indices=True)
    out = lab.copy()
    out[drop] = lab[idx[0], idx[1]][drop]
    return out


def separate_colours(rgb, alpha):
''')

rep('''    bg = alpha < 0.5
    border = np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])
    vals, counts = np.unique(border, return_counts=True)
    if counts.max() > 0.6 * border.size:
        b = vals[counts.argmax()]
''', '''    bg = alpha < 0.5
    page_rgb = (255.0, 255.0, 255.0)                # load_image() lays a clear page on white
    EDGE_INK[0] = None
    border = np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])
    vals, counts = np.unique(border, return_counts=True)
    if counts.max() > 0.6 * border.size:
        b = vals[counts.argmax()]
        page_rgb = tuple(float(v) for v in pal[b])
''')

rep('''            TEXTURED[0] = True
            return tex
    return merge_near_colours(lab, pal)
''', '''            TEXTURED[0] = True
            return tex
    lab, pal = merge_near_colours(lab, pal)
    if PAGE_FRINGE:                                 # the traced colour map stays as it is; vectorize() only paints the strips
        EDGE_INK[0] = page_fringe(lab, pal, flat, page_rgb)
    return lab, pal
''')

rep('''def vectorize(lab, pal, path, width_mm=None, height_mm=None):
    """Stage 1: colour-separated image -> clean vector (SVG). Curves are fitted to every edge and
    corners stay sharp. Colours are stacked largest-first, and each one reaches a little way under
    the colours above it, so every edge is drawn once (by the upper shape) and no gaps or stray
    slivers can appear between colours. The SVG is the master artwork: it can be checked or
    edited, and stage 2 stitches exactly what it shows."""
''', '''def vectorize(lab, pal, path, width_mm=None, height_mm=None, paint=None):
    """Stage 1: colour-separated image -> clean vector (SVG). Curves are fitted to every edge and
    corners stay sharp. Colours are stacked largest-first, and each one reaches a little way under
    the colours above it, so every edge is drawn once (by the upper shape) and no gaps or stray
    slivers can appear between colours. The SVG is the master artwork: it can be checked or
    edited, and stage 2 stitches exactly what it shows.
    paint: the colour map with every soft-edge strip in the colour of the shape it is the edge of
    (page_fringe). Such a strip is drawn where it always was and filled with that colour."""
''')

rep('''        layer = m | ((cv2.dilate(m.astype(np.uint8), ker) > 0) & (above > r))
        Image.fromarray(np.where(layer, 0, 255).astype(np.uint8)).save(tmp + ".png")
        vtracer.convert_image_to_svg_py(tmp + ".png", tmp + ".svg", colormode="binary", mode="spline", filter_speckle=4,
                                        corner_threshold=60, length_threshold=4.0, max_iterations=10,
                                        splice_threshold=45, path_precision=3)
        fill = 'fill="#%02x%02x%02x"' % tuple(int(round(v)) for v in pal[k])
        elements += [e.replace('fill="#000000"', fill) for e in re.findall(r"<path[^>]*/>", Path(tmp + ".svg").read_text())]
''', '''        layer = m | ((cv2.dilate(m.astype(np.uint8), ker) > 0) & (above > r))
        parts = [(layer, k)]
        strip = m & (paint != k) if paint is not None else None
        if strip is not None and strip.any():
            # the tracer draws each connected piece on its own: the strips, traced apart from the rest of the
            # layer, are point for point the shapes they were, and only their fill changes
            cc, n = ndi.label(layer, structure=np.ones((3, 3), bool))
            idx = np.arange(1, n + 1)
            edge = idx[ndi.sum(strip, cc, idx) > 0.5 * ndi.sum(m, cc, idx)]
            ink, box = {}, ndi.find_objects(cc)
            for i in edge:
                sl = box[i - 1]
                vals, cnts = np.unique(paint[sl][strip[sl] & (cc[sl] == i)], return_counts=True)
                ink.setdefault(int(vals[cnts.argmax()]), []).append(i)
            parts = [(layer & ~np.isin(cc, edge), k)] + [(np.isin(cc, ids), t) for t, ids in sorted(ink.items())]
        for bitmap, t in parts:
            if not bitmap.any():
                continue
            Image.fromarray(np.where(bitmap, 0, 255).astype(np.uint8)).save(tmp + ".png")
            vtracer.convert_image_to_svg_py(tmp + ".png", tmp + ".svg", colormode="binary", mode="spline", filter_speckle=4,
                                            corner_threshold=60, length_threshold=4.0, max_iterations=10,
                                            splice_threshold=45, path_precision=3)
            fill = 'fill="#%02x%02x%02x"' % tuple(int(round(v)) for v in pal[t])
            elements += [e.replace('fill="#000000"', fill) for e in re.findall(r"<path[^>]*/>", Path(tmp + ".svg").read_text())]
''')

rep('''        vectorize(lab0, pal0, vector, width_mm, height_mm)
''', '''        vectorize(lab0, pal0, vector, width_mm, height_mm, EDGE_INK[0])
''')

rep('''        seq = solids + sorted(lines, key=lambda p: (p[0] in ground_threads, area(p))) + sorted(borders, key=area)
''', '''        # ... and a thread that also has a border last of the others, so that it is threaded once for both
        border_threads = {thr(ci) for ci, _ in borders}
        lines = sorted(lines, key=lambda p: (p[0] in ground_threads, thr(p[0]) in border_threads, area(p)))
        last = thr(lines[-1][0]) if lines else None
        seq = solids + lines + sorted(borders, key=lambda p: (thr(p[0]) != last, area(p)))
''')

Path(sys.argv[2]).write_text(src)
print("written", sys.argv[2])
