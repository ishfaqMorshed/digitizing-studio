#!/usr/bin/env python3
"""Fixes found on the Westshore Wolves cap order (2 Dec 2026). Applies to an engine that already has the four checked
fixes and the small-lettering change (make_flatfix.py, make_smalltext.py).

    .venv/bin/python diag/h2h/lead/make_wolffix.py <source digitize.py> <target digitize.py>

  1. Transparent artwork: only a thin anti-aliasing edge (ALPHA_FRINGE_PX) of the border colour next to the clear
     background is background. The solid-core test used a radius of 0.8 % of the picture (44 px on the 5,542 px wolf),
     which cut the logo's 1 mm white border into fragments.
  2. A colour that only forms thin bands is merged into another only when it is a near shade of it (FRINGE_DE in Lab)
     or a blend of it and a third colour. The RGB limit of 110 merged the wolf's green stripe, eyes and tongue into navy.
  3. Small lettering: only pieces with even strokes (letters) take the clean centre-line path. Fur tufts taper to a
     point and keep their satin; on the wolf the path had turned them into thin lines.
  4. One small-lettering warning per colour, with the range of letter heights.
"""
import sys
from pathlib import Path

src = Path(sys.argv[1]).read_text()


def rep(old, new, count=1):
    global src
    assert src.count(old) == count, (src.count(old), old[:90])
    src = src.replace(old, new)


# ------------------------------------------------------------------ constants
rep('''NEAR_THREAD_DE = 12.0   # CIE Lab units''', '''ALPHA_FRINGE_PX = 3     # source pixels: on a transparent picture, opaque pixels of the hidden background colour this close
                        # to the clear background are its anti-aliased edge; anything wider (a logo's white border, a snow
                        # cap) is ink. The wolf's white border is about 70 px wide, anti-aliasing 1-2 px.
FRINGE_DE = 30.0        # CIE Lab units: a colour that only forms thin bands is merged into a colour this close to it ...
FRINGE_BLEND = 20.0     # ... or into one of two colours it lies between (within this RGB distance of the line joining
                        # them): an anti-aliased edge. A distinct colour in thin bands (the wolf's green stripe, 53 Lab from
                        # the nearest navy) is a colour of its own.
NEAR_THREAD_DE = 12.0   # CIE Lab units''')

# ------------------------------------------------------------------ 2. fringe merge only for near shades and blends
rep('''        others = [j for j in range(len(pal)) if j != k and remap[j] == j and count[j] > count[k]]
        if others:
            j = min(others, key=lambda i: np.linalg.norm(pal[k] - pal[i]))
            if np.linalg.norm(pal[k] - pal[j]) < max_dist:
                remap[k] = j''', '''        others = [j for j in range(len(pal)) if j != k and remap[j] == j and count[j] > count[k]]
        for j in sorted(others, key=lambda i: np.linalg.norm(pal[k] - pal[i])):   # nearest first
            if np.linalg.norm(pal[k] - pal[j]) >= max_dist:
                break
            if fringe_of(pal, k, j):
                remap[k] = j
                break''')
rep('''def merge_fringe_colours(lab, pal, max_dist=110):''', '''def fringe_of(pal, k, j):
    """Can thin colour k be an edge of colour j: a near shade of it, or a blend of it and some third colour?"""
    if np.linalg.norm(lab_of(pal[k]) - lab_of(pal[j])) < FRINGE_DE:
        return True
    a, c = np.asarray(pal[j], float), np.asarray(pal[k], float)
    for i in range(len(pal)):
        if i in (k, j):
            continue
        b = np.asarray(pal[i], float)
        ab = b - a
        t = float(np.dot(c - a, ab) / max(np.dot(ab, ab), 1e-9))
        if 0.1 < t < 0.9 and np.linalg.norm(a + t * ab - c) < FRINGE_BLEND:
            return True
    return False


def merge_fringe_colours(lab, pal, max_dist=110):''')

# ------------------------------------------------------------------ 1. transparent artwork: thin anti-aliased edge only
rep('''            opaque = (lab == b) & (alpha >= 0.5)
            r = max(2, int(round(0.008 * max(lab.shape))))
            core = ndi.binary_erosion(opaque, iterations=r)''', '''            opaque = (lab == b) & (alpha >= 0.5)
            r = ALPHA_FRINGE_PX
            core = ndi.binary_erosion(opaque, iterations=r)''')

# ------------------------------------------------------------------ 3. letters only: even strokes
rep('''SMALL_SPECK = 0.04  # mm2, a piece of a small letter smaller than this is a speck of the trace, not stitched''',
    '''SMALL_SPECK = 0.04  # mm2, a piece of a small letter smaller than this is a speck of the trace, not stitched
SMALL_EVEN = 0.45   # a letter's strokes are even: the thin end of its stroke widths (10th percentile along the centre
                    # line) is at least this share of the typical width. Measured: letters 0.5-1.0 (FQS tagline 0.6-1.0,
                    # the frog's ATM 0.5-0.75, WESTSHORE 0.9); fur tufts and spikes, which taper to a point, 0.1-0.4''')
rep('''        letters.append((piece, max(bw, bh) / P))                # a letter's height is its longer side
    heights = [h for _, h in letters]''', '''        dtp = ndi.distance_transform_edt(piece)
        w = dtp[skeletonize(piece)]
        even = w.size > 0 and np.percentile(w, 10) >= SMALL_EVEN * max(np.median(w), 1e-6)
        letters.append((piece, max(bw, bh) / P, even))          # a letter's height is its longer side
    if not letters or sum(e for _, _, e in letters) <= len(letters) / 2:
        return None                                          # tapering shapes (fur, spikes) are not lettering
    letters = [(p, h) for p, h, _ in letters]
    heights = [h for _, h in letters]''')

# ------------------------------------------------------------------ 4. one warning per colour
rep('''                how = ("narrow satin along each letter's centre line" if n_satin and not n_run else
                       "a fine double run along each letter's centre line" if n_run and not n_satin else
                       "narrow satin or, where the strokes are thinner than %.2f mm, a fine double run" % SMALL_SATIN)
                warnings.add("%s: fine lettering or detail about %.1f mm tall, under the %.0f mm that embroidery sews "
                             "legibly; stitched as %s. Use 60 wt thread and a small needle. For full letters order the "
                             "design about %.1f times larger." % (name, tall, LEGIBLE_MM, how, LEGIBLE_MM / max(tall, 0.1))
                             if tall < LEGIBLE_MM else
                             "%s: fine lettering or detail is stitched as %s; use 60 wt thread and a small needle, and "
                             "check legibility." % (name, how))''', '''                small_seen.append((tall, n_satin, n_run))''')
rep('''    r = int(round(fab["overlap"] * PPM))
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    items = []
    for c in comps:''', '''    r = int(round(fab["overlap"] * PPM))
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    items, small_seen = [], []
    for c in comps:''')
rep('''        blocks = [b for b in blocks if len(b) > 1]
        if blocks:
            items.append(blocks)
    return items


def reset_text(''', '''        blocks = [b for b in blocks if len(b) > 1]
        if blocks:
            items.append(blocks)
    if small_seen:                                   # one warning for all the small lettering of this colour
        lo, hi = min(t for t, _, _ in small_seen), max(t for t, _, _ in small_seen)
        n_satin, n_run = sum(s for _, s, _ in small_seen), sum(r for _, _, r in small_seen)
        how = ("narrow satin along each letter's centre line" if n_satin and not n_run else
               "a fine double run along each letter's centre line" if n_run and not n_satin else
               "narrow satin or, where the strokes are thinner than %.2f mm, a fine double run" % SMALL_SATIN)
        size = "about %.1f mm" % hi if hi - lo < 0.3 else "%.1f to %.1f mm" % (lo, hi)
        if lo < LEGIBLE_MM:
            warnings.add("%s: lettering %s tall, under the %.0f mm that embroidery sews legibly; stitched as %s. Use "
                         "60 wt thread and a small needle. For full letters order the design about %.1f times larger."
                         % (name, size, LEGIBLE_MM, how, LEGIBLE_MM / max(lo, 0.1)))
        else:
            warnings.add("%s: small lettering stitched as %s; use 60 wt thread and a small needle, and check "
                         "legibility." % (name, how))
    return items


def reset_text(''')

# ------------------------------------------------------------------ 5. square stroke ends: both arms of the end fork off
rep('''        for _ in range(3):                                   # serif twigs and corner spurs off, at most three rounds
            nbrs, branches = _trace(skel)''', '''        skel = end_forks(skel, dt, P)                        # a square stroke end: its stem runs straight to the end
        for _ in range(3):                                   # serif twigs and corner spurs off, at most three rounds
            nbrs, branches = _trace(skel)''')
rep('''                        ext = np.append(a[end, :2] + d / L * (0.5 if satin else 0.8) * dt[node] / P, a[end, 2])''',
    '''                        ext = np.append(a[end, :2] + d / L * 0.85 * dt[node] / P, a[end, 2])''')
rep('''def small_letter_runs(c, fab, force=False):''', '''def end_forks(skel, dt, P):
    """The centre line of a square stroke end forks into two short arms running into its corners (a Y). Where a
    junction has exactly two such free arms and one stem, both arms short (under 2.5 half-widths + 0.2 mm), opening
    40-150 degrees and centred on the stem's own direction, both arms are taken off: the stem then runs straight on
    to the end of the stroke. A real arm (the arm of an r, a K's leg) is off to one side of the stem and stays."""
    nbrs, branches = _trace(skel)
    at = defaultdict(list)                           # junction -> [(free arm?, pixels from the junction outward)]
    for path in branches:
        for a, b, pp in ((path[0], path[-1], path), (path[-1], path[0], path[::-1])):
            if len(nbrs[b]) >= 3:
                at[b].append((len(nbrs[a]) == 1, pp[::-1]))
    length = lambda q: float(np.hypot(*np.diff(np.array(q, float), axis=0).T).sum()) / P

    def heading(q, reach):
        q = np.array(q, float)
        L = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(q, axis=0).T))]) / P
        d = q[min(len(q) - 1, int(np.searchsorted(L, reach)))] - q[0]
        n = float(np.hypot(*d))
        return d / n if n > 0 else None
    out = skel.copy()
    for j, arms in at.items():
        free = [q for f, q in arms if f]
        stem = [q for f, q in arms if not f]
        if len(free) != 2 or len(stem) != 1:
            continue
        hw = dt[j] / P
        if any(length(q) > 2.5 * hw + 0.2 for q in free):
            continue
        d1, d2, d3 = heading(free[0], 99), heading(free[1], 99), heading(stem[0], max(1.0, 2 * hw))
        if d1 is None or d2 is None or d3 is None:
            continue
        opening = math.degrees(math.acos(float(np.clip(np.dot(d1, d2), -1, 1))))
        mid = d1 + d2
        if not 40 <= opening <= 150 or np.hypot(*mid) < 1e-6:
            continue
        mid = mid / np.hypot(*mid)
        if math.degrees(math.acos(float(np.clip(np.dot(mid, -d3), -1, 1)))) <= 30:
            for q in free:
                for px in q[1:]:
                    out[px] = False
    return skeletonize(out) if (out != skel).any() else skel


def small_letter_runs(c, fab, force=False):''')

# ------------------------------------------------------------------ 6. small letters with strokes of 0.9 mm and more too
rep('''            small = None
            if fine and not text_reset:''', '''            small = None
            if (fine or (c["length"] < 20 and not key)) and not text_reset:   # a letter-sized piece (the wolf's H: 1.0 mm strokes)''')

# ------------------------------------------------------------------ 7. judge 'even strokes' on the cleaned centre line
rep('''        dtp = ndi.distance_transform_edt(piece)
        w = dtp[skeletonize(piece)]
        even = w.size > 0 and np.percentile(w, 10) >= SMALL_EVEN * max(np.median(w), 1e-6)
        letters.append((piece, max(bw, bh) / P, even))          # a letter's height is its longer side
    if not letters or sum(e for _, _, e in letters) <= len(letters) / 2:
        return None                                          # tapering shapes (fur, spikes) are not lettering
    letters = [(p, h) for p, h, _ in letters]
    heights = [h for _, h in letters]''', '''        dt = ndi.distance_transform_edt(piece)
        skel = letter_skeleton(piece, dt, P)                 # forks and serif twigs off: they run into corners
        w = dt[skel]
        even = w.size > 0 and np.percentile(w, 10) >= SMALL_EVEN * max(np.median(w), 1e-6)
        letters.append((piece, max(bw, bh) / P, even, dt, skel))   # a letter's height is its longer side
    if not letters or sum(e for _, _, e, _, _ in letters) <= len(letters) / 2:
        return None                                          # tapering shapes (fur, spikes) are not lettering
    heights = [h for _, h, _, _, _ in letters]''')
rep('''    for piece, tall in letters:
        step = float(np.clip(tall / 6.0, SMALL_RUN_MIN, SMALL_RUN))
        dt = ndi.distance_transform_edt(piece)
        skel = skeletonize(piece)
        skel = end_forks(skel, dt, P)                        # a square stroke end: its stem runs straight to the end
        for _ in range(3):                                   # serif twigs and corner spurs off, at most three rounds
            nbrs, branches = _trace(skel)
            if len(branches) <= 1:
                break
            cut = False
            for path in branches:
                for a, b, pp in ((path[0], path[-1], path), (path[-1], path[0], path[::-1])):
                    if len(nbrs[a]) == 1 and len(nbrs[b]) >= 3:
                        length = float(np.hypot(*np.diff(np.array(pp, float), axis=0).T).sum()) / P
                        if length < SMALL_SERIF + dt[b] / P:
                            for q in pp[:-1]:
                                skel[q] = False
                            cut = True
            if not cut:
                break
            skel = skeletonize(skel)
        nbrs, branches = _trace(skel)''', '''    for piece, tall, _, dt, skel in letters:
        step = float(np.clip(tall / 6.0, SMALL_RUN_MIN, SMALL_RUN))
        nbrs, branches = _trace(skel)''')
rep('''def small_letter_runs(c, fab, force=False):''', '''def letter_skeleton(piece, dt, P):
    """A small letter's centre line: square-end forks off (end_forks), then serif twigs and corner spurs (an end
    twig shorter than SMALL_SERIF plus the half-width at its junction), at most three rounds."""
    skel = end_forks(skeletonize(piece), dt, P)
    for _ in range(3):
        nbrs, branches = _trace(skel)
        if len(branches) <= 1:
            break
        cut = False
        for path in branches:
            for a, b, pp in ((path[0], path[-1], path), (path[-1], path[0], path[::-1])):
                if len(nbrs[a]) == 1 and len(nbrs[b]) >= 3:
                    length = float(np.hypot(*np.diff(np.array(pp, float), axis=0).T).sum()) / P
                    if length < SMALL_SERIF + dt[b] / P:
                        for q in pp[:-1]:
                            skel[q] = False
                        cut = True
        if not cut:
            break
        skel = skeletonize(skel)
    return skel


def small_letter_runs(c, fab, force=False):''')

# ------------------------------------------------------------------ 8. no 4 mm gate; letter height = its box's short side
# Checked on FQS at 99 mm (4.3 mm tagline, the case the gate protected): the clean centre-line satin is as good or more
# even; and the wolf's H (3.8 x 4.1 mm) was kept off the clean path only because its box is wider than tall.
rep('''    if not heights or (not force and float(np.median(heights)) >= LEGIBLE_MM):
        return None                                          # letters big enough for satin keep the satin path''',
    '''    if not heights:
        return None''')
rep('''        letters.append((piece, max(bw, bh) / P, even, dt, skel))   # a letter's height is its longer side''',
    '''        tall = max(bw, bh) if max(bw, bh) >= 2 * min(bw, bh) else min(bw, bh)   # an I is tall; an H or M as tall as wide
        letters.append((piece, tall / P, even, dt, skel))''')

# ------------------------------------------------------------------ 9. outside the tested cases, compare coverage
# The tested cases (thin strokes under LEGIBLE_MM: the frog's ATM, the FQS tagline) keep the clean centre line. Any other
# piece takes it only if it covers the drawn shape at least as well as the usual stitches: the wolf's H does (the usual
# path drew it as a dash and a hook), the frog's wavy foot at 50 mm does not (a centre-line satin loses its scallops).
rep('''                if as_run or min(bw, bh) / PPM < LEGIBLE_MM:
                    small = small_letter_runs(c, fab, as_run)
            if small:''', '''                if as_run or min(bw, bh) / PPM < LEGIBLE_MM:
                    small = small_letter_runs(c, fab, as_run)
                    if small and not (fine and (as_run or float(np.median(small[1])) < LEGIBLE_MM)):
                        usual = stroke_stitches(m, c["dt"], fab, as_run, fine, 0.25 if fine else MIN_OUTLINE / 2, off)
                        if usual and plan_cover(m, small[0], off) < plan_cover(m, usual, off) - SMALL_COVER_TOL:
                            small = None
            if small:''')
rep('''def letter_skeleton(piece, dt, P):''', '''SMALL_COVER_TOL = 0.02  # share of the drawn shape: the clean centre line may cover this much less than the usual stitches


def plan_cover(m, blocks, off):
    """Share of mask m (working grid, its top-left at pixel off) that stitches `blocks` (mm) cover, each stitch drawn
    0.4 mm wide and the gaps between neighbouring rows closed."""
    canvas = np.zeros(m.shape, np.uint8)
    for b in blocks:
        if len(b) > 1:
            q = np.round(np.asarray(b, float) * PPM - [off[1], off[0]]).astype(np.int32)
            cv2.polylines(canvas, [q], False, 1, thickness=max(1, int(round(0.4 * PPM))))
    r = max(1, int(round(0.2 * PPM)))
    canvas = cv2.morphologyEx(canvas, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1)))
    return float((canvas.astype(bool) & m).sum()) / max(1, int(m.sum()))


def letter_skeleton(piece, dt, P):''')

Path(sys.argv[2]).write_text(src)
print("written", sys.argv[2])
