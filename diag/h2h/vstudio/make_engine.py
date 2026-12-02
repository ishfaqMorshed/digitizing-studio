#!/usr/bin/env python3
"""Checker vstudio: build diag/h2h/vstudio/engine/digitize.py, a scratch COPY of Studio's digitize.py with every
proposed rule behind a switch. The real engine is only read. With no switch the copy must reproduce the shipped
stitch plans byte for byte (checked by check_base.py).

Switches come from the environment variable VSTUDIO, "key=value,key=value":

  base=whole|own|off   rule 1  base layer under the whole silhouette (shipped) | only inside the base colour's own
                               outline (its holes filled) | the engine's own base_fill=False
  enclosed=1           rule 2  an enclosed area of the sheet colour is fabric unless it touches two or more thread
                               colours or lies on a filled shape wider than 7 mm (and is under 30 % of the design)
  alpha=1              rule 3  a picture with more than 5 % transparent pixels: only the transparent pixels are background
  alpha=2              rule 3, narrow form (mine): the border-colour rule stays, but SOLID opaque areas of that colour
                               (a core survives the engine's own fringe erosion) are ink; thin opaque fringes stay background
  page=1               rule 4a the fringe-colour test is made on the design without the page (eye3, as worded)
  page=2               rule 4a, narrow form (mine): the shipped test first, then ONLY what is left of the page colour
                               inside the design is tested on its own; other fringe colours can still merge into the page
  lab12=12             rule 4b palette colours closer than this many CIE Lab units are one thread (eye3's second guard)
  ground=0             rule 4c the ground rule off (aself)
  floor=0.8            rule 5a smallest shape that is stitched, mm2 (shipped 0.25)
  join=2.0             rule 5b a move of this many mm or less between two blocks of one colour is sewn, not trimmed
  tour=1               (bseq's extra switch T, only to trace where its numbers come from: every separate piece of a
                               shape is its own unit in the nearest-neighbour order)
  twill=1              rule 6a needle offsets step a quarter stitch from pass to pass, indexed by position
  flat=1               rule 6b the return pass runs parallel to the rows, half a spacing on
"""
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
src = (ROOT / "digitize.py").read_text()


def rep(old, new, count=1):
    global src
    assert src.count(old) == count, (src.count(old), old[:70])
    src = src.replace(old, new)


# ---------------------------------------------------------------- the switches
rep('DECISIONS = []            # decision log of the last digitize() call (also written to the worksheet)\n',
    'DECISIONS = []            # decision log of the last digitize() call (also written to the worksheet)\n'
    '\n# ---- checker vstudio: scratch switches (diag/h2h/vstudio/make_engine.py). Defaults = the shipped engine.\n'
    'import os as _os\n'
    'V = dict(base="whole", enclosed=0, alpha=0, page=0, lab12=0.0, ground=1, floor=0.25, join=0.0, tour=0, twill=0, flat=0)\n'
    'for _kv in filter(None, _os.environ.get("VSTUDIO", "").split(",")):\n'
    '    _k, _v = _kv.split("=")\n'
    '    assert _k in V, _k\n'
    '    V[_k] = _v if isinstance(V[_k], str) else type(V[_k])(float(_v))\n'
    'GROUND = bool(V["ground"])\n'
    'JOINS = []                # [pass index, from point, to point] of every plain join longer than 0.3 mm (rule 5b)\n'
    'VLOG = []                 # what the switched rules did in the last digitize() call\n')

# ---------------------------------------------------------------- rule 4a: fringe test without the page
rep('''def merge_fringe_colours(lab, pal, max_dist=110):
    """A colour that only ever appears as a thin band (no solid core anywhere) and is a near
    shade of another colour is an edge artefact or a hairline of that colour: merge it."""
    r = max(2, int(round(0.008 * max(lab.shape))))
    count = [(lab == k).sum() for k in range(len(pal))]
    remap = list(range(len(pal)))
    for k in sorted(range(len(pal)), key=lambda i: count[i]):
        if count[k] == 0 or ndi.binary_erosion(lab == k, iterations=r).sum() > 0.12 * count[k]:
            continue
''', '''def page_mask(lab, alpha):
    """vstudio: the page = transparent pixels plus the border colour where it touches the border (the engine's own
    background test, digitize.py:186-194). Returns (mask, border colour or None)."""
    page = alpha < 0.5
    border = np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])
    vals, counts = np.unique(border, return_counts=True)
    b = None
    if counts.max() > 0.6 * border.size and not (V["alpha"] == 1 and page.mean() > 0.05):
        b = int(vals[counts.argmax()])
        cc, _ = ndi.label(lab == b)
        edge = np.unique(np.concatenate([cc[0], cc[-1], cc[:, 0], cc[:, -1]]))
        page = page | np.isin(cc, edge[edge > 0])
    return page, b


def merge_fringe_colours(lab, pal, max_dist=110, page=None, page_colour=None):
    """A colour that only ever appears as a thin band (no solid core anywhere) and is a near
    shade of another colour is an edge artefact or a hairline of that colour: merge it.
    vstudio rule 4a: with `page`, the test is made on the design alone; page pixels keep their label."""
    if page is not None:
        return merge_fringe_no_page(lab, pal, max_dist, page, page_colour)
    r = max(2, int(round(0.008 * max(lab.shape))))
    count = [(lab == k).sum() for k in range(len(pal))]
    remap = list(range(len(pal)))
    for k in sorted(range(len(pal)), key=lambda i: count[i]):
        if count[k] == 0 or ndi.binary_erosion(lab == k, iterations=r).sum() > 0.12 * count[k]:
            continue
''')
rep('''def separate_colours(rgb, alpha):
''', '''def merge_fringe_no_page(lab, pal, max_dist, page, page_colour):
    r = max(2, int(round(0.008 * max(lab.shape))))
    ink = ~page
    count = [int(((lab == k) & ink).sum()) for k in range(len(pal))]
    remap = list(range(len(pal)))
    for k in sorted(range(len(pal)), key=lambda i: count[i]):
        if count[k] == 0 or ndi.binary_erosion((lab == k) & ink, iterations=r).sum() > 0.12 * count[k]:
            continue
        others = [j for j in range(len(pal)) if j != k and remap[j] == j and count[j] > count[k]]
        if others:
            j = min(others, key=lambda i: np.linalg.norm(pal[k] - pal[i]))
            if np.linalg.norm(pal[k] - pal[j]) < max_dist:
                remap[k] = j
                VLOG.append("page: colour %s (%d px inside the design, no solid core) merged into %s" % (
                    np.round(pal[k]).astype(int).tolist(), count[k], np.round(pal[j]).astype(int).tolist()))
    for k in range(len(pal)):
        while remap[remap[k]] != remap[k]:
            remap[k] = remap[remap[k]]
    # the page keeps its own label whatever happens to that colour inside the design
    keep = [k for k in range(len(pal)) if (remap[k] == k and (count[k] > 0 or (lab == k).any())) or k == page_colour]
    index = {k: i for i, k in enumerate(keep)}
    lut = np.array([index[remap[k]] if remap[k] in index else 0 for k in range(len(pal))])
    out = lut[lab]
    own = np.array([index.get(k, 0) for k in range(len(pal))])
    out[page] = own[lab[page]] if page_colour is None else np.where(lab[page] == page_colour, index[page_colour], own[lab[page]])
    return out, pal[keep]


def merge_page_inside(lab, pal, page, b, max_dist=110):
    """vstudio rule 4a, narrow form: what is left of the page colour b INSIDE the design is tested on its own. If it has
    no solid core there (it only ever appears as thin bands) it is a fringe of the nearest thread colour, within the
    engine's usual distance, and takes that label. The page and every other colour stay as the shipped test left them."""
    if b is None:
        return lab
    inside = (lab == b) & ~page
    n = int(inside.sum())
    if n == 0:
        return lab
    r = max(2, int(round(0.008 * max(lab.shape))))
    if ndi.binary_erosion(inside, iterations=r).sum() > 0.12 * n:
        return lab
    others = [j for j in range(len(pal)) if j != b and int(((lab == j) & ~page).sum()) > n]
    if not others:
        return lab
    j = min(others, key=lambda i: np.linalg.norm(pal[b] - pal[i]))
    if np.linalg.norm(pal[b] - pal[j]) >= max_dist:
        return lab
    out = lab.copy()
    out[inside] = j
    VLOG.append("page2: the page colour %s inside the design (%d px, no solid core) takes the label of %s" % (
        np.round(pal[b]).astype(int).tolist(), n, np.round(pal[j]).astype(int).tolist()))
    return out


def lab_of(c):
    v = cv2.cvtColor(np.uint8([[np.clip(np.round(c), 0, 255)]]), cv2.COLOR_RGB2LAB)[0, 0].astype(np.float32)
    return np.array([v[0] * 100.0 / 255.0, v[1] - 128.0, v[2] - 128.0])


def merge_near_colours(lab, pal, limit):
    """vstudio rule 4b: two palette colours closer than `limit` CIE Lab units are one thread; the smaller joins the
    larger. Counted on the design only (background pixels are already BG)."""
    count = [int((lab == k).sum()) for k in range(len(pal))]
    remap = list(range(len(pal)))
    for k in sorted(range(len(pal)), key=lambda i: count[i]):
        near = [j for j in range(len(pal)) if j != k and remap[j] == j and count[j] >= count[k] and count[j] > 0
                and np.linalg.norm(lab_of(pal[k]) - lab_of(pal[j])) < limit]
        if near:
            remap[k] = max(near, key=lambda j: count[j])
            VLOG.append("lab12: colour %s (%d px) joins %s" % (np.round(pal[k]).astype(int).tolist(), count[k],
                                                              np.round(pal[remap[k]]).astype(int).tolist()))
    for k in range(len(pal)):
        while remap[remap[k]] != remap[k]:
            remap[k] = remap[remap[k]]
    keep = [k for k in range(len(pal)) if remap[k] == k]
    index = {k: i for i, k in enumerate(keep)}
    out = lab.copy()
    for k in range(len(pal)):
        out[lab == k] = index[remap[k]]
    return out, pal[keep]


def open_enclosed(lab, pal, b, mm):
    """vstudio rule 2: enclosed areas in the sheet colour b - thread or fabric? Thread only when the area is under
    30 % of the design and either touches two or more thread colours (more than 0.5 mm2 of each within 0.4 mm) or
    lies against a filled shape of another colour that is wider than 7 mm at its widest point. Everything else
    (a letter's counter, the inside of a drawn ring) becomes background. `mm` = millimetres per source pixel.
    Returns (label map, number opened, number kept as thread)."""
    ppm = 1.0 / mm
    total = float((lab != BG).sum())
    cc, n = ndi.label(lab == b)
    if not n:
        return lab, 0, 0
    wide = np.zeros(lab.shape, bool)
    for k in range(len(pal)):
        if k == b:
            continue
        comp, m = ndi.label(lab == k)
        if not m:
            continue
        reach = ndi.maximum(ndi.distance_transform_edt(comp > 0), comp, range(1, m + 1))
        big = [i + 1 for i in range(m) if 2.0 * reach[i] / ppm > 7.0]
        if big:
            wide |= np.isin(comp, big)
    out, opened, kept = lab.copy(), 0, 0
    r = max(1, int(round(0.4 * ppm)))
    for i, sl in enumerate(ndi.find_objects(cc), 1):
        sl = tuple(slice(max(0, a.start - r - 1), min(s, a.stop + r + 1)) for a, s in zip(sl, lab.shape))
        hole = cc[sl] == i
        thread = False
        if hole.sum() < 0.3 * total:
            ring = ndi.binary_dilation(hole, iterations=r) & ~hole
            nb = lab[sl][ring]
            touching = [k for k in range(len(pal)) if k != b and (nb == k).sum() / ppm ** 2 > 0.5]
            thread = len(touching) >= 2 or bool((wide[sl] & ring).any())
        if thread:
            kept += 1
        else:
            out[sl][hole] = BG
            opened += 1
    return out, opened, kept


def separate_colours(rgb, alpha, width_mm=None, height_mm=None):
''')
rep('''    lab, pal = merge_fringe_colours(lab, pal)
    # background: transparent pixels, plus the border colour where it touches the border
    bg = alpha < 0.5
    border = np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])
    vals, counts = np.unique(border, return_counts=True)
    if counts.max() > 0.6 * border.size:
        b = vals[counts.argmax()]
        cc, _ = ndi.label(lab == b)
        edge = np.unique(np.concatenate([cc[0], cc[-1], cc[:, 0], cc[:, -1]]))
        bg |= np.isin(cc, edge[edge > 0])
    lab = lab.copy()
    lab[bg] = BG
    return lab, pal
''', '''    if V["page"] == 1:
        pg, pc = page_mask(lab, alpha)
        lab, pal = merge_fringe_colours(lab, pal, page=pg, page_colour=pc)
    else:
        lab, pal = merge_fringe_colours(lab, pal)
        if V["page"] == 2:
            pg, pc = page_mask(lab, alpha)
            lab = merge_page_inside(lab, pal, pg, pc)
    # background: transparent pixels, plus the border colour where it touches the border
    bg = alpha < 0.5
    see_through = V["alpha"] == 1 and bg.mean() > 0.05       # rule 3: real transparency, the background is already gone
    border = np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])
    vals, counts = np.unique(border, return_counts=True)
    sheet = None
    if counts.max() > 0.6 * border.size and not see_through:
        b = vals[counts.argmax()]
        cc, _ = ndi.label(lab == b)
        edge = np.unique(np.concatenate([cc[0], cc[-1], cc[:, 0], cc[:, -1]]))
        page_b = np.isin(cc, edge[edge > 0])
        if V["alpha"] == 2 and bg.mean() > 0.05:    # rule 3, narrow form: solid opaque areas of the border colour are ink
            opaque = (lab == b) & (alpha >= 0.5)
            r = max(2, int(round(0.008 * max(lab.shape))))
            core = ndi.binary_erosion(opaque, iterations=r)
            if core.any():
                solid = ndi.binary_dilation(core, iterations=r + 1) & opaque
                VLOG.append("alpha2: %d px of opaque %s with a solid core are kept as ink (%d px of thin opaque fringe stay background)" % (
                    int((solid & page_b).sum()), np.round(pal[b]).astype(int).tolist(), int((opaque & page_b & ~solid).sum())))
                page_b &= ~solid
        bg |= page_b
        sheet = int(b)
    elif see_through:
        VLOG.append("alpha: %.0f %% of the picture is transparent, the border-colour rule is skipped" % (100 * bg.mean()))
    lab = lab.copy()
    lab[bg] = BG
    if V["enclosed"] and sheet is not None and (alpha < 0.5).mean() <= 0.05 and (width_mm or height_mm):
        ys, xs = np.where(lab != BG)                # rule 2, sizes in mm as vectorize() will scale the design
        bw, bh = xs.max() - xs.min() + 1, ys.max() - ys.min() + 1
        mm = min(width_mm / bw, height_mm / bh) if (width_mm and height_mm) else (width_mm / bw if width_mm else height_mm / bh)
        lab, opened, kept = open_enclosed(lab, pal, sheet, mm)
        VLOG.append("enclosed: %d area(s) in the sheet colour %s left as fabric, %d kept as thread" % (
            opened, np.round(pal[sheet]).astype(int).tolist(), kept))
    if V["lab12"] > 0:
        lab, pal = merge_near_colours(lab, pal, V["lab12"])
    return lab, pal
''')
rep("        lab0, pal0 = separate_colours(rgb, alpha)\n", "        lab0, pal0 = separate_colours(rgb, alpha, width_mm, height_mm)\n")

# ---------------------------------------------------------------- rule 6: quarter steps, parallel return rows
rep('''def section_points(sec, L, from_top, from_left):
    """Tatami: a forward pass along each row, then a return pass slanting to the start of the next
    row. Passes share their end points, so there are no tiny turn stitches, and the thread lies
    twice per row spacing."""
    rows = sec if from_top else sec[::-1]
    margin = 0.8

    def between(a, b, n):                 # needle points strictly between a and b, on a staggered grid
        (xa, ya), (xb, yb) = a, b
        lo, hi = min(xa, xb) + margin, max(xa, xb) - margin
        phase = (0.0, 0.5, 0.25, 0.75)[n % 4] * L
        xs, x = [], math.ceil((lo - phase) / L) * L + phase
        while x < hi:
            xs.append(x)
            x += L
        if xb < xa:
            xs.reverse()
        return [(x, ya + (yb - ya) * (x - xa) / (xb - xa)) for x in xs]

    pts = []
    for i, (k, y, x0, x1) in enumerate(rows):
        a, b = ((x0, y), (x1, y)) if from_left else ((x1, y), (x0, y))
        if not pts:
            pts.append(a)
        pts += between(a, b, 2 * k) + [b]
        if i + 1 < len(rows):
            _, y2, x02, x12 = rows[i + 1]
            a2 = (x02, y2) if from_left else (x12, y2)
            pts += between(b, a2, 2 * k + 1) + [a2]
        elif len(rows) > 1:
            # last row: one more return pass, half a row further on, so the section ends at full
            # density and no thin seam shows where the next section starts
            a2 = (a[0], y + (y - rows[i - 1][1]) / 2)
            pts += between(b, a2, 2 * k + 1) + [a2]
    return pts
''', '''def section_points(sec, L, from_top, from_left, top=False):
    """Tatami: a forward pass along each row, then a return pass slanting to the start of the next
    row. Passes share their end points, so there are no tiny turn stitches, and the thread lies
    twice per row spacing.
    vstudio rule 6 (top layer only): twill = offsets 0, 1/4, 1/2, 3/4 by the pass's PLACE in the shape;
    flat = the inner needle points of a return pass lie on the line half-way between the two rows."""
    rows = sec if from_top else sec[::-1]
    margin = 0.8
    twill, flat = bool(top and V["twill"]), bool(top and V["flat"])
    table = (0.0, 0.25, 0.5, 0.75) if twill else (0.0, 0.5, 0.25, 0.75)

    def between(a, b, n, level=None):     # needle points strictly between a and b, on a staggered grid
        (xa, ya), (xb, yb) = a, b
        lo, hi = min(xa, xb) + margin, max(xa, xb) - margin
        phase = table[n % 4] * L
        xs, x = [], math.ceil((lo - phase) / L) * L + phase
        while x < hi:
            xs.append(x)
            x += L
        if xb < xa:
            xs.reverse()
        if level is not None:
            return [(x, level) for x in xs]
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
            n = 2 * min(k, k2) + 1 if twill else 2 * k + 1       # the pass between rows k and k2
            pts += between(b, a2, n, (y + y2) / 2 if flat else None) + [a2]
        elif len(rows) > 1:
            # last row: one more return pass, half a row further on, so the section ends at full
            # density and no thin seam shows where the next section starts
            a2 = (a[0], y + (y - rows[i - 1][1]) / 2)
            n = (2 * k + 1 if y > rows[i - 1][1] else 2 * k - 1) if twill else 2 * k + 1
            pts += between(b, a2, n, a2[1] if flat else None) + [a2]
    return pts
''')
rep("            pts = unrot(section_points(s, L, top, left))\n", "            pts = unrot(section_points(s, L, top, left, mark))\n")
rep("        pts = unrot(section_points(sections[i], L, top, left))\n", "        pts = unrot(section_points(sections[i], L, top, left, mark))\n")

# ---------------------------------------------------------------- rule 5a: the speck floor
rep('        if part and part["area"] >= 0.25:\n', '        if part and part["area"] >= V["floor"]:\n')
rep("        area = m.sum() / PPM ** 2\n        if area < 0.25:\n            continue\n",
    "        area = m.sum() / PPM ** 2\n        if area < V[\"floor\"]:\n            continue\n")

# ---------------------------------------------------------------- rule 5b: sew short moves; (tour: bseq's T)
rep('''    def route(self, a, b):
        if dist(a, b) < 0.3:
            return [b]
        h, w = self.cost.shape''', '''    def route(self, a, b):
        if dist(a, b) < 0.3:
            return [b]
        if dist(a, b) <= V["join"]:
            JOINS.append([-1, [float(a[0]), float(a[1])], [float(b[0]), float(b[1])]])
            return [b]
        h, w = self.cost.shape''')
rep('''            for poly in mask_to_polys(grown, off):
                if poly.area < 0.25:
                    continue
                b = blob_satin(poly, fab) if c["area"] < 120 else None
                blocks.extend(b or tatami(poly, angle, fab))
        blocks = [b for b in blocks if len(b) > 1]
        if blocks:
            items.append(blocks)
    return items
''', '''            parts = []
            for poly in mask_to_polys(grown, off):
                if poly.area < 0.25:
                    continue
                b = blob_satin(poly, fab) if c["area"] < 120 else None
                got = b or tatami(poly, angle, fab)
                blocks.extend(got)
                parts.append([x for x in got if len(x) > 1])
            parts = [p for p in parts if p]
            if V["tour"] and len(parts) > 1:
                items.extend(parts)
                continue
        blocks = [b for b in blocks if len(b) > 1]
        if blocks:
            items.append(blocks)
    return items
''')
rep('''        blocks = link_blocks([b for b in blocks if len(b) > 1], own, cover)
        if not blocks:
            continue
''', '''        j0 = len(JOINS)
        blocks = link_blocks([b for b in blocks if len(b) > 1], own, cover)
        for j in JOINS[j0:]:
            j[0] = len(sequence)
        if not blocks:
            continue
''')

# ---------------------------------------------------------------- rule 1: the base layer
rep('''             placement=None, thread_colours=None, text=None, bold=0.0, base_fill=True, ground=None):
    is_vector = str(image).lower().endswith(".svg")
''', '''             placement=None, thread_colours=None, text=None, bold=0.0, base_fill=True, ground=None):
    if V["base"] == "off":
        base_fill = False
    del JOINS[:], VLOG[:]
    is_vector = str(image).lower().endswith(".svg")
''')
rep('''        whole = dict(m=design, sl=(slice(0, lab.shape[0]), slice(0, lab.shape[1])), dt=None, stroke=False,
                     area=design.sum() / PPM ** 2, med=99.0, p10=99.0, p90=99.0, length=0.0)
''', '''        bm = design
        if V["base"] == "own":                       # rule 1: the base colour's own outline with what lies inside it
            bm = ndi.binary_fill_holes(lab == base) & design
            VLOG.append("base: laid on %.0f mm2 (own outline) instead of %.0f mm2 (whole design); the colour itself is %.0f mm2" % (
                bm.sum() / PPM ** 2, design.sum() / PPM ** 2, (lab == base).sum() / PPM ** 2))
        whole = dict(m=bm, sl=(slice(0, lab.shape[0]), slice(0, lab.shape[1])), dt=None, stroke=False,
                     area=bm.sum() / PPM ** 2, med=99.0, p10=99.0, p90=99.0, length=0.0)
''')
rep('''        notes.append("Base layer: %s fills the whole design; the other colours are stitched on top."
                     % colour_name(pal[base]))
''', '''        notes.append("Base layer: %s fills %s; the other colours are stitched on top."
                     % (colour_name(pal[base]), "the whole design" if V["base"] != "own" else "its own outline"))
''')

# ---------------------------------------------------------------- side files for the checker (never in the stitch plan)
rep('''    fmt = machine_format(machine)
    files = [] if is_vector else [vector.name]
''', '''    if JOINS:
        Path(str(out) + "_joins.json").write_text(json.dumps(JOINS))
    if VLOG:
        notes.extend("vstudio " + v for v in VLOG)
    fmt = machine_format(machine)
    files = [] if is_vector else [vector.name]
''')

import os
out = HERE / "engine" / "digitize.py"
out.parent.mkdir(exist_ok=True)
tmp = HERE / "engine" / "digitize.py.new"
tmp.write_text(src)
os.replace(tmp, out)                                # atomic: a run that is starting never reads half a file
print("wrote", out, len(src.splitlines()), "lines")
