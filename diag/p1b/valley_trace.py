"""Every valley decision detect_palette takes, with its margin.  valley_trace.py <engine> <image> [<image> ...]
Prints: seed colour, bin colour, RGB distance, counts (seed / bin / half-way), ratio, decision."""
import sys; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from p1b_common import *
dg = load(sys.argv[1])
orig = dg._valley_ratio
for path in sys.argv[2:]:
    rgb, alpha = dg.load_image(str(ROOT/path)); flat = flat_mask(rgb)
    log = []
    def traced(px, a, b):
        r = orig(px, a, b); log.append((a.copy(), b.copy(), r, dg._peak_count(px, a), dg._peak_count(px, b), dg._peak_count(px, (a + b)/2))); return r
    dg._valley_ratio = traced
    pal = dg.detect_palette(rgb, flat)
    dg._valley_ratio = orig
    print("== %s  %s  palette %d" % (path, rgb.shape[:2], len(pal)))
    for a, b, r, na, nb, nm in log:
        if min(na, nb) < 1: continue
        print("   seed %-15s bin %-15s dist %5.1f  counts %7d / %7d / half-way %6d  ratio %.3f  -> %s" % (
            fmt(a), fmt(b), np.linalg.norm(a - b), na, nb, nm, r, "SPLIT" if r < dg.VALLEY_RATIO else "merge"))
