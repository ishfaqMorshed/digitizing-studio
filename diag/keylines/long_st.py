import json, sys, numpy as np
for f in sys.argv[1:]:
    d = json.load(open(f)); print(f)
    for n, c in enumerate(d["colours"]):
        L = [np.hypot(*np.diff(np.array(b), axis=0).T) for b in c["blocks"]]
        allL = np.concatenate(L)
        big = [(round(float(l.max()), 1), i, len(b)) for i, (l, b) in enumerate(zip(L, c["blocks"])) if l.max() > 7]
        print("  pass %d %-8s >7mm: %3d  >5mm: %3d  max %.1f  blocks with >7: %s" % (n, c["name"], (allL > 7).sum(), (allL > 5).sum(), allL.max(), big[:6]))
