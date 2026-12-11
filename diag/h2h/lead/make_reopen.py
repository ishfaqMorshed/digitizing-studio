#!/usr/bin/env python3
"""Details stitched over by later line work (8 Dec 2026). Applies to an engine that already has make_texture.py.

    .venv/bin/python diag/h2h/lead/make_reopen.py <source digitize.py> <target digitize.py>

The angry duck at 40 mm lost the whites of both eyes: 9.1 % of the design was the wrong colour against the artwork
(paint_bench), while the vector was exact. The whites were stitched, then covered.

The hole rule says: a hole stays open where the detail inside it is stitched earlier, and is filled over where the
detail is stitched later, on top. "Later" was measured from the colour's FIRST pass. Black has two passes on the duck:
solid shapes early (pass 3 of 10) and line work last (pass 10). White comes fourth, so the black face outline had its
eye holes filled as if white went on top of it, and was then stitched last, over the whites (11.1 mm2) and part of an
orange detail (1.8 mm2). The engine's own check saw it (12.9 mm2 buried), repeated the same decision three times and
gave up.

  1. When the three rounds end with stitching still buried, the rule is held piece by piece (reopen_buried): a patch
     that a piece covers and that is stitched BEFORE the piece is taken out of it, and what is left is split again as
     any shape is. The outline then runs round the detail. A design the three rounds settle is not touched at all.
     Only a detail that covers its own shape counts (a fill or a satin, covers()): a hairline sewn as run stitch
     would leave its patch bare, so the later thread stays over it. And only a patch of REOPEN_MIN (1 mm2) or more:
     a smaller one is a speck of a few stitches.
  2. The main body of a re-opened piece is kept even when it is now under the hairline limit: it was being stitched
     before. (The limit, applied afresh, dropped a 79 mm2 line network on a painted bear whose median width fell
     from 0.53 to 0.49 mm once its filled patches were taken out.)
     Measured on that bear at 50 mm (an 8-colour poster of the artwork, fur texture; wrong colour / bare fabric,
     scored against the poster with paint_bench): before 29.3 % / 17.2 %; every patch opened and the limit applied
     afresh 33.2 % / 20.2 %; with the two tests above 29.1 % / 17.2 %. The duck: 9.1 % -> 7.6 % wrong, same 37 trims.
     All simulated: nothing has been sewn.
  3. The worksheet says which colour was opened and by how much.
  4. too_thin() holds the "too thin to stitch" test that analyse_colour applied inline, so both use one copy.
"""
import sys
from pathlib import Path

src = Path(sys.argv[1]).read_text()


def rep(old, new, count=1):
    global src
    assert src.count(old) == count, (src.count(old), old[:90])
    src = src.replace(old, new)


# ------------------------------------------------------------------ 4. one copy of the hairline test
rep('''        for x in split_comp(m, sl, lab.shape):
            if on:                                   # the ground shows where a hairline is not stitched, so keep all but specks
                x["on_ground"] = True
                hair = x["stroke"] and (x["p90"] < 0.25 or (x["p90"] < KEY_SATIN_OFF and x["length"] < 3))
            else:
                hair = x["stroke"] and x["med"] < (0.5 if x["length"] >= 20 else 0.32)
            if not hair:
                comps.append(x)
    return comps
''', '''        for x in split_comp(m, sl, lab.shape):
            if on:
                x["on_ground"] = True
            if not too_thin(x, on):
                comps.append(x)
    return comps
''')

# ------------------------------------------------------------------ 1, 2. the hole rule, piece by piece
rep('''def analyse_colour(lab, ci, fillable=None, hosts=None, whole=False):
''', '''def too_thin(x, on=False):
    """A line too thin to stitch. on: it sits on a ground; the ground shows where a hairline is not stitched, so
    there all but specks are kept."""
    if on:
        return x["stroke"] and (x["p90"] < 0.25 or (x["p90"] < KEY_SATIN_OFF and x["length"] < 3))
    return x["stroke"] and x["med"] < (0.5 if x["length"] >= 20 else 0.32)


def covers(x):
    """The piece is stitched to cover its shape: a fill or a satin. A line under the satin limit is run stitch along
    its centre (stitch_colour's as_run), which covers nothing."""
    return not x["stroke"] or x["med"] >= (MIN_SATIN if x["length"] < 20 else 0.7)


REOPEN_MIN = 1.0          # mm2: a covered patch smaller than this stays covered: a speck of a few stitches, not a detail


def reopen_buried(passes, lab, threads):
    """The hole rule, held piece by piece: a fill may run under another colour's detail only where that detail is
    stitched later, on top. Where a piece covers a shape that is stitched BEFORE it, the covered patch is taken out of
    the piece and what is left is split again as any shape is. threads: the thread of each label.
    Returns (passes, [(label of the piece, labels uncovered, mm2)])."""
    sewn = np.zeros(lab.shape, bool)                 # every earlier piece that covers its shape, on its own colour
    out, log = [], []
    for ci, c in passes:
        same = [cj for cj, t in enumerate(threads) if t == threads[ci]]
        kept = []
        for x in c:
            over = None
            if not (x.get("ground") or x.get("whole")):      # a ground and its letters are laid out on purpose
                lbl, k = ndi.label(x["m"] & sewn[x["sl"]] & ~np.isin(lab[x["sl"]], same))
                if k:
                    size = np.bincount(lbl.ravel())
                    over = np.isin(lbl, [j for j in range(1, k + 1) if size[j] >= REOPEN_MIN * PPM ** 2])
            if over is None or not over.any():
                kept.append(x)
                continue
            on, parts = bool(x.get("on_ground")), []
            lbl, _ = ndi.label(x["m"] & ~over, structure=np.ones((3, 3)))
            for j, s2 in enumerate(ndi.find_objects(lbl), 1):
                pm, fs = recrop(lbl[s2] == j, s2, x["sl"], lab.shape)
                if pm.sum() >= 0.25 * PPM ** 2:
                    parts.extend(split_comp(pm, fs, lab.shape))
            main = max(parts, key=lambda y: y["area"], default=None)
            for y in parts:
                if on:
                    y["on_ground"] = True
                if y["stroke"] and x.get("outer"):
                    y["outer"] = True
                if y is main or not too_thin(y, on):         # the main body was being stitched: it stays, however thin
                    kept.append(y)
            log.append((ci, sorted(set(lab[x["sl"]][over].tolist())), over.sum() / PPM ** 2))
        for x in kept:
            if covers(x):
                sewn[x["sl"]] |= x["m"] & np.isin(lab[x["sl"]], same)
        if kept:
            out.append((ci, kept))
    return out, log


def analyse_colour(lab, ci, fillable=None, hosts=None, whole=False):
''')

rep('''        if buried <= 0.5 * PPM ** 2:                 # under half a mm2 of earlier stitching lies under a later fill
            break
    if not passes:
''', '''        if buried <= 0.5 * PPM ** 2:                 # under half a mm2 of earlier stitching lies under a later fill
            break
    else:
        # Three rounds and a fill still runs over stitching. The holes of a colour are decided for its FIRST pass; a
        # colour with a second, later pass (solid shapes early, line work last) has that line work filled over details
        # stitched in between (the duck: the black face outline, stitched last, over the whites of the eyes). So the
        # rule is held piece by piece: a covered patch that is stitched before the piece is opened again.
        passes, opened = reopen_buried(passes, lab, [thr(i) for i in range(len(pal))])
        for n in range(len(passes) - 1, 0, -1):      # a pass that emptied leaves its neighbours side by side: one pass
            (ca, a), (cb, b) = passes[n - 1], passes[n]
            if thr(ca) == thr(cb) and (ca in ground_of) == (cb in ground_of):
                passes[n - 1:n + 1] = [(ca, a + b)]
        for ci in dict.fromkeys(ci for ci, _, _ in opened):      # and the worksheet says so
            under = dict.fromkeys(colour_name(pal[cj]) for cc, cjs, _ in opened if cc == ci for cj in cjs)
            notes.append("Details kept: %s runs round the %s details that are stitched before it (%.1f mm2), not over them."
                         % (colour_name(pal[ci]), " and ".join(under), sum(a for cc, _, a in opened if cc == ci)))
    if not passes:
''')

Path(sys.argv[2]).write_text(src)
print("written", sys.argv[2])
