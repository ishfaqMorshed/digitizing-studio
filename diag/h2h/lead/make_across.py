#!/usr/bin/env python3
"""A long, narrow fill is stitched across its narrow side (8 Dec 2026). Applies to an engine that has make_hug.py.

    .venv/bin/python diag/h2h/lead/make_across.py <source digitize.py> <target digitize.py>

Every fill of a colour took that colour's angle from FILL_ANGLES, whatever its shape. A swoosh logo at 40 mm (a
40 x 14 mm tapering band, too wide for the line rule's 2.6 mm) was filled with rows running along it: the tail
became a few long stitches twisted like a rope, the long edges were stair-stepped and the point was lost.

What a digitizer does (Hatch's own lessons: "set the stitch angle across the narrow dimension so the stitches are
short"; Wilcom: satin or a turning fill for a column): the stitches cross the shape. Rows across a narrow shape are
short, the long edges are made of row ends 0.4 mm apart (smooth, as on a satin), and a tail runs out to a point.

across_angle(): a fill at least ACROSS_MIN times longer than wide (principal axes of its mask), no wider than
ACROSS_WIDE on average, and whose outline runs along that length (ACROSS_EDGE) takes the angle across its long axis.
Compact shapes and wide fills keep the colour's angle, and so does a shape on a ground whose rows would lie along
the ground's rows (they would sink into it).
Tried on the swoosh at 40 mm with the fill forced to -45, 0, 70 and 90 degrees: along the tail it is a rope,
across it the tail is a clean taper. Nothing has been sewn; judged on the thread pictures and paint_bench.

Why the outline test (9 Dec 2026). The first version asked only for twice as long as wide. The full run over the
stored jobs showed what that does to a piece that is long only as a group: the fox's two ears are one black piece,
17 x 4 mm, so its "long axis" is the line through both ears and "across" was straight up, along each ear. Rows
that meet an edge at a small angle end in steps about 1 mm apart, and both ears came out saw-toothed; a shield cut
in two by a bar got one half upright and one half level. A column's outline runs along its length (swoosh 75%
within 30 degrees of the axis, a bar 81%, the duck's beak 63%); a group's does not (the ears 16%, the fox's body
23%). With 3 times longer than wide and half the outline along the length, the swoosh, the bar and the beak are
stitched across and the ears, the body and the shield keep the colour's angle.
"""
import sys
from pathlib import Path

src = Path(sys.argv[1]).read_text()


def rep(old, new, count=1):
    global src
    assert src.count(old) == count, (src.count(old), old[:90])
    src = src.replace(old, new)


rep('''HUG_SHARE = 0.6 ''', '''ACROSS_MIN = 3.0          # a fill at least this many times longer than wide is stitched across its narrow side ...
ACROSS_WIDE = 12.0        # mm: ... when its mean width is no more than this; wider fills keep the colour's angle
ACROSS_EDGE = 0.5         # ... and at least this share of its outline runs along its length: one column, not a group
HUG_SHARE = 0.6 ''')

rep('''def stitch_colour(comps, later, fab, angle, warnings, name, text_reset=False, ctx=None):
''', '''def across_angle(m):
    """The stitch angle a digitizer gives a long, narrow fill: across its narrow side. The rows are short, the long
    edges are made of row ends (smooth, as on a satin) and a tail runs out to a point. None for a compact or a wide
    shape and for one that is long only as a group of shapes: those keep their colour's angle."""
    ys, xs = np.nonzero(m)
    if len(xs) < 4 * PPM ** 2:                       # under 4 mm2: blob_satin's size
        return None
    x, y = xs - xs.mean(), ys - ys.mean()
    val, vec = np.linalg.eigh(np.array([[np.mean(x * x), np.mean(x * y)], [np.mean(x * y), np.mean(y * y)]]))
    if val[0] <= 0 or math.sqrt(val[1] / val[0]) < ACROSS_MIN:
        return None
    length = math.sqrt(12.0 * val[1])                # of a bar with this spread along its long axis
    if len(xs) / length / PPM > ACROSS_WIDE:
        return None
    g = cv2.GaussianBlur(np.pad(m, 8).astype(np.float32), (0, 0), 2.0)        # 0.125 mm: takes the pixel steps out
    gx, gy = cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1)
    w = np.hypot(gx, gy)                             # the outline, weighted by its length
    along = np.abs(gx * vec[0, 1] + gy * vec[1, 1]) < 0.5 * w                 # it runs within 30 degrees of the long axis
    if w[along].sum() < ACROSS_EDGE * w.sum():
        return None                                  # long only as a group (two ears, a body with limbs): not a column
    return (math.degrees(math.atan2(vec[1, 1], vec[0, 1])) + 180.0) % 180.0 - 90.0


def stitch_colour(comps, later, fab, angle, warnings, name, text_reset=False, ctx=None):
''')

rep('''        if not blocks:
            grown = (cv2.dilate(m.astype(np.uint8), ker) > 0) & (m | later[sl])
            blocks = []
            for poly in mask_to_polys(grown, off):
                if poly.area < 0.25:
                    continue
                b = blob_satin(poly, fab) if c["area"] < 120 else None
                blocks.extend(b or tatami(poly, angle, fab))
''', '''        if not blocks:
            grown = (cv2.dilate(m.astype(np.uint8), ker) > 0) & (m | later[sl])
            own = across_angle(m)                    # a long, narrow shape: rows across it, not the colour's angle
            if own is not None and ctx is not None and abs((own - ctx["ground_angle"] + 90) % 180 - 90) < LETTER_ANGLE_MIN:
                own = None                           # on a ground: rows along the ground's rows would sink into it
            blocks = []
            for poly in mask_to_polys(grown, off):
                if poly.area < 0.25:
                    continue
                b = blob_satin(poly, fab) if c["area"] < 120 else None
                blocks.extend(b or tatami(poly, angle if own is None else own, fab))
''')

Path(sys.argv[2]).write_text(src)
print("written", sys.argv[2])
