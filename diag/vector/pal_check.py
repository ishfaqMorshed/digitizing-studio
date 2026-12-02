"""Does a palette patch leave the pristine cases untouched and keep gold+orange apart on the degraded copies?  pal_check.py <engine>"""
import sys, os; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from common import *
base = load(); new = load(sys.argv[1])
V = ROOT/"diag/vector/variants"
for n, p in (("saints", ROOT/"samples/saints_input.png"), ("bull", ROOT/"samples/bull_input.png"), ("frog", ROOT/"samples/frog_input.webp")):
    rgb, alpha = base.load_image(str(p))
    a, pa = base.separate_colours(rgb, alpha); b, pb = new.separate_colours(rgb, alpha)
    same = a.shape == b.shape and len(pa) == len(pb) and bool((a == b).all()) and bool(np.allclose(pa, pb))
    print("%-18s pristine: label map identical to baseline: %s (%d vs %d colours)" % (n, same, len(pa), len(pb)))
for f in sorted(os.listdir(V)):
    rgb, alpha = base.load_image(str(V/f))
    out = []
    for eng in (base, new):
        lab, pal = eng.separate_colours(rgb, alpha)
        used = [k for k in range(len(pal)) if (lab == k).sum() > 0.0005*(lab != -1).sum()]
        g = any(np.linalg.norm(pal[k]-np.array([253, 190, 12.])) < 14 for k in used); o = any(np.linalg.norm(pal[k]-np.array([254, 160, 11.])) < 14 for k in used)
        out.append("%d colours, gold %s orange %s" % (len(used), "yes" if g else "NO", "yes" if o else "NO"))
    print("%-22s baseline: %-36s patched: %s" % (f, out[0], out[1]))
