"""Where do the stitches under 0.5 mm come from?   python diag/p1/short_stitches.py <engine> [case ...]"""
import sys, tempfile
from collections import Counter
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
from tagger import run_tagged, Lookup

for case in sys.argv[2:] or ["saints"]:
    with tempfile.TemporaryDirectory() as tmp:
        eng, tags, plan = run_tagged(sys.argv[1], case, Path(tmp) / case)
    look = Lookup(tags)
    cnt, tot, n = Counter(), Counter(), 0
    for c in plan["colours"]:
        for b in c["blocks"]:
            a = np.array(b)
            L = np.hypot(*np.diff(a, axis=0).T)
            src = look(a)
            for i, l in enumerate(L):
                s = src[i] if src[i] == src[i + 1] else "%s -> %s" % (src[i], src[i + 1])
                tot[s] += 1; n += 1
                if l < 0.5:
                    cnt[(c["name"], s)] += 1
    print("%s %s: %d stitches in the plan, %d under 0.5 mm (%.2f%%; the benchmark also counts tie stitches)"
          % (sys.argv[1], case, n, sum(cnt.values()), 100 * sum(cnt.values()) / n))
    for (name, s), k in cnt.most_common(14):
        print("   %-8s %-45s %4d" % (name, s, k))
