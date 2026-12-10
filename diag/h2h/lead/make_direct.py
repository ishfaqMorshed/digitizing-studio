#!/usr/bin/env python3
"""A picture is read straight from its own pixels: no tracing step in between (10 Dec 2026).
Applies to an engine that has make_outer.py.

    .venv/bin/python diag/h2h/lead/make_direct.py <source digitize.py> <target digitize.py>

Why. The owner, 10 Dec 2026: "before adding the paid vectorizer, we used to have an inbuilt vectorizer as well of
the app. I want that to remove as well." Until now a picture went picture -> colours -> curves fitted to every
edge by vtracer, written as an SVG (the "vector master") -> that SVG drawn again on the working grid -> stitches.
The owner's team sends sharp, high-resolution files and wants the stitches made from the client's file itself.

What. vectorize() is gone, and with it the vtracer import and the design_vector.svg file. read_picture() lays the
colour-separated picture on the working grid (16 pixels per mm) itself:
- flat_layers() keeps what the tracing step decided apart from its curves, on the picture's own pixels: colours
  stacked largest first, each reaching a little way under the colours above it; a piece of a layer under 16
  source pixels is a speck and is left out; a soft-edge strip is given the colour of the shape it is the edge of
  (page_fringe).
- lay_layers() paints those layers on the working grid, in the same order. A layer paints every grid pixel it
  reaches into. The first version of this change (10 Dec, morning) gave each grid pixel the colour that had the
  most of it; that is unbiased, and it lost things: the letter N of a 30 mm "MANSAB", an arch round an emblem,
  the thin blue outline round "UP" on the Ship at 58 mm. The cause: drawing a traced outline (cv2.fillPoly)
  covers every pixel the edge touches, so every shape has always come out about half a grid pixel (0.03 mm)
  bolder per side, and the engine's width limits (what is a line, what is too thin to stitch) were set on that.
  Painting "every pixel the layer reaches into" is the same half pixel, without the outline.
- A second thing the outline did shows only when a picture is enlarged (more than one grid pixel to a picture
  pixel): it ran through the outer corners of a slanted edge's pixel staircase, and round an opening the same
  way. Measured on test shapes (out/review-2026-12-10/direct/dbg/tracer_bias.py): a slanted outer edge lay
  about 0.35 source pixels further out and an opening was that much larger; level and upright edges were not
  moved. A 1 pixel rigging line of the Ship at 175 mm was 0.58 mm wide that way and is 0.44 mm wide as drawn,
  under the 0.5 mm from which a long line is stitched. So for an enlarged picture each layer is laid as filled
  shapes one inside the other: outer edges SOURCE_BOLD (0.4 source pixels) further out, openings that much
  larger. A thin line is bolder on both sides, a ring keeps its width. One number for every angle is a
  compromise: level, upright and curved edges come out up to half a source pixel bolder than they used to.
- Nothing is fitted or redrawn, so a shape is exactly as round or as square as the picture has it. When the
  grid is finer than the picture, each layer is blurred by half a source pixel first, so a pixel staircase comes
  out as a slope and not as steps.
- vector_window() (small lettering and every element's exact outline, drawn again four times finer) reads the
  same layers the same way.
A vector file the client sends (SVG) is still read as it is: that is the client's own file, not a tracing step.

What this costs. Fitted curves hid the pixels of a small picture. Without them a small or blurry picture at a
large size shows its pixels a little: 1 pixel of a 1,000 pixel picture at 200 mm is 0.2 mm. A sharp picture of
2,000 pixels or more has finer pixels than the working grid at any size up to 125 mm and loses nothing.
How it was checked: DIGITIZING_RULES.md, section 15.
"""
import sys
from pathlib import Path

src = Path(sys.argv[1]).read_text()


def rep(old, new, count=1):
    global src
    assert src.count(old) == count, (src.count(old), old[:90])
    src = src.replace(old, new)


def cut(start, end, new):
    """Replace everything from the text `start` up to (not including) the text `end`."""
    global src
    assert src.count(start) == 1 and src.count(end) == 1, (src.count(start), src.count(end), start[:60])
    a, b = src.index(start), src.index(end)
    assert a < b
    src = src[:a] + new + src[b:]


# ---- stage 1 for a picture: the tracing function goes, the direct reading comes
cut("def vectorize(lab, pal, path, width_mm=None, height_mm=None, paint=None):\n", "def read_svg(path, width_mm, height_mm, warnings):\n", '''SPECK_PX = 16           # source pixels: a piece of one colour smaller than this is a speck, not a shape, and is left out
SOURCE_SMOOTH = 0.5     # source pixels: on a grid finer than the picture each layer is blurred by this much first, so a pixel staircase comes out as a slope
SOURCE_BOLD = 0.4       # source pixels: when a picture is enlarged (more than one grid pixel to a picture pixel) a shape's outer edge is taken this much further out and its openings this much larger (see lay_layers)
LAY_TILE = 1 << 22      # grid pixels painted in one go (larger maps are painted in strips, to keep the memory small)


def flat_layers(lab, pal, paint=None):
    """The colour-separated picture as the layers that are stitched, still on the picture's own pixels.
    Colours are stacked largest-first and each one reaches a little way under the colours above it, so every
    edge is drawn once (by the upper layer) and no gap or stray sliver can appear between colours. A piece of a
    layer under SPECK_PX pixels is a speck and is left out; the layer below shows there.
    paint: the colour map with every soft-edge strip in the colour of the shape it is the edge of (page_fringe).
    Such a strip stays where it is and takes that colour.
    Returns (layers, palette); layers in painting order, each (nest, (row, column) of the box, palette index).
    nest is the layer cut to its box as filled shapes one inside the other: the layer with its openings closed,
    those openings (with the islands in them closed), those islands, and so on. The layer itself is the first
    minus the second plus the third ..., which lets an outer edge and the edge of an opening be laid differently
    (lay_layers)."""
    order = sorted((k for k in range(len(pal)) if (lab == k).any()), key=lambda k: -(lab == k).sum())
    rank = np.full(len(pal) + 1, -1)                # rank[-1] stays -1 for the background
    for r, k in enumerate(order):
        rank[k] = r
    above = rank[lab]
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
    layers, pal2 = [], []

    def index(rgb):
        for i, c in enumerate(pal2):
            if sum((a - b) ** 2 for a, b in zip(c, rgb)) < 12 ** 2:
                return i
        pal2.append(tuple(int(v) for v in rgb))
        return len(pal2) - 1

    for r, k in enumerate(order):
        m = lab == k
        layer = m | ((cv2.dilate(m.astype(np.uint8), ker) > 0) & (above > r))
        parts = [(layer, k)]
        strip = m & (paint != k) if paint is not None else None
        if strip is not None and strip.any():
            # each connected piece is judged on its own: a piece that is mostly strip is the edge of another shape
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
            cc, n = ndi.label(bitmap)                # pieces joined along a pixel side
            keep = np.bincount(cc.ravel()) >= SPECK_PX
            keep[0] = False
            if not keep.any():
                continue
            kept = keep[cc]
            rows, cols = np.flatnonzero(kept.any(axis=1)), np.flatnonzero(kept.any(axis=0))
            r0, r1, c0, c1 = int(rows[0]), int(rows[-1]) + 1, int(cols[0]), int(cols[-1]) + 1
            m = kept[r0:r1, c0:c1]
            nest = [ndi.binary_fill_holes(m)]
            while len(nest) < 8:
                rest = nest[-1] & (~m if len(nest) % 2 else m)       # the openings of a shape, then the islands in an opening
                if not rest.any():
                    break
                nest.append(ndi.binary_fill_holes(rest))
            layers.append((nest, (r0, c0), index(tuple(int(round(v)) for v in pal[t]))))
    return layers, pal2


def lay_layers(layers, x0, y0, step, W, H, bold=0.0):
    """A label map of W x H pixels painted from the picture's layers (flat_layers): pixel (R, C) is the picture
    point (x0 + C * step, y0 + R * step), in source pixels (source pixel j covers j to j + 1). The layers are
    painted in order, each over the ones before. Nothing is fitted or redrawn; two things are kept from the way
    an outline used to be drawn round every shape, because the engine's width limits were set on them:
    - an edge covers every pixel it touches, so a shape is half a grid pixel bolder all round and a line thinner
      than a pixel stays a whole line;
    - the outline ran through the outer corners of a slanted edge's pixel staircase and round an opening the same
      way. That shows when a picture is enlarged, so for such a job (read_picture) a shape's outer edge lies
      `bold` source pixels further out and its openings are `bold` larger: a thin slanted line is that much
      bolder on both sides and a ring keeps its width.
    On a grid coarser than the picture a pixel takes the layers of the source pixels under it (the pixel's own
    square already reaches further along a slant); on a finer grid each shape is blurred by SOURCE_SMOOTH first,
    so a pixel staircase comes out as a slope. Outside the picture is background."""
    if W * H > LAY_TILE and H > 1:                   # in strips: the same picture, less memory
        n = max(1, LAY_TILE // W)
        return np.vstack([lay_layers(layers, x0, y0 + r * step, step, W, min(n, H - r), bold) for r in range(0, H, n)])
    out = np.full((H, W), BG, np.int32)
    g = 4 + int(math.ceil(max(step, 1.0) + bold))                    # source pixels: reach of the blur and of a pixel's square

    def at(p, n):
        p = np.clip(p, 0.0, float(n))
        i = np.minimum(p.astype(np.int64), n - 1)
        return i, p - i

    for nest, (r0, c0), idx in layers:
        h, w = nest[0].shape
        ca, cb = max(0, int(math.floor((c0 - g - x0) / step))), min(W, int(math.ceil((c0 + w + g - x0) / step)) + 1)
        ra, rb = max(0, int(math.floor((r0 - g - y0) / step))), min(H, int(math.ceil((r0 + h + g - y0) / step)) + 1)
        if cb <= ca or rb <= ra:
            continue                                 # this layer has nothing in the window
        xa, xb = int(math.floor(x0 + ca * step)) - g, int(math.ceil(x0 + (cb - 1) * step)) + g + 1
        ya, yb = int(math.floor(y0 + ra * step)) - g, int(math.ceil(y0 + (rb - 1) * step)) + g + 1
        sx0, sx1, sy0, sy1 = max(xa, c0), min(xb, c0 + w), max(ya, r0), min(yb, r0 + h)
        if sx1 <= sx0 or sy1 <= sy0:
            continue
        on = None
        for j, mask in enumerate(nest):
            sub = np.zeros((yb - ya, xb - xa), np.uint8)
            sub[sy0 - ya:sy1 - ya, sx0 - xa:sx1 - xa] = mask[sy0 - r0:sy1 - r0, sx0 - c0:sx1 - c0]
            if not sub.any():
                break                                # nothing of this shape here, so nothing of what lies inside it
            # how far this edge lies outside the shape's own, in source pixels: an outer edge, then an opening's
            d = 0.5 * step + bold if j % 2 == 0 else bold - 0.5 * step
            if step >= 1.0:                          # how much of the shape lies inside a square round each pixel, exactly
                I = cv2.integral(sub).astype(np.float64)             # I[r, c]: sum of sub[:r, :c]
                half = max(abs(d), 1e-3)
                px = x0 + (ca + np.arange(cb - ca)) * step - xa
                py = y0 + (ra + np.arange(rb - ra)) * step - ya
                (ia, ta), (ib, tb) = at(px - half, sub.shape[1]), at(px + half, sub.shape[1])
                D = (I[:, ib] * (1 - tb) + I[:, ib + 1] * tb) - (I[:, ia] * (1 - ta) + I[:, ia + 1] * ta)
                (ja, ua), (jb, ub) = at(py - half, sub.shape[0]), at(py + half, sub.shape[0])
                area = ((D[jb] * (1 - ub)[:, None] + D[jb + 1] * ub[:, None])
                        - (D[ja] * (1 - ua)[:, None] + D[ja + 1] * ua[:, None]))
                # further out: any of the shape within reach; further in: the shape all round the pixel
                part = area > 1e-6 if d > 0 else area > (2 * half) ** 2 - 1e-6
            else:
                f = cv2.GaussianBlur(sub.astype(np.float32), (0, 0), SOURCE_SMOOTH)
                M = np.float32([[step, 0, x0 + ca * step - 0.5 - xa], [0, step, y0 + ra * step - 0.5 - ya]])   # grid pixel -> pixel of the crop
                level = 0.5 * (1.0 + math.erf(-d / SOURCE_SMOOTH / math.sqrt(2.0)))      # the blurred shape's value d outside its edge
                part = cv2.warpAffine(f, M, (cb - ca, rb - ra), flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP,
                                      borderMode=cv2.BORDER_CONSTANT, borderValue=0) > level
            on = part if on is None else (on & ~part if j % 2 else on | part)
        if on is not None:
            out[ra:rb, ca:cb][on] = idx
    return out


def read_picture(lab0, pal0, width_mm, height_mm, paint=None):
    """Stage 1 for a picture: the colour-separated picture laid on the working grid, straight from its own pixels.
    Nothing is traced or redrawn in between (owner, 10 Dec 2026). The design is sized by the box round its ink.
    Returns what read_svg() returns: (label map at working resolution, palette, size in mm)."""
    layers, pal = flat_layers(lab0, pal0, paint)
    if not layers:
        raise SystemExit("No design found in the artwork: nothing in the picture is large enough to be a shape. "
                         "Send a larger, sharper picture.")
    by, bx = min(r for _, (r, c), _ in layers), min(c for _, (r, c), _ in layers)
    bh = max(r + m[0].shape[0] for m, (r, c), _ in layers) - by
    bw = max(c + m[0].shape[1] for m, (r, c), _ in layers) - bx
    if width_mm and height_mm:
        mm = min(width_mm / bw, height_mm / bh)
    else:
        mm = width_mm / bw if width_mm else height_mm / bh
    pad, k = 2.0, mm * PPM
    W, H = int(math.ceil(bw * k + 2 * pad * PPM)), int(math.ceil(bh * k + 2 * pad * PPM))
    bold = SOURCE_BOLD if k > 1.0 else 0.0          # an enlarged picture: see lay_layers
    lab = lay_layers(layers, bx - pad * PPM / k, by - pad * PPM / k, 1.0 / k, W, H, bold)
    VECTOR.clear()
    VECTOR.update(layers=layers, x0=float(bx), y0=float(by), k=k, pad=pad * PPM, bold=bold, remap=None)
    return lab, pal, (bw * mm, bh * mm)


''')

# ---- the finer drawing of a window (small lettering, element outlines): from the picture's pixels too
rep('''VECTOR = {}     # the vector stage 2 was read from (read_svg), kept so small lettering can be drawn again finer
''', '''VECTOR = {}     # the artwork the working grid was read from, kept so small lettering can be drawn again finer: a client's vector file (read_svg) or a picture's own layers (read_picture, key "layers")
''')
rep('''    """Label map of the window sl (slices of the working label map) drawn again from the vector at `scale`
    times the working resolution; hi-res pixel (R, C) lies at working pixel (r0 + R/scale, c0 + C/scale)."""
    if not VECTOR:
        return None
    v, r0, c0 = VECTOR, sl[0].start, sl[1].start
''', '''    """Label map of the window sl (slices of the working label map) drawn again from the artwork at `scale`
    times the working resolution; hi-res pixel (R, C) lies at working pixel (r0 + R/scale, c0 + C/scale).
    The artwork is the client's vector file, or a picture's own pixels (lay_layers)."""
    if not VECTOR:
        return None
    v, r0, c0 = VECTOR, sl[0].start, sl[1].start
    if "layers" in v:
        lab = lay_layers(v["layers"], v["x0"] + (c0 - v["pad"]) / v["k"], v["y0"] + (r0 - v["pad"]) / v["k"],
                         1.0 / (v["k"] * scale), (sl[1].stop - c0) * scale, (sl[0].stop - r0) * scale, v["bold"])
        if v["remap"]:
            lab = np.where(lab == BG, BG, np.asarray(v["remap"], np.int32)[np.maximum(lab, 0)])
        return lab
''')

# ---- digitize(): no vector master for a picture
rep('''    # stage 1: image -> vector master (skipped when the client already sent a vector)
    vector = Path(image)
    if not is_vector:
        if min(Image.open(image).size) < 400:
            warnings.add("Source image is small - edges may trace roughly; a larger image is recommended.")
''', '''    # stage 1: the artwork on the working grid. A picture is read straight from its own pixels; a vector file the
    # client sent is drawn as it is. Nothing is traced or redrawn in between (owner, 10 Dec 2026).
    if is_vector:
        lab, pal, (w_mm, h_mm) = read_svg(image, width_mm, height_mm, warnings)
    else:
        if min(Image.open(image).size) < 400:
            warnings.add("Source image is small - edges may come out rough; a larger image is recommended.")
''')
rep('''        vector = Path(str(out) + "_vector.svg")
        vectorize(lab0, pal0, vector, width_mm, height_mm, EDGE_INK[0])
    # stage 2: vector -> stitches
    lab, pal, (w_mm, h_mm) = read_svg(vector, width_mm, height_mm, warnings)
''', '''        lab, pal, (w_mm, h_mm) = read_picture(lab0, pal0, width_mm, height_mm, EDGE_INK[0])
    # stage 2: artwork on the working grid -> stitches
''')
rep('''    files = [] if is_vector else [vector.name]
''', '''    files = []
''')

# ---- words: the artwork is not always a vector any more
rep('SMALL_SCALE = 4     # small lettering (fine pieces under LEGIBLE_MM across) is drawn again from the vector at this many times the working resolution',
    'SMALL_SCALE = 4     # small lettering (fine pieces under LEGIBLE_MM across) is drawn again from the artwork at this many times the working resolution')
rep('OUTLINE_SCALE = 4       # an element\'s outline is traced from the vector drawn at this many times the working grid (1/64 mm)',
    'OUTLINE_SCALE = 4       # an element\'s outline is read from the artwork drawn at this many times the working grid (1/64 mm)')
rep('ink\'s edge. Returns the colour map with those pieces in their ink\'s label (what vectorize() paints them',
    'ink\'s edge. Returns the colour map with those pieces in their ink\'s label (what flat_layers() paints them')
rep('    if PAGE_FRINGE:                                 # the traced colour map stays as it is; vectorize() only paints the strips',
    '    if PAGE_FRINGE:                                 # the colour map stays as it is; flat_layers() only paints the strips')
rep('''    edge for edge, with the vector artwork."""''', '''    edge for edge, with the artwork."""''')
rep('(art, "Vector artwork")', '(art, "Artwork")')
rep('''    """Small lettering: each letter drawn again from the vector at SMALL_SCALE''',
    '''    """Small lettering: each letter drawn again from the artwork at SMALL_SCALE''')
rep('''    m = near & (hi == np.bincount(under).argmax())          # the shape's own colour, as the vector draws it''',
    '''    m = near & (hi == np.bincount(under).argmax())          # the shape's own colour, as the artwork has it''')
rep('''traced from the
    vector at OUTLINE_SCALE times the working grid (1/64 mm).''', '''read from the
    artwork at OUTLINE_SCALE times the working grid (1/64 mm).''')
rep('''    if mk.sum() < 0.5 * up.sum():                    # the vector has another colour here: keep the artwork map's shape''',
    '''    if mk.sum() < 0.5 * up.sum():                    # the artwork has another colour here: keep the artwork map's shape''')
rep('ap.add_argument("image", help="logo as PNG/JPG/WEBP, or a vector SVG")', 'ap.add_argument("image", help="logo as PNG/JPG/WEBP, or the client\'s own vector file (SVG)")')

assert "vtracer" not in src and "vectorize(" not in src and "_vector.svg" not in src
Path(sys.argv[2]).parent.mkdir(parents=True, exist_ok=True)
Path(sys.argv[2]).write_text(src)
print("written", sys.argv[2])
