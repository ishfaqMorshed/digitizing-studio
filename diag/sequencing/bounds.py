"""Lower bounds on blocks (= trims) per pass, from the masks the engine itself used."""
import pickle, sys, math
import numpy as np
from scipy import ndimage as ndi
import cv2
PPM = 16
for case in sys.argv[1].split(","):
    tr = pickle.load(open("diag/sequencing/trace/%s_trace.pkl" % case, "rb"))
    lab, target, pal = tr["lab"], tr["target"], tr["pal"]
    print("=== %s" % case)
    print("  artwork: 8-connected components >=0.25 mm2 per colour (target label map):")
    for ci, rgb in enumerate(pal):
        cc, n = ndi.label(target == ci, structure=np.ones((3, 3)))
        sizes = ndi.sum(target == ci, cc, range(1, n + 1)) / PPM ** 2
        print("    %-16s comps=%d  (>=0.25mm2: %d, >=1mm2: %d)" % (rgb, n, (sizes >= 0.25).sum(), (sizes >= 1).sum()))
    S8 = np.ones((3, 3))
    tb = tc = tcl = tun = 0
    for n, p in enumerate(tr["passes"]):
        own, cover, later = p["own"], p["cover"], p["later"]
        fin = p.get("final", [])
        # which own-components carry at least one item
        cc_own, n_own = ndi.label(own, structure=S8)
        cc_oc, n_oc = ndi.label(own | cover, structure=S8)           # joined through darker later passes
        cc_ol, n_ol = ndi.label(own | later, structure=S8)           # joined through ANY later pass
        def comp_of(cc, pt):
            r, c = int(round(pt[1] * PPM)), int(round(pt[0] * PPM))
            r0, r1, c0, c1 = max(0, r - 12), r + 13, max(0, c - 12), c + 13
            win = cc[r0:r1, c0:c1]
            v = win[win > 0]
            return int(np.bincount(v).argmax()) if v.size else 0
        ids_own, ids_oc, ids_ol = set(), set(), set()
        for it in p["items"]:
            for b in it:
                mid = b[len(b) // 2]
                ids_own.add(comp_of(cc_own, mid)); ids_oc.add(comp_of(cc_oc, mid)); ids_ol.add(comp_of(cc_ol, mid))
        print("  pass %d %-7s %-16s blocks=%3d items=%3d | own comps=%3d | joined via darker-later cover=%3d | via any later pass=%3d" % (
            n, p["name"], tuple(p["rgb"]), len(fin), len(p["items"]), len(ids_own), len(ids_oc), len(ids_ol)))
        tb += len(fin); tc += len(ids_own); tcl += len(ids_oc); tun += len(ids_ol)
    print("  TOTAL blocks=%d  own-comps=%d  via-cover=%d  via-any-later=%d" % (tb, tc, tcl, tun))
