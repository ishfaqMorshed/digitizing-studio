"""Are the label maps and palettes out of separate_colours bit-identical to the baseline on the three
benchmark sources?  identity.py <engine>   (exit code 1 when any differs)"""
import sys; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from p1b_common import *
base, new = load("engines/baseline"), load(sys.argv[1])
bad = 0
for n, p in (("saints", "samples/saints_input.png"), ("bull", "samples/bull_input.png"), ("frog", "samples/frog_input.webp")):
    rgb, alpha = base.load_image(str(ROOT/p))
    a, pa = base.separate_colours(rgb, alpha); b, pb = new.separate_colours(rgb, alpha)
    same = a.shape == b.shape and len(pa) == len(pb) and bool((a == b).all()) and bool(np.array_equal(pa, pb))
    bad += not same
    extra = "" if same else "  pixels differing %d, palettes %s vs %s" % (int((a != b).sum()) if a.shape == b.shape else -1, [fmt(c) for c in pa], [fmt(c) for c in pb])
    print("%-7s label map and palette bit-identical to baseline: %s (%d vs %d colours)%s" % (n, same, len(pa), len(pb), extra))
sys.exit(1 if bad else 0)
