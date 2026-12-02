"""Specks and slivers in the reference vector label map: tiny components, who surrounds them, and whether the source has them."""
import sys; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from common import *
dg = load(); P = dg.PPM
for name in ("saints", "bull", "frog"):
    d = np.load(ROOT/("diag/vector/%s_labels.npz" % name)); labs, labv, palv = d["labs"], d["labv"], d["palv"]
    print("==", name)
    tot = dict(n=0, area=0.0, enclosed=0, real=0, bgholes=0)
    rows = []
    for k in list(range(len(palv))) + [-1]:
        cc, n = ndi.label(labv == k, structure=np.ones((3, 3)))
        sizes = ndi.sum(labv == k, cc, range(1, n+1))/P**2
        for i, sl in enumerate(ndi.find_objects(cc), 1):
            a = sizes[i-1]
            if a >= 0.25: continue
            sl2 = tuple(slice(max(0, s.start-2), s.stop+2) for s in sl)
            m = cc[sl2] == i
            ring = ndi.binary_dilation(m, iterations=1) & ~m
            nb = labv[sl2][ring]
            vals, cnts = np.unique(nb, return_counts=True)
            enclosed = len(vals) == 1
            # is the same colour present here in the source label map?
            real = (labs[sl2][m] == k).mean() > 0.5
            rows.append((k, a, enclosed, real, int(vals[cnts.argmax()]), (sl[1].start+sl[1].stop)/2/P, (sl[0].start+sl[0].stop)/2/P))
    name_of = lambda k: "fabric" if k == -1 else str(tuple(int(v) for v in palv[k]))
    for k in list(range(len(palv))) + [-1]:
        r = [x for x in rows if x[0] == k]
        if not r: continue
        print("  %-16s specks<0.25mm2: %3d (%.2f mm2) | enclosed by ONE colour %3d | also in source labels %3d, NOT in source (created by tracing) %3d" % (
            name_of(k), len(r), sum(x[1] for x in r), sum(x[2] for x in r), sum(x[3] for x in r), sum(not x[3] for x in r)))
        for x in sorted(r, key=lambda x: -x[1])[:4]:
            print("       %.3f mm2 at (%.1f, %.1f) mm, mostly next to %s, enclosed=%s, in source=%s" % (x[1], x[5], x[6], name_of(x[4]), x[2], x[3]))
