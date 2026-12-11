#!/usr/bin/env python3
"""A free shape that is one long column is stitched as a turning satin (9 Dec 2026).
Applies to an engine that has make_tidy.py.

    .venv/bin/python diag/h2h/lead/make_bands.py <source digitize.py> <target digitize.py>

Why. Every hand-digitizing lesson studied on 9 Dec 2026 (DIGITIZING_RULES.md, sources Y1 to Y24, section 0)
stitches a band - a swoosh, a tail, a ribbon, a beak, a ring, a bold curved stroke up to about 7 mm wide - as
ONE satin column whose stitches turn with the shape. The engine did that only for lines (split_comp's
leftovers) and for letters on a ground; any other shape wider than a line was a flat fill, or a straight
satin when small.

What. In stitch_colour's fill branch, a shape that would be a flat fill and that is_band accepts is given to
letter_satin (the turning-satin generator made for letters on a ground): centre line, edge walk and zig-zag
underlay out, satin back, in one path. Like a fill, the satin reaches under whatever is stitched later
(`under`). The shape stays what it was when
  - blob_satin already stitches it (small, straight across): the tulip's small petals went wrong as bands
    in the second trial;
  - is_band refuses it: it is a line, wider than BAND_MAX, short for its width (BAND_LONG), or it has
    openings other than a ring's own middle (the painted bear's pumpkin was wound round its eyes in the
    second trial);
  - it has more than BAND_CHAINS columns, or one of them is shorter than BAND_LONG times its own width
    (a wedge, an ear, a blob: nothing to turn with; the fox's ears were stitched as a bent column in the
    first trial and lost their points);
  - part of its outline is not an edge of the artwork but a cut inside its own colour (more than BAND_CUT of
    it): the piece was divided off a larger area, and a satin next to the fill of the rest shows the join
    (the painted bear's pumpkin, third trial);
  - more than BAND_SPLIT of its satin stitches would be longer than SPLIT_LEN, the length from which
    split_long divides every stitch: partly divided satin looks patchy and the shape is too wide for satin
    (the duck's tongue at 70 mm and more, its dark ground at 30 mm, the swoosh of the 100 mm sheet, third
    trial; the 40 mm swoosh has 4 % such stitches and stays satin);
  - the columns leave more than BAND_MISS of it bare, or stitch outside it (letter_satin's own checks).

Three things are new in the column itself, for bands only (letters keep their stitches):
  - ease_turn: the stitch direction may not turn faster along the column than its inside edge can follow
    (BAND_TURN). Across the centre line of a hook the stitches all aimed at the inside corner and crossed
    each other there (the swoosh, first trial). A digitizer spreads such a turn over a longer stretch with
    angle lines set round the corner; so does this.
  - one_way: an edge that still doubles back waits on the spot instead, so no two stitches cross.
  - blunt_end: a bar's square end is stitched square. Its skeleton runs into one corner of the end and the
    last stitches of the column turned askew (the badge's bar, second trial).

Elements stitched this way are of kind "satin column" (measured less their pull compensation, shown as
Satin in the app, checked by rule_check.py's line-width rule). BAND_LOG collects what was tried and what each shape measured (BAND_LAST).
How it was checked: DIGITIZING_RULES.md, section 13.
"""
import sys
from pathlib import Path

src = Path(sys.argv[1]).read_text()


def rep(old, new, count=1):
    global src
    assert src.count(old) == count, (src.count(old), old[:90])
    src = src.replace(old, new)


rep('''LETTER_SATIN = True ''', '''BAND_SATIN = True         # a free shape that is one long column (a swoosh, a tail, a ribbon) is a turning satin, as a digitizer stitches it
BAND_MAX = 7.0            # mm: the widest stroke (90th percentile along its centre line) such a shape may have; wider is a fill
BAND_LONG = 3.0           # each of its columns is at least this many times as long as it is wide: a blob, a wedge or an ear has nothing to turn with
BAND_CHAINS = 3           # at most this many columns; a shape of many arms stays a fill
BAND_MISS = 0.05          # share of the shape the columns may leave bare before it stays a fill
BAND_TURN = 0.7           # the stitch direction turns at most this share of the rate at which the stitches would pivot on the inside edge
BAND_CUT = 0.15           # share of the shape's outline that may be a cut inside its own colour: a band's edges are edges of the artwork
BAND_SPLIT = 0.05         # share of the satin stitches that may be longer than SPLIT_LEN (a few in a tight bend); more and the shape is too wide for satin
BAND_LAST = {}            # what the last shape tried as a band measured, and why it was refused (for BAND_LOG)
BAND_LOG = None           # set to a list to collect every shape tried as a band and what became of it
LETTER_SATIN = True ''')

rep('''    if c.get("small"):
        ELEMENTS[k]["kind"] = "small lettering"
''', '''    if c.get("small"):
        ELEMENTS[k]["kind"] = "small lettering"
    if c.get("satin"):
        ELEMENTS[k]["kind"] = "satin column"
''')

# ---- the column: eased stitch directions, edges that run one way only
rep('''def column_edges(a, mask, off, step=0.03):
''', '''def ease_turn(r, nrm, step):
    """Stitch directions along a band that turn no faster than its inside edge can follow.
    Straight across the centre line, the stitches of a hook all aim at the inside corner and cross one
    another there. A digitizer lays slanted angle lines so the turn is spread over a longer stretch: the
    direction follows the centre line's own, but turns at most BAND_TURN / half-width per mm (less where
    the stitches already lean), taken half before the bend and half after it."""
    th = np.unwrap(np.arctan2(nrm[:, 1], nrm[:, 0]))
    n = len(th)
    h = np.maximum(r[:, 2], 0.3)
    e = th
    for _ in range(2):
        cap = step * BAND_TURN * np.cos(np.clip(e - th, -1.2, 1.2)) ** 2 / h
        f, b = th.copy(), th.copy()
        for i in range(1, n):
            f[i] = f[i - 1] + min(max(th[i] - f[i - 1], -cap[i]), cap[i])
        for i in range(n - 2, -1, -1):
            b[i] = b[i + 1] + min(max(th[i] - b[i + 1], -cap[i]), cap[i])
        e = (f + b) / 2
    return np.stack([np.cos(e), np.sin(e)], axis=1)


def is_band(c, m, same=None):
    """Is this free shape a band: a ribbon, or a ring with an open middle? It is not a line (those are stitched
    along their centre line already), its strokes are no wider than BAND_MAX, its centre line is long for its
    width, it has no openings other than a ring's own middle (a face with eyes is a fill, not columns wound
    round each eye), and its outline is an edge of the artwork: a piece cut out of a larger area of its own
    colour (`same`: the pixels of this thread) is part of that area, and stays a fill like the rest of it."""
    BAND_LAST.clear()
    if c["stroke"] or c["p90"] > BAND_MAX or c["length"] < BAND_LONG * c["p90"]:
        BAND_LAST["why"] = "not long and narrow"
        return False
    holes, n = ndi.label(ndi.binary_fill_holes(m) & ~m)
    if n:
        big = np.bincount(holes.ravel())[1:] / PPM ** 2
        big = big[big >= 0.5]                          # pinholes are closed by letter_satin
        if len(big) > 1 or (len(big) == 1 and 2 * math.sqrt(float(big[0]) / math.pi) < c["p90"]):
            BAND_LAST["why"] = "openings"
            return False                               # a ring is at least as open as its band is wide
    if same is not None:
        rim = ndi.binary_dilation(m, iterations=2) & ~m
        BAND_LAST["cut"] = float((rim & same[c["sl"]]).sum()) / max(1, int(rim.sum()))
        if BAND_LAST["cut"] > BAND_CUT:
            BAND_LAST["why"] = "cut out of its own colour"
            return False
    return True


def blunt_end(a, m, off, at_start):
    """A band that ends blunt (a bar's square or slanted end): its skeleton runs out into one corner of the
    end, and a column laid along that turns its last stitches askew. The centre line (x, y, half-width) is
    taken back to where the band has its full width and run on straight to the edge. An end that runs out
    to a point is left alone: the column follows it. Returns (centre line, change in the index of its points)."""
    b = a if at_start else a[::-1]
    body = float(np.median(b[:, 2]))
    if b[0, 2] < 0.45 * body:
        return a, 0
    full = np.flatnonzero(b[:, 2] >= 0.97 * body)
    if not len(full) or full[0] == 0 or len(b) - full[0] < 8:
        return a, 0
    k = int(full[0])
    if float(np.hypot(*np.diff(b[:k + 1, :2], axis=0).T).sum()) > 2.5 * body + 1.0:
        return a, 0
    c = extend_tip(a[k:] if at_start else a[:len(a) - k], m, off, at_start)
    return c, (len(c) - len(a)) if at_start else 0


def one_way(E, O):
    """Edge E of a column (one needle point per row; O is the other edge) made to run one way only:
    where it doubles back along the column it waits at the furthest point it had reached, so the
    stitches fan from that point instead of crossing."""
    mid = (E + O) / 2
    t = np.gradient(mid, axis=0)
    t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
    pos = np.concatenate([[0.0], np.cumsum((np.diff(E, axis=0) * t[:-1]).sum(axis=1))])
    held = pos < np.maximum.accumulate(pos) - 1e-9
    if not held.any():
        return E
    return E[np.maximum.accumulate(np.where(held, 0, np.arange(len(pos))))]


def column_edges(a, mask, off, step=0.03, ease=False):
''')
rep('''    nrm = np.stack([-t[:, 1], t[:, 0]], axis=1)
    tmax = np.clip(LETTER_REACH[0] * r[:, 2] + LETTER_REACH[1], 1.0, MAX_SATIN / 2 + 0.5)
''', '''    nrm = np.stack([-t[:, 1], t[:, 0]], axis=1)
    if ease:
        nrm = ease_turn(r, nrm, step)
    tmax = np.clip(LETTER_REACH[0] * r[:, 2] + LETTER_REACH[1], 1.0, MAX_SATIN / 2 + 0.5)
''')

# ---- letter_satin: also for a free band
rep('''def letter_satin(m, fab, off, spacing, facing=None):
''', '''def letter_satin(m, fab, off, spacing, facing=None, band=False, under=None):
''')
rep('''    chains, at = letter_chains(m, dt, off)
    if not chains:
        return None
    pull, bold = fab["pull"], fab.get("bold", 0.0)
''', '''    chains, at = letter_chains(m, dt, off)
    if not chains:
        return None
    if band:                                         # a free shape: only true columns, each long for its width, are satin
        BAND_LAST["why"] = "columns"
        if len(chains) > BAND_CHAINS:
            return None
        for C in chains:
            run = float(np.hypot(*np.diff(C["a"][:, :2], axis=0).T).sum())
            if run < BAND_LONG * float(np.percentile(2 * C["a"][:, 2], 90)):
                return None
        for ci, C in enumerate(chains):              # a blunt end is stitched square, not into one of its corners
            for side in (0, 1):
                if not C["free"][side]:
                    continue
                a2, moved = blunt_end(C["a"], m, off, side == 0)
                if a2 is C["a"]:
                    continue
                C["a"] = a2
                if moved:
                    C["stops"] = [(i + moved, nd, kd) for i, nd, kd in C["stops"]]
                    for nd in at:
                        at[nd] = [(c, i + moved if c == ci else i, kd) for c, i, kd in at[nd]]
    ref = m if under is None else under              # the shape with its lap under what is stitched later
    pull, bold = fab["pull"], fab.get("bold", 0.0)
''')
rep('''            E = column_edges(whole(ci), m, off)
''', '''            E = column_edges(whole(ci), m, off, ease=band)
''')
rep('''        mk = m
        if over:
            blk = np.zeros(m.shape, bool)
            for cj in over:
                blk |= blocked(cj)
            mk = m & ~blk
        E, top = column_edges(back, mk, off), []
''', '''        mk = ref
        if over:
            blk = np.zeros(m.shape, bool)
            for cj in over:
                blk |= blocked(cj)
            mk = ref & ~blk
        E, top = column_edges(back, mk, off, ease=band), []
''')
rep('''                L = r[s2, :2] + nrm[s2] * (left[s2] + cl)[:, None]
                R = r[s2, :2] - nrm[s2] * (right[s2] + cr)[:, None]
                top = zigzag(L, R, spacing)
''', '''                L = r[s2, :2] + nrm[s2] * (left[s2] + cl)[:, None]
                R = r[s2, :2] - nrm[s2] * (right[s2] + cr)[:, None]
                if band:
                    L, R = one_way(L, R), one_way(R, L)
                    sides.append((L, R))
                top = zigzag(L, R, spacing)
''')
rep('''    spill = ((cov > 0) & ~ndi.binary_dilation(m, iterations=int(0.6 * PPM))).sum() / max(1, m.sum())
''', '''    spill = ((cov > 0) & ~ndi.binary_dilation(ref, iterations=int(0.6 * PPM))).sum() / max(1, m.sum())
''')
rep('''    if miss > LETTER_MISS or spill > LETTER_SPILL:
        return None
    return uncovered_patches(m, tops, fab, off) + blocks
''', '''    if band:
        # satin has a longest stitch (SPLIT_LEN). A few longer ones in a tight bend are divided like any long
        # stitch; when many would be, the shape is too wide for satin and stays a fill.
        ln = np.concatenate([np.hypot(*np.diff(np.asarray(b, float), axis=0).T) for b in tops])
        run = lambda E: float(np.hypot(*np.diff(E, axis=0).T).sum())
        BAND_LAST.update(miss=float(miss), spill=float(spill), over=float((ln > SPLIT_LEN).mean()), longest=float(ln.max()),
                         fan=min(min(run(L), run(R)) / max(run(L), run(R), 1e-6) for L, R in sides) if sides else 1.0)
        BAND_LAST["why"] = ("too wide for satin" if BAND_LAST["over"] > BAND_SPLIT else
                            "columns leave it bare" if miss > BAND_MISS else "columns outside it" if spill > LETTER_SPILL else "")
        if BAND_LAST["why"]:
            return None
    if miss > (BAND_MISS if band else LETTER_MISS) or spill > LETTER_SPILL:
        return None
    return uncovered_patches(m, tops, fab, off) + blocks
''')
rep('''    done, tops = [False] * len(chains), []
''', '''    done, tops, sides = [False] * len(chains), [], []
''')

# ---- stitch_colour: what would be a flat fill is tried as a band first
rep('''            blocks = []
            for poly in mask_to_polys(grown, off):
                if poly.area < 0.25:
                    continue
                b = blob_satin(poly, fab) if c["area"] < 120 else None
                blocks.extend(b or tatami(poly, angle if own is None else own, fab))
''', '''            polys = [poly for poly in mask_to_polys(grown, off) if poly.area >= 0.25]
            quick = [blob_satin(poly, fab) if c["area"] < 120 else None for poly in polys]   # small and straight: satin straight across
            blocks = []
            if BAND_SATIN and polys and not all(quick):
                if is_band(c, m, same):
                    # it would be a flat fill, and it is one long column: satin that turns with the shape, edge to
                    # edge (a digitizer's column tool). Like the fill, it reaches under what is stitched later.
                    blocks = letter_satin(m, fab, off, fab["spacing"], band=True, under=grown) or []
                if BAND_LOG is not None:
                    BAND_LOG.append(dict(BAND_LAST, colour=name, area=c["area"], med=c["med"], p90=c["p90"], length=c["length"], satin=bool(blocks)))
                if blocks:
                    c["satin"] = True
            if not blocks:
                for poly, b in zip(polys, quick):
                    blocks.extend(b or tatami(poly, angle if own is None else own, fab))
''')

rep('''def stitch_colour(comps, later, fab, angle, warnings, name, text_reset=False, ctx=None):
''', '''def stitch_colour(comps, later, fab, angle, warnings, name, text_reset=False, ctx=None, same=None):
''')
rep('''        items = stitch_colour(pcomps, later, fab, angle, warnings, name, bool(text), ctx)
''', '''        items = stitch_colour(pcomps, later, fab, angle, warnings, name, bool(text), ctx, same=lab == ci)
''')

Path(sys.argv[2]).write_text(src)
print("written", sys.argv[2])
