"""How is the black line work stitched: satin column or single run? (stitch plan only)
For every black pass after the first fill passes: metres of satin column and of run line."""
import json, sys
from pathlib import Path
import numpy as np
def kinds(path):
    d = json.loads(Path(path).read_text())
    sat = run = 0.0; nsat = nrun = 0
    for c in d["colours"]:
        if sum(c["rgb"]) > 60: continue
        for b in c["blocks"]:
            a = np.array(b)
            if len(a) < 4: continue
            seg = np.diff(a, axis=0); L = np.hypot(seg[:, 0], seg[:, 1])
            if np.median(L) > 2.5 and len(a) > 800:      # a tatami ground block
                continue
            u = seg / np.maximum(L[:, None], 1e-9)
            turn = (u[:-1] * u[1:]).sum(1)
            zig = np.zeros(len(seg), bool); zig[:-1] |= turn < -0.5; zig[1:] |= turn < -0.5
            adv = np.hypot(*(a[2:] - a[:-2]).T) / 2
            sat += float(adv[zig[:-1][:len(adv)]].sum()); nsat += int(zig.sum())
            # run: straight-on stitches that are not underlay inside a later satin (approximation: all of them)
            run += float(L[~zig].sum()); nrun += int((~zig).sum())
    return sat, run, nsat, nrun
for p in sys.argv[1:]:
    s, r, ns, nr = kinds(p)
    print("%-62s black satin column %6.0f mm (%5d stitches)   black straight/run thread %6.0f mm" % (p[-62:], s, ns, r))
