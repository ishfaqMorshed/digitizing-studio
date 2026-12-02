"""Margins of the valley test.  For every image: each time detect_palette asks 'same ink or a second ink?',
the half-way ratio it measured.  Summary = highest ratio that was (rightly) split and lowest that was merged.
valley_margins.py <engine>"""
import sys, os, json; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from p1b_common import *
dg = load(sys.argv[1]); orig = dg._valley_ratio
files = [("real", "samples/saints_input.png"), ("real", "samples/bull_input.png"), ("real", "samples/frog_input.webp")]
files += [("saints copy", "diag/vector/variants/" + f) for f in sorted(os.listdir(ROOT/"diag/vector/variants"))]
files += [("synthetic", "diag/p1b/synth/" + f) for f in sorted(os.listdir(HERE/"synth")) if f.endswith((".png", ".jpg"))]
rows = []
for kind, path in files:
    rgb, alpha = dg.load_image(str(ROOT/path)); flat = flat_mask(rgb); log = []
    def traced(px, a, b):
        r = orig(px, a, b); log.append((a.copy(), b.copy(), r)); return r
    dg._valley_ratio = traced
    try: dg.detect_palette(rgb, flat)
    finally: dg._valley_ratio = orig
    for a, b, r in log:
        rows.append((kind, os.path.basename(path), a, b, r))
print("%-12s %-30s %-16s %-16s %-6s %-6s %s" % ("set", "image", "seed", "bin", "RGB", "maxch", "ratio"))
for kind, f, a, b, r in sorted(rows, key=lambda t: t[4]):
    if r < 1.2:
        print("%-12s %-30s %-16s %-16s %-6.1f %-6.1f %.3f %s" % (kind, f, fmt(a), fmt(b), np.linalg.norm(a - b), np.abs(a - b).max(), r, "split" if r < dg.VALLEY_RATIO else "merge"))
sp = [t for t in rows if t[4] < dg.VALLEY_RATIO]; mg = [t for t in rows if t[4] >= dg.VALLEY_RATIO]
print("%d decisions: %d split (highest ratio %.3f), %d merged (lowest ratio %.3f); threshold %.2f" % (
    len(rows), len(sp), max(t[4] for t in sp), len(mg), min(t[4] for t in mg), dg.VALLEY_RATIO))
