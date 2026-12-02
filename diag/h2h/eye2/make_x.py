#!/usr/bin/env python3
"""Build diag/h2h/eye2/digitize_x.py: a SCRATCH COPY of the Studio engine with four switchable experiments.
The real digitize.py is only read. Every switch is off by default, so the copy then behaves like the original.

  X_ALPHA_BG       a picture with real transparency: only the transparent pixels are background
                   (an opaque white shape that touches the transparent area is artwork, not fabric)
  X_ENCLOSED_RULE  background-coloured areas enclosed by the design: thread or fabric, by the Digitizer's rule
                   (shapes.keep_enclosed_background): fabric unless the area is under 30 % of the design and
                   touches two or more colours or sits on a shape wider than 7 mm
  X_PANEL_BASE     the base layer is laid only where the base colour really carries other shapes (its own outline
                   with the holes filled, if what it encloses is at least 20 mm2 and 10 % of its own area);
                   otherwise there is no base layer
  X_LINE_MAX       widest even-width line that is stitched as satin along its centre (original: 3.0 mm)
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
src = (ROOT / "digitize.py").read_text()


def rep(old, new, count=1):
    global src
    assert src.count(old) == count, (src.count(old), old[:60])
    src = src.replace(old, new)


# ---- switches
rep('PPM = 16            # working resolution, pixels per mm\n',
    'PPM = 16            # working resolution, pixels per mm\n'
    'X_ALPHA_BG = False\nX_ENCLOSED_RULE = False\nX_PANEL_BASE = False\nX_LINE_MAX = 3.0\nX_LOG = []\n')

# ---- X_ALPHA_BG + remember the background colour label
rep('''    bg = alpha < 0.5
    border = np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])
    vals, counts = np.unique(border, return_counts=True)
    if counts.max() > 0.6 * border.size:
        b = vals[counts.argmax()]
''', '''    bg = alpha < 0.5
    border = np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])
    vals, counts = np.unique(border, return_counts=True)
    separate_colours.bg_label = None
    if counts.max() > 0.6 * border.size and not (X_ALPHA_BG and bg.mean() > 0.05):
        b = vals[counts.argmax()]
        separate_colours.bg_label = int(b)
''')

# ---- X_ENCLOSED_RULE: a new function, called between colour separation and vectorizing
rep('''def to_work_resolution(lab, ncol, width_mm, height_mm):''', '''def enclosed_background(lab, b, width_mm, height_mm):
    """Port of the Digitizer's rule (shapes.keep_enclosed_background) to a label map. Areas in the background
    colour b that are enclosed by the design are thread only if they are under 30 % of the design and either
    touch two or more colours or sit on a shape wider than 7 mm; otherwise they are fabric (set to BG)."""
    design = lab != BG
    if b is None or not (lab == b).any():
        return lab
    ys, xs = np.nonzero(design)
    bw, bh = xs.max() - xs.min() + 1, ys.max() - ys.min() + 1
    if width_mm and height_mm:
        mm = min(width_mm / bw, height_mm / bh)
    else:
        mm = width_mm / bw if width_mm else height_mm / bh
    px = 1.0 / mm                                       # source pixels per mm
    total = design.sum()
    r = max(1, int(round(0.4 * px)))
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    wide = np.zeros(lab.shape, bool)                    # shapes of other colours wider than 7 mm
    for k in np.unique(lab[design]):
        if k == b:
            continue
        cc, n = ndi.label(lab == k)
        dt = ndi.distance_transform_edt(cc > 0)
        mx = ndi.maximum(dt, cc, index=np.arange(1, n + 1)) if n else []
        big = np.zeros(n + 1, bool)
        big[1:] = 2.0 * np.asarray(mx) / px > 7.0
        wide |= big[cc]
    cc, n = ndi.label(lab == b)
    out = lab.copy()
    for j, sl in enumerate(ndi.find_objects(cc), 1):
        sl = tuple(slice(max(0, s.start - r - 1), s.stop + r + 1) for s in sl)
        m = cc[sl] == j
        ring = (cv2.dilate(m.astype(np.uint8), ker) > 0) & ~m
        near = lab[sl][ring]
        cols = [int(k) for k in np.unique(near) if k != BG and k != b and (near == k).sum() >= 0.5 * px * px]
        thread = m.sum() < 0.3 * total and (len(cols) >= 2 or bool(wide[sl][ring].any()))
        X_LOG.append(dict(area_mm2=round(float(m.sum()) * mm * mm, 1), share=round(float(m.sum()) / total, 3), touches=len(cols),
                          on_wide=bool(wide[sl][ring].any()), decision="thread" if thread else "fabric"))
        if not thread:
            out[sl][m] = BG
    return out


def base_panel(lab, ci, design):
    """Where a base layer of colour ci is justified: the parts of its outline (holes filled) that enclose other
    stitched shapes worth at least 20 mm2 and 10 % of the base colour's own area there. None if there is none."""
    own = lab == ci
    filled = ndi.binary_fill_holes(own)
    lbl, n = ndi.label(filled)
    if not n:
        return None
    idx = np.arange(1, n + 1)
    carried = ndi.sum(filled & design & ~own, lbl, index=idx)
    mine = ndi.sum(own, lbl, index=idx)
    keep = np.zeros(n + 1, bool)
    keep[1:] = (carried >= 20.0 * PPM ** 2) & (carried >= 0.10 * mine)
    panel = keep[lbl]
    return panel if panel.any() else None


def to_work_resolution(lab, ncol, width_mm, height_mm):''')

rep('''        lab0, pal0 = separate_colours(rgb, alpha)
''', '''        lab0, pal0 = separate_colours(rgb, alpha)
        if X_ENCLOSED_RULE:
            lab0 = enclosed_background(lab0, separate_colours.bg_label, width_mm, height_mm)
''')

# ---- X_PANEL_BASE
rep('''    lum = luminance
    design = lab != BG
    DECISIONS.clear()
''', '''    lum = luminance
    design = lab != BG
    DECISIONS.clear()
    if X_PANEL_BASE and base_fill and total:
        if base_panel(lab, max(total, key=total.get), design) is None:
            base_fill = False                         # the dominant colour carries nothing: no base layer at all
''')
rep('''        whole = dict(m=design, sl=(slice(0, lab.shape[0]), slice(0, lab.shape[1])), dt=None, stroke=False,
                     area=design.sum() / PPM ** 2, med=99.0, p10=99.0, p90=99.0, length=0.0)
        passes[0] = (base, [whole])                  # the base covers this colour's own shapes and thin lines
        passes = [passes[0]] + [(ci, [x for x in c if not (ci == base and x["stroke"] and not x.get("outer"))])
                                for ci, c in passes[1:]]
''', '''        panel = base_panel(lab, base, design) if X_PANEL_BASE else None
        if panel is None:
            panel = design
        inp = lambda x: bool(panel[x["sl"]][x["m"]].any())
        whole = dict(m=panel, sl=(slice(0, lab.shape[0]), slice(0, lab.shape[1])), dt=None, stroke=False,
                     area=panel.sum() / PPM ** 2, med=99.0, p10=99.0, p90=99.0, length=0.0)
        passes[0] = (base, [whole] + [x for x in passes[0][1] if not inp(x)])   # the base covers this colour's own shapes and thin lines (inside the panel)
        passes = [passes[0]] + [(ci, [x for x in c if not (ci == base and x["stroke"] and not x.get("outer") and inp(x))])
                                for ci, c in passes[1:]]
''')

# ---- X_LINE_MAX
rep('''    return c["med"] <= 3.0 and c["p90"] <= 1.3 * c["med"]''', '''    return c["med"] <= X_LINE_MAX and c["p90"] <= 1.3 * c["med"]''')

# ---- X_PARALLEL: tatami return pass parallel to the rows (half-way between two forward rows) instead of
#      slanting across the whole row; the passes still share their end points, so no tiny turn stitch is added
rep('X_LINE_MAX = 3.0\nX_LOG = []\n', 'X_LINE_MAX = 3.0\nX_PARALLEL = False\nX_LOG = []\n')
rep('''    def between(a, b, n):                 # needle points strictly between a and b, on a staggered grid
        (xa, ya), (xb, yb) = a, b
''', '''    def between(a, b, n, flat=False):     # needle points strictly between a and b, on a staggered grid
        (xa, ya), (xb, yb) = a, b
        if flat and X_PARALLEL and abs(xb - xa) > 1e-9:
            lo, hi = min(xa, xb) + margin, max(xa, xb) - margin
            phase = (0.0, 0.5, 0.25, 0.75)[n % 4] * L
            xs, x = [], math.ceil((lo - phase) / L) * L + phase
            while x < hi:
                xs.append(x)
                x += L
            if xb < xa:
                xs.reverse()
            return [(x, (ya + yb) / 2) for x in xs]
''')
rep('''            pts += between(b, a2, 2 * k + 1) + [a2]
        elif len(rows) > 1:''', '''            pts += between(b, a2, 2 * k + 1, True) + [a2]
        elif len(rows) > 1:''')
rep('''            a2 = (a[0], y + (y - rows[i - 1][1]) / 2)
            pts += between(b, a2, 2 * k + 1) + [a2]''', '''            a2 = (a[0], y + (y - rows[i - 1][1]) / 2)
            pts += between(b, a2, 2 * k + 1, True) + [a2]''')

# ---- X_ACROSS: a small shape (under 120 mm2, at most MAX_SATIN across) that blob_satin refuses (it has a slot or
#      a hole: a leaf with a vein, a letter with a counter) is filled ACROSS its long axis, and rows short
#      enough to be one satin stitch (SPLIT_LEN) are not broken by needle points: "fill that reads like satin"
rep('X_PARALLEL = False\n', 'X_PARALLEL = False\nX_ACROSS = False\nX_NOSPLIT = [False]\n')
rep('''    def between(a, b, n, flat=False):     # needle points strictly between a and b, on a staggered grid
        (xa, ya), (xb, yb) = a, b
''', '''    def between(a, b, n, flat=False):     # needle points strictly between a and b, on a staggered grid
        (xa, ya), (xb, yb) = a, b
        if X_NOSPLIT[0] and abs(xb - xa) <= SPLIT_LEN:
            return []
''')
rep('''                b = blob_satin(poly, fab) if c["area"] < 120 else None
                blocks.extend(b or tatami(poly, angle, fab))
''', '''                b = blob_satin(poly, fab) if c["area"] < 120 else None
                if b is None and X_ACROSS and c["area"] < 120:
                    rect = list(poly.minimum_rotated_rectangle.exterior.coords)
                    e1, e2 = dist(rect[0], rect[1]), dist(rect[1], rect[2])
                    if min(e1, e2) <= MAX_SATIN:
                        p0, p1 = (rect[0], rect[1]) if e1 >= e2 else (rect[1], rect[2])       # long edge
                        across = math.degrees(math.atan2(p1[1] - p0[1], p1[0] - p0[0])) - 90
                        X_NOSPLIT[0] = True
                        try:
                            b = tatami(poly, across, fab)
                        finally:
                            X_NOSPLIT[0] = False
                        X_LOG.append(dict(across=round(across, 1), area=round(c["area"], 1), short_side=round(min(e1, e2), 2)))
                blocks.extend(b or tatami(poly, angle, fab))
''')

# ---- X_PATCH_CLIP: the small fill laid under a junction that the satin columns leave open (uncovered_patches)
#      stays inside the drawn shape (today it is grown 0.4 mm beyond the gap, also across the outline)
rep('X_ACROSS = False\n', 'X_ACROSS = False\nX_PATCH_CLIP = False\n')
rep('''        for poly in mask_to_polys(ndi.binary_dilation(lbl == k, iterations=int(0.4 * PPM)), off):
            out.extend(blob_satin(poly, fab) or tatami(poly, 0, fab))''', '''        grown = ndi.binary_dilation(lbl == k, iterations=int(0.4 * PPM))
        if X_PATCH_CLIP:
            grown &= ndi.binary_erosion(m, iterations=int(0.15 * PPM))
        for poly in mask_to_polys(grown, off):
            if X_PATCH_CLIP and poly.area < 0.25:
                continue
            out.extend(blob_satin(poly, fab) or tatami(poly, 0, fab))''')

out = Path(__file__).with_name("digitize_x.py")
out.write_text(src)
print("wrote", out, len(src.splitlines()), "lines")
