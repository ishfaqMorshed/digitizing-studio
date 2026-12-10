#!/usr/bin/env python3
"""Flecks thinner than the thread are left out; a move under 1.5 mm is not trimmed (8 Dec 2026).
Applies to an engine that has make_tips.py.

    .venv/bin/python diag/h2h/lead/make_tidy.py <source digitize.py> <target digitize.py>

1. On the angry duck at 40 mm five flecks of a shade colour, each about 0.3 mm2 and 0.25 mm wide (thinner than the
   0.4 mm thread), were stitched as objects of their own: 7 to 14 stitches and a trim each, outline accuracy 0 to 30 %.
   The rule every source gives for a small design is to simplify: a digitizer does not make an object of something a
   needle cannot draw. too_thin() now also drops a piece that is not a line, is under SLIVER_MM2 and is narrower than
   the thread. A dot with real width (a full stop, a nostril: 0.8 mm2, 0.56 mm wide) is kept.
   A fleck that is left out is no detail to keep a hole open for (9 Dec 2026): the fill round it runs across it, as
   it does under a detail that is stitched later. Without that the first version left hundreds of pinholes in the
   bear illustration's fills, which broke the solid areas up into loose strands (chest patch a third smaller).
2. link_blocks() trimmed every move it could not hide under stitching, however short: the duck had trims on moves of
   0.6, 0.9, 1.0 and 1.3 mm. A trim there leaves two thread ends and two tie-offs within a millimetre. The trade rule:
   a move that short is stitched as a connector (Wilcom trims above 2 mm; one guide says never under 1.2 mm).
   A move under NO_TRIM (1.5 mm) is now one stitch.

Nothing has been sewn.
"""
import sys
from pathlib import Path

src = Path(sys.argv[1]).read_text()


def rep(old, new, count=1):
    global src
    assert src.count(old) == count, (src.count(old), old[:90])
    src = src.replace(old, new)


rep('''TIP_FLOOR = 0.5 ''', '''SLIVER_MM2 = 1.0          # a piece under this size and narrower than the thread is nothing a needle can draw: left out
NO_TRIM = 1.5             # mm: a move shorter than this is one stitch, not a trim
TIP_FLOOR = 0.5 ''')

rep('''def too_thin(x, on=False):
''', '''def fleck(x):
    """Not a line, under SLIVER_MM2 and narrower than the thread: nothing a needle can draw."""
    return not x["stroke"] and x["area"] < SLIVER_MM2 and x["med"] < THREAD


def too_thin(x, on=False):
''')

rep('''    there all but specks are kept."""
    if on:
''', '''    there all but specks are kept. A fleck (see fleck) is left out wherever it lies."""
    if fleck(x):
        return True
    if on:
''')

# a fleck that is left out is remembered, so that the fill round it can run across it
rep('''def analyse_colour(lab, ci, fillable=None, hosts=None, whole=False):
    """Split one colour into the pieces to stitch and measure each one.
''', '''def analyse_colour(lab, ci, fillable=None, hosts=None, whole=False, flecks=None):
    """Split one colour into the pieces to stitch and measure each one. flecks: a list that takes the flecks left out.
''')
rep('''            if not too_thin(x, on):
                comps.append(x)
    return comps
''', '''            if not too_thin(x, on):
                comps.append(x)
            elif flecks is not None and fleck(x):
                flecks.append(x)
    return comps
''')
rep('''    def analyse_all(fillable=None):
        out = {}
''', '''    flecks = [np.zeros(lab.shape, bool)]             # the flecks the last analysis left out (see fleck)

    def analyse_all(fillable=None):
        out, left = {}, []
''')
rep('''                c = analyse_colour(lab, ci, fillable(ci) if fillable else None, hosts_mask[0], ci in fill_colour)
                if c:
                    out[ci] = c
        return out
''', '''                c = analyse_colour(lab, ci, fillable(ci) if fillable else None, hosts_mask[0], ci in fill_colour, left)
                if c:
                    out[ci] = c
        flecks[0] = paste(lab.shape, left)
        return out
''')
# a hole is filled over where its detail is stitched later, or is a fleck that is not stitched at all
rep('''        comps = analyse_all(lambda ci: paste(lab.shape, [x for _, c in prev[first.get(ci, len(prev)) + 1:] for x in c]))
''', '''        comps = analyse_all(lambda ci, gone=flecks[0]: gone | paste(lab.shape, [x for _, c in prev[first.get(ci, len(prev)) + 1:] for x in c]))
''')

rep('''        link = lk.route(out[-1][-1], b[0])
        if link is None:
            out.append(b)
        else:
            out[-1] = out[-1] + link[:-1] + b
''', '''        link = lk.route(out[-1][-1], b[0])
        if link is None and dist(out[-1][-1], b[0]) < NO_TRIM:
            out[-1] = out[-1] + b                    # too short a move to trim: one stitch joins the two
        elif link is None:
            out.append(b)
        else:
            out[-1] = out[-1] + link[:-1] + b
''')

Path(sys.argv[2]).write_text(src)
print("written", sys.argv[2])
