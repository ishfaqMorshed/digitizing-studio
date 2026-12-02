#!/usr/bin/env python3
"""Apply the four fixes that passed the independent re-check (diag/h2h/verify, checker vstudio, "safe" set) to an
engine file. The same edits must apply to engines/satin (-> engines/flatfix) and later to engines/paint.

    .venv/bin/python diag/h2h/lead/make_flatfix.py <source digitize.py> <target digitize.py>

  1. Even fill texture: needle offsets step a quarter stitch from pass to pass, by the pass's place in the shape,
     and the return pass runs parallel to the rows, half a row spacing on (top layer only).
  2. Two thread colours closer than 12 CIE Lab units are one thread (the tiger's page white next to its cream).
  3. The base layer is laid inside the base colour's own outline, not under the whole design.
  4. White ink on a transparent picture: a solid opaque area of the border colour is ink, thin fringes stay background.
Every edit is asserted, so the script fails loudly on a source it does not fit.
"""
import sys
from pathlib import Path

src = Path(sys.argv[1]).read_text()


def rep(old, new, count=1):
    global src
    assert src.count(old) == count, (src.count(old), old[:90])
    src = src.replace(old, new)


# ------------------------------------------------------------------ constants
rep('''def merge_fringe_colours(lab, pal, max_dist=110):''', '''NEAR_THREAD_DE = 12.0   # CIE Lab units: two thread colours closer than this are one thread. Set on the tiger, whose white
                        # page (253,251,248) survived as a second white 8.5 Lab from the cream (244,238,221) and cost 127
                        # trims; checked on 16 designs and the 12 flat-guard cases (diag/h2h/verify, checker vstudio).


def merge_fringe_colours(lab, pal, max_dist=110):''')

# ------------------------------------------------------------------ fix 2: near-identical threads are one thread
rep('''def separate_colours(rgb, alpha):''', '''def lab_of(c):
    """One RGB colour as CIE Lab (L 0-100)."""
    v = cv2.cvtColor(np.uint8([[np.clip(np.round(c), 0, 255)]]), cv2.COLOR_RGB2LAB)[0, 0].astype(np.float32)
    return np.array([v[0] * 100.0 / 255.0, v[1] - 128.0, v[2] - 128.0])


def merge_near_colours(lab, pal, limit=NEAR_THREAD_DE):
    """Two palette colours closer than `limit` CIE Lab units are one thread: the smaller joins the larger.
    Counted on the design only (background pixels are already BG)."""
    count = [int((lab == k).sum()) for k in range(len(pal))]
    remap = list(range(len(pal)))
    for k in sorted(range(len(pal)), key=lambda i: count[i]):
        near = [j for j in range(len(pal)) if j != k and remap[j] == j and count[j] >= count[k] and count[j] > 0
                and np.linalg.norm(lab_of(pal[k]) - lab_of(pal[j])) < limit]
        if near:
            remap[k] = max(near, key=lambda j: count[j])
    for k in range(len(pal)):
        while remap[remap[k]] != remap[k]:
            remap[k] = remap[remap[k]]
    keep = [k for k in range(len(pal)) if remap[k] == k]
    if len(keep) == len(pal):
        return lab, pal
    index = {k: i for i, k in enumerate(keep)}
    out = lab.copy()
    for k in range(len(pal)):
        out[lab == k] = index[remap[k]]
    return out, pal[keep]


def separate_colours(rgb, alpha):''')

# ------------------------------------------------------------------ fix 4: white ink on a transparent picture
rep('''    if counts.max() > 0.6 * border.size:
        b = vals[counts.argmax()]
        cc, _ = ndi.label(lab == b)
        edge = np.unique(np.concatenate([cc[0], cc[-1], cc[:, 0], cc[:, -1]]))
        bg |= np.isin(cc, edge[edge > 0])
    lab = lab.copy()
    lab[bg] = BG
    return lab, pal''', '''    if counts.max() > 0.6 * border.size:
        b = vals[counts.argmax()]
        cc, _ = ndi.label(lab == b)
        edge = np.unique(np.concatenate([cc[0], cc[-1], cc[:, 0], cc[:, -1]]))
        page = np.isin(cc, edge[edge > 0])
        if bg.mean() > 0.05:
            # a transparent picture: its background is already gone, so a SOLID opaque area of the border colour
            # (white ink such as a snow cap) is ink; only thin opaque fringes of that colour stay background
            opaque = (lab == b) & (alpha >= 0.5)
            r = max(2, int(round(0.008 * max(lab.shape))))
            core = ndi.binary_erosion(opaque, iterations=r)
            if core.any():
                page &= ~(ndi.binary_dilation(core, iterations=r + 1) & opaque)
        bg |= page
    lab = lab.copy()
    lab[bg] = BG
    return merge_near_colours(lab, pal)''')

# ------------------------------------------------------------------ fix 1: even fill texture
rep('''def section_points(sec, L, from_top, from_left):
    """Tatami: a forward pass along each row, then a return pass slanting to the start of the next
    row. Passes share their end points, so there are no tiny turn stitches, and the thread lies
    twice per row spacing."""
    rows = sec if from_top else sec[::-1]
    margin = 0.8

    def between(a, b, n):                 # needle points strictly between a and b, on a staggered grid
        (xa, ya), (xb, yb) = a, b
        lo, hi = min(xa, xb) + margin, max(xa, xb) - margin
        phase = (0.0, 0.5, 0.25, 0.75)[n % 4] * L''', '''def section_points(sec, L, from_top, from_left, top=False):
    """Tatami: a forward pass along each row, then a return pass to the start of the next row. Passes share
    their end points, so there are no tiny turn stitches, and the thread lies twice per row spacing.
    Top layer (top=True): the needle offset steps a quarter stitch from pass to pass, counted by the pass's
    place in the shape and not by the sewing direction, and the return pass runs parallel to the rows, half a
    row spacing on. That gives the even twill of the hand-digitized reference instead of a pitted brick pattern
    (checked: same stitches and trims on 16 designs, diag/h2h/verify, checker vstudio)."""
    rows = sec if from_top else sec[::-1]
    margin = 0.8
    table = (0.0, 0.25, 0.5, 0.75) if top else (0.0, 0.5, 0.25, 0.75)

    def between(a, b, n, level=None):     # needle points strictly between a and b, on a staggered grid
        (xa, ya), (xb, yb) = a, b
        lo, hi = min(xa, xb) + margin, max(xa, xb) - margin
        phase = table[n % 4] * L''')
rep('''        if xb < xa:
            xs.reverse()
        return [(x, ya + (yb - ya) * (x - xa) / (xb - xa)) for x in xs]''', '''        if xb < xa:
            xs.reverse()
        if level is not None:
            return [(x, level) for x in xs]
        return [(x, ya + (yb - ya) * (x - xa) / (xb - xa)) for x in xs]''')
rep('''        if i + 1 < len(rows):
            _, y2, x02, x12 = rows[i + 1]
            a2 = (x02, y2) if from_left else (x12, y2)
            pts += between(b, a2, 2 * k + 1) + [a2]
        elif len(rows) > 1:
            # last row: one more return pass, half a row further on, so the section ends at full
            # density and no thin seam shows where the next section starts
            a2 = (a[0], y + (y - rows[i - 1][1]) / 2)
            pts += between(b, a2, 2 * k + 1) + [a2]''', '''        if i + 1 < len(rows):
            k2, y2, x02, x12 = rows[i + 1]
            a2 = (x02, y2) if from_left else (x12, y2)
            n = 2 * min(k, k2) + 1 if top else 2 * k + 1     # the pass between rows k and k2
            pts += between(b, a2, n, (y + y2) / 2 if top else None) + [a2]
        elif len(rows) > 1:
            # last row: one more return pass, half a row further on, so the section ends at full
            # density and no thin seam shows where the next section starts
            a2 = (a[0], y + (y - rows[i - 1][1]) / 2)
            n = (2 * k + 1 if y > rows[i - 1][1] else 2 * k - 1) if top else 2 * k + 1
            pts += between(b, a2, n, a2[1] if top else None) + [a2]''')
rep('''            pts = unrot(section_points(s, L, top, left))''', '''            pts = unrot(section_points(s, L, top, left, bool(mark)))''')
rep('''        pts = unrot(section_points(sections[i], L, top, left))''', '''        pts = unrot(section_points(sections[i], L, top, left, bool(mark)))''')

# ------------------------------------------------------------------ fix 3: base layer inside its own outline
rep('''        whole = dict(m=design, sl=(slice(0, lab.shape[0]), slice(0, lab.shape[1])), dt=None, stroke=False,
                     area=design.sum() / PPM ** 2, med=99.0, p10=99.0, p90=99.0, length=0.0)''', '''        own = ndi.binary_fill_holes(lab == base) & design     # its own outline with what lies inside it, not the
        whole = dict(m=own, sl=(slice(0, lab.shape[0]), slice(0, lab.shape[1])), dt=None, stroke=False,   # whole design
                     area=own.sum() / PPM ** 2, med=99.0, p10=99.0, p90=99.0, length=0.0)''')
rep('''        notes.append("Base layer: %s fills the whole design; the other colours are stitched on top."
                     % colour_name(pal[base]))''', '''        notes.append("Base layer: %s fills its own outline; the other colours inside it are stitched on top."
                     % colour_name(pal[base]))''')

Path(sys.argv[2]).write_text(src)
print("written", sys.argv[2])
