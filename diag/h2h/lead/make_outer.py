#!/usr/bin/env python3
"""A long outline round the outside of a design is a satin border, even or not (9 Dec 2026).
Applies to an engine that has make_ontop.py.

    .venv/bin/python diag/h2h/lead/make_outer.py <source digitize.py> <target digitize.py>

Why. split_comp() keeps a thin leftover of a large shape as a line (satin along its centre) when it is under
1.2 mm wide, or up to 3 mm wide and of even width (90th percentile of its width at most 1.3 times the median).
Anything else goes back into the fill of the large shape. The even-width test is there for letters and flames,
which swell and pinch. It also caught the black outline round the duck's hair tufts, which tapers into its
spikes (1.3 to 1.4 times): a satin border at 40 mm (1.1 mm wide), a ragged strip of fill at 70 mm in the
installed engine (1.6 mm), and with the edge fix (make_fringe.py), which gives the outline its true width,
a ragged strip at 50 mm (1.4 mm) and by a hair's breadth a satin at 70 mm. The same outline flipped from size to
size. A digitizer stitches a border as satin at all of these sizes.

What. is_border(): a leftover that is long (20 mm and at least 5 times its width), at most BORDER_MAX (4 mm)
wide, whose width varies by at most BORDER_EVEN (1.6) and that has the page along it (35 % of what touches it,
the measure build_passes uses for `outer`) is a line. build_passes then stitches it last, as the border it is.
4 mm, not the 3 mm of a line inside a design: 1.6 x 4 mm keeps the widest stitch of the border under the 6.8 mm
at which satin is split (SPLIT_LEN). The first version kept 3 mm, and the 90 mm duck showed what that cost: with
its true width (3.3 mm) the black rim outside the grey keyline went back into the fill and the shield's edge
was the stepped ends of the fill rows, where the installed engine had (by the accident of the grey edge strips)
a satin border. With 4 mm it is one satin border round the shield and the tufts, stitched last.
Which rim is a leftover at all depends on size too: up to about 85 mm the duck's keyline is thin enough for the
black ground to run under it (fill_thin_holes, 2.6 mm), so rim and ground are one fill and only the outline
round the tufts is a border; above that the keyline cuts the rim off and the rim is the border. The widths are
absolute, so they still end somewhere (4 mm: the duck's rim at about 109 mm); the evenness limit is a ratio.
A scan of every stored job and test case (border_scan.py: which leftovers lie between 3 and 4 mm and pass the
other tests) found the 90 mm and 100 mm duck and nothing else, so nothing else moves with the wider limit.
How it was checked: DIGITIZING_RULES.md, section 13.
"""
import sys
from pathlib import Path

src = Path(sys.argv[1]).read_text()


def rep(old, new, count=1):
    global src
    assert src.count(old) == count, (src.count(old), old[:90])
    src = src.replace(old, new)


rep('''def is_linework(c):
''', '''PAGE = [None]             # the page (no ink) of the design being analysed, on the canvas: is_border looks at it
BORDER_EVEN = 1.6         # a border's width may vary this much (90th percentile over median); an even line is held to 1.3
BORDER_MAX = 4.0          # mm: the widest border (median width) stitched as satin along its centre; an even line inside a design is held to 3


def is_border(c, m, sl):
    """A long stroke with the page along it runs round the outside of the design: a border. A digitizer stitches a
    border as satin, also where it swells and tapers (the outline round the duck's hair tufts). `m` is the stroke
    on its own cut-out `sl` of the canvas."""
    page = PAGE[0]
    if page is None or c["length"] < 20 or c["length"] < 5 * c["med"] or c["med"] > BORDER_MAX or c["p90"] > BORDER_EVEN * c["med"]:
        return False
    ring = ndi.binary_dilation(m, iterations=3) & ~m
    return bool(ring.any() and page[sl][ring].mean() >= 0.35)


def is_linework(c):
''')

rep('''            if line and is_linework(line) and line["length"] >= 5.0:
''', '''            if line and (is_linework(line) or is_border(line, pm, fs)) and line["length"] >= 5.0:
''')

rep('''    lab = clean_tails(lab, len(pal), pal)

    ground_of, fill_colour, hosts_mask = {}, set(), [None]''', '''    lab = clean_tails(lab, len(pal), pal)
    PAGE[0] = lab == BG

    ground_of, fill_colour, hosts_mask = {}, set(), [None]''')

Path(sys.argv[2]).write_text(src)
print("written", sys.argv[2])
