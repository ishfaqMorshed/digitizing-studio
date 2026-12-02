"""Graft paint-layers into a copy of the engine.

    python diag/paint/paint-layers/patch1.py [source digitize.py] [target digitize.py]

Default: engines/satin/digitize.py -> engines/paint-layers/digitize.py. The source is never changed. It inserts the
block diag/paint/paint-layers/paint_block.py before digitize() and adds the five hooks (one import, two in
separate_colours, three in digitize); every anchor is asserted, so a source that has drifted fails loudly instead of
being patched wrongly."""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
SOURCE = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "engines/satin/digitize.py"
TARGET = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "engines/paint-layers/digitize.py"
src = SOURCE.read_text()

# ---- hook 1: separate_colours reports the two detector measurements -------------------------------------
a = '''def separate_colours(rgb, alpha):
    """Return (label map at source resolution, palette). Anti-aliased edge pixels take the
    label of the nearest solid pixel so they never become phantom colours."""
'''
b = '''def separate_colours(rgb, alpha, stats=None):
    """Return (label map at source resolution, palette). Anti-aliased edge pixels take the
    label of the nearest solid pixel so they never become phantom colours.
    stats (paint-layers hook): a dict that receives the measurements paint_detect() reads."""
'''
assert a in src
src = src.replace(a, b)
a = '''    lab = lab.copy()
    lab[bg] = BG
    return lab, pal


def to_work_resolution'''
b = '''    if stats is not None:                           # paint-layers hook: nothing above is changed by it
        stats.update(flat_share=float(flat[~bg].mean()) if (~bg).any() else 1.0,
                     palette_fit=float((d.min(axis=2)[~bg] < 30).mean()) if (~bg).any() else 1.0)
    lab = lab.copy()
    lab[bg] = BG
    return lab, pal


def to_work_resolution'''
assert a in src
src = src.replace(a, b)

a = "from scipy import ndimage as ndi\n"
b = "from scipy import ndimage as ndi\nfrom scipy.spatial import cKDTree            # paint-layers hook: nearest needle point for a side trip\n"
assert a in src
src = src.replace(a, b, 1)

# ---- the paint block, inserted before digitize() ---------------------------------------------------------
block = (ROOT / "diag/paint/paint-layers/paint_block.py").read_text()
a = '''def digitize(image, out, width_mm=None, height_mm=None, machine=None, software=None, fabric=None,
             placement=None, thread_colours=None, text=None, bold=0.0, base_fill=True, ground=None):
'''
assert a in src
src = src.replace(a, block + "\n\n" + a)

# ---- hook 2: stage 1 switches itself to the paint colours --------------------------------------------------
a = '''        rgb, alpha = load_image(image)
        lab0, pal0 = separate_colours(rgb, alpha)
        vector = Path(str(out) + "_vector.svg")
'''
b = '''        rgb, alpha = load_image(image)
        seen = {}
        lab0, pal0 = separate_colours(rgb, alpha, seen)
        paint = paint_detect(seen)                   # paint-layers hook: complex artwork is recognised from the artwork alone
        if paint:
            lab0, pal0 = paint_colours(image, width_mm, height_mm)
            paint.update(drawn=lab0, drawn_pal=pal0)     # the drawing before simplification: where it is texture
            lab0 = paint_simplify(lab0, pal0)
        vector = Path(str(out) + "_vector.svg")
'''
assert a in src
src = src.replace(a, b)
a = '''    warnings, notes = set(), []
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
'''
b = '''    warnings, notes = set(), []
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    paint = None                                 # paint-layers hook: set in stage 1 when the artwork is complex
'''
assert a in src
src = src.replace(a, b)

# ---- hook 3: stage 2 hands complex artwork to paint_plan ---------------------------------------------------
a = '''    target = lab.copy()                          # the artwork exactly as drawn, for the match report
    lab = clean_tails(lab, len(pal), pal)

    ground_of, fill_colour, hosts_mask = {}, set(), [None]    # ground label -> its record from find_grounds
'''
b = '''    target = lab.copy()                          # the artwork exactly as drawn, for the match report
    if paint:                                    # paint-layers hook: complex artwork has its own stitch plan
        sequence, seq_ci = paint_plan(lab, pal, fab, warnings, notes, paint)
        return paint_finish(image, out, vector, is_vector, sequence, seq_ci, pal, lab, target, machine, software,
                            fabric, placement, fab, notes, warnings)
    lab = clean_tails(lab, len(pal), pal)

    ground_of, fill_colour, hosts_mask = {}, set(), [None]    # ground label -> its record from find_grounds
'''
assert a in src
src = src.replace(a, b)
TARGET.write_text(src)
print("patched", len(src.splitlines()), "lines ->", TARGET)
