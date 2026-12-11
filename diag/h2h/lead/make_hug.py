#!/usr/bin/env python3
"""A solid shape's own edge is not a line (8 Dec 2026). Applies to an engine that already has make_stagefix.py.

    .venv/bin/python diag/h2h/lead/make_hug.py <source digitize.py> <target digitize.py>

split_comp() opens a shape with a disc to find its solid part and keeps a long, even leftover as a line (a tail, a
whisker, an outline joined to a blob). The disc grows with the shape (0.9 x its median width), so on a big compact
shape it shaves the lobes: on an apple logo at 40 mm the crescent between the opened body and the real outline
(about 1.2 mm wide, 14 mm long) passed as a line and was stitched as a satin column on top of the fill, along its
bottom edge and bulging past it. On the same logo at 12 mm the leftover became "small lettering" along the top.
A digitizer would never cut a lobe off a solid shape: one object, one fill.

A real line joins the solid at its end, so it touches the solid over about its own width. What the opening shaved
off lies against the solid along its whole length. hugs(): a leftover that touches the solid over more than HUG_SHARE
of its own length is the solid's edge and stays with it.

Nothing has been sewn; checked on the pictures and against the artwork (paint_bench).
"""
import sys
from pathlib import Path

src = Path(sys.argv[1]).read_text()


def rep(old, new, count=1):
    global src
    assert src.count(old) == count, (src.count(old), old[:90])
    src = src.replace(old, new)


rep('''STUB_ASPECT = 4.0 ''', '''HUG_SHARE = 0.6           # a split-off leftover that touches the solid over more than this share of its own length is the solid's edge, not a line
STUB_ASPECT = 4.0 ''')

rep('''    solid = ndi.binary_dilation(thick, iterations=int(0.5 * PPM)) & m
    rest = m & ~ndi.binary_dilation(thick, iterations=int(0.3 * PPM))
    lbl, _ = ndi.label(rest, structure=np.ones((3, 3)))
    out = []
''', '''    solid = ndi.binary_dilation(thick, iterations=int(0.5 * PPM)) & m
    rest = m & ~ndi.binary_dilation(thick, iterations=int(0.3 * PPM))
    rim = ndi.binary_dilation(thick, iterations=int(0.3 * PPM) + 2)       # the solid and two pixels past the cut
    lbl, _ = ndi.label(rest, structure=np.ones((3, 3)))
    out = []
''')

rep('''            if line and is_linework(line) and line["length"] >= 5.0:
                line["sl"], line["stroke"] = fs, True
                out.append(line)
                continue
        solid[s2] |= piece
''', '''            if line and (piece & rim[s2]).sum() / 2.0 / PPM > HUG_SHARE * line["length"]:
                line = None                          # it lies against the solid along its length: the solid's own edge
            if line and is_linework(line) and line["length"] >= 5.0:
                line["sl"], line["stroke"] = fs, True
                out.append(line)
                continue
        solid[s2] |= piece
''')

Path(sys.argv[2]).write_text(src)
print("written", sys.argv[2])
