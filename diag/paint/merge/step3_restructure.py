#!/usr/bin/env python3
"""Merge step 3, one-off: turn the two pasted prototype blocks of engines/paint/digitize.py (state after step 2,
kept as diag/paint/merge/digitize_after_step2.py) into ONE block for painted artwork. Asserted anchors only.

    python diag/paint/merge/step3_restructure.py

  - separate_colours() goes back to the current engine's text (the 'stats' hook fed the two-measure detector);
  - from paint-colour stay: the three-measure detector, the loader, the palette and their constants
    (paintc_lab / PAINTC_* get their plain names back, the paint-layers namesakes are removed);
  - removed as unused: paint_vote, paint_specks, paint_lines, paint_separate and their nine constants
    (paint-colour's cleaning and outline stage), paint_detect, the stand-in paint_colours and their seven
    constants (paint-layers), and the 8-bit paint_lab;
  - new: paint_colours() = loader + palette + nearest thread, the first half of stage 1."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
target = ROOT / "engines" / "paint" / "digitize.py"
src = target.read_text()
satin = (ROOT / "engines" / "satin" / "digitize.py").read_text()


def cut(text, a, b):
    """text[a:b] by two anchors that each occur exactly once."""
    assert text.count(a) == 1 and text.count(b) == 1, (text.count(a), a[:50], text.count(b), b[:50])
    return text[text.index(a):text.index(b)]


def swap(text, old, new):
    assert text.count(old) == 1, (text.count(old), old[:80])
    return text.replace(old, new)


# 1. separate_colours as in the current engine
src = swap(src, cut(src, "def separate_colours(", "def to_work_resolution("), cut(satin, "def separate_colours(", "def to_work_resolution("))

# 2. the kept functions of paint-colour, under their plain names
keep = {}
for name, nxt in (("paint_rgb", "def paint_measure("), ("paint_measure", "def paint_load("), ("paint_load", "def paint_palette("),
                  ("paint_palette", "def paint_nearest("), ("paint_nearest", "def paint_vote(")):
    t = cut(src, "def %s(" % name, nxt)
    for old, new in (("paintc_lab", "paint_lab"), ("PAINTC_FLAT_MAX", "PAINT_FLAT_MAX"), ("PAINTC_FIT_MAX", "PAINT_FIT_MAX")):
        t = t.replace(old, new)
    keep[name] = t
keep["paint_room"] = cut(src, "def paint_room(", "def paint_detect(")
consts = cut(src, "# What can be stitched at all:\n", "# Orders that are too small (most often a size typed in cm or inches):\n")
room = cut(src, "# Orders that are too small (most often a size typed in cm or inches):\n", "\n\ndef paint_lab(pal):")

head = '''# ================================================================= painted artwork
# Everything from here to "end of painted artwork" is the path for painted artwork (textured, many shades of
# one hue). It joins two prototypes: the detector, the loader and the thread palette of "paint-colour" and the
# stitch plan of "paint-layers", with the corrections two reviewers asked for. A flat-colour logo never
# reaches any of it: paint_measure() only reads the picture, and the two places in digitize() that call this
# block are marked "painted artwork". Nothing here has been sewn: every number needs a sew-out. Colour
# distances are CIE Lab (L 0-100), sizes are millimetres; "muuu" is the painted test piece at 127 mm.
#
# Recognising painted artwork (from the artwork alone, no option):
PAINT_FLAT_MAX = 0.52      # artwork can be 'painted' only if under this share of its pixels is flat (3x3 range of 18 or less, as separate_colours counts them). Measured: flat logos 0.64-0.92, painted pieces 0.16-0.41
PAINT_FIT_MAX = 0.74       # ... and under this share of its pixels lies within 30 RGB units of the palette detect_palette() finds. Measured: flat logos 0.83-0.97, painted pieces 0.51-0.65
PAINT_KEPT_MAX = 0.42      # ... and under this share of its contrast (sum of luminance gradients) survives the blur below. Measured: flat logos 0.59-0.86 (also as 150-600 px or JPEG q40 copies), painted pieces 0.09-0.26 (also as 500-2000 px copies)
PAINT_KEPT_BLUR = 0.004    # that blur, Gaussian sigma as a share of the design's longer side: edges of flat shapes survive it, brush and print texture does not
PAINT_BAND = 0.05          # a decision this close under any of the three limits is flagged 'marginal' on the worksheet (the nearest test input, the title alone, is 0.093 under the second limit)
# Thread colours:
PAINT_BG_DE = 6.0          # Lab distance: in a picture without transparency, pixels this close to the border colour and connected to the border are background
PAINT_VIEW = 0.20          # mm, Gaussian sigma of the blur under which colours are read: half a thread width, so every pixel takes the colour a thread lying there would have to show
PAINT_SAMPLE = 150000      # pixels of the design the thread colours are worked out on (every n-th pixel of a larger design)
PAINT_SEEDS = 24           # clusters the artwork's colours are first sorted into, before near shades are merged
PAINT_MAX_THREADS = 12     # most thread colours a design may use (a 12-needle machine)
PAINT_MERGE_DE = 17.0      # Lab distance (lightness counted at PAINT_L_WEIGHT) under which two colours are one thread. On the test piece 11 leaves 11 threads and 17 leaves 10 (the browns go from four to three) with the same colour error and fewer trims
PAINT_L_WEIGHT = 0.7       # weight of a lightness difference when shades are merged: two shades of one hue merge before two hues do, which keeps small strong colours (leaves, tongues)
PAINT_MIN_COLOUR = 15.0    # mm2, a colour covering less than this is not worth a thread change and goes to its nearest neighbour
''' + room + '''
''' + consts + '''

def paint_lab(rgb):
    """RGB (0-255, any shape ending in 3) -> CIE Lab as float32 (L 0-100): colour distances are measured in it."""
    a = np.ascontiguousarray(np.clip(np.asarray(rgb, np.float32) / 255.0, 0, 1)).reshape(-1, 1, 3)
    return cv2.cvtColor(a, cv2.COLOR_RGB2Lab).reshape(np.shape(rgb))


''' + keep["paint_rgb"] + keep["paint_measure"] + keep["paint_load"] + keep["paint_palette"] + keep["paint_nearest"] + keep["paint_room"] + '''def paint_colours(path, width_mm, height_mm):
    """Stage 1 for painted artwork, first half: the drawing in thread colours, as (label map at PPM pixels per
    mm of the ordered size, palette as RGB). Every pixel of the design takes the thread nearest to its colour
    as seen at viewing distance (PAINT_VIEW). Nothing is simplified here: paint_simplify does that next, and
    the stitch plan measures texture on this map."""
    rgb, design = paint_load(path, width_mm, height_mm)
    paint_room(design)
    w = design.astype(np.float32)
    view = cv2.GaussianBlur(rgb * w[..., None], (0, 0), PAINT_VIEW * PPM) / np.maximum(
        cv2.GaussianBlur(w, (0, 0), PAINT_VIEW * PPM), 1e-3)[..., None]                    # blurred inside the design only
    px = paint_lab(view)[design]
    step = max(1, len(px) // PAINT_SAMPLE)
    cen = paint_palette(px[::step], step / PPM ** 2)
    near = paint_nearest(px, cen)
    used = np.unique(near)                           # a thread may lose its last pixel when the centres settle
    lab = np.full(design.shape, BG, np.int32)
    lab[design] = np.searchsorted(used, near)
    return lab, paint_rgb(cen[used])


'''
src = swap(src, cut(src, "# ----------------------------------------------------------------- paint-colour: the colour model for complex artwork",
                    "def paint_merge_small(lab, n):"), head)
src = swap(src, "# ================================================================= end of paint-layers", "# ================================================================= end of painted artwork")

# 3. the stage-1 hook
src = swap(src, '''    paint = None                                 # paint-layers hook: set in stage 1 when the artwork is complex
''', '''    paint = None                                 # painted artwork: set in stage 1 when the artwork is painted, not flat
''')
src = swap(src, cut(src, "        pm = paint_measure(rgb, alpha)               # judgeB probe", "        else:\n            lab0, pal0 = separate_colours(rgb, alpha)"),
           '''        pm = paint_measure(rgb, alpha)               # painted artwork: recognised from the artwork alone; a flat logo goes on exactly as before
        if pm["painted"]:
            lab0, pal0 = paint_colours(image, width_mm, height_mm)
            paint = dict(pm, drawn=lab0)                 # the drawing before simplification: where it is texture
            lab0 = paint_simplify(lab0, pal0)
''')
src = swap(src, "    if paint:                                    # paint-layers hook: complex artwork has its own stitch plan",
           "    if paint:                                    # painted artwork has its own stitch plan")
src = swap(src, "from scipy.spatial import cKDTree            # paint-layers hook: nearest needle point for a side trip",
           "from scipy.spatial import cKDTree            # painted artwork: nearest needle point for a side trip")
compile(src, str(target), "exec")
target.write_text(src)
print("restructured:", len(src.splitlines()), "lines")
