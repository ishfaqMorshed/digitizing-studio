"""Own-thread-on-top per artwork colour for any run of a benchmark artwork at any size
(bench.simulate on the frozen reference vector)."""
import sys, json
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
import rv
def own(run, name, vector, size, wh):
    c = dict(name=name, vector=vector)
    if "w" in wh: c["width_mm"] = size
    if "h" in wh: c["height_mm"] = size
    d = rv.load(run, name, casedef=c)
    lab, top, pal = d["lab"], d["top"], d["pal"]
    out = {}
    for i, p in enumerate(pal):
        a = lab == i
        if a.sum() == 0: continue
        out["#%02x%02x%02x" % tuple(p)] = (a.sum() / d["ppm"] ** 2, 100 * float((top[a] == i).mean()), 100 * float((top[a] == -1).mean()))
    design = lab != -1
    return out, 100 * float((design & (top == -1)).sum()) / design.sum()
if __name__ == "__main__":
    print("%-10s %-9s %6s  %s" % ("engine", "run", "bare%", "own-thread-on-top % per artwork colour (black, silver, red, gold, orange, grey, cream)"))
    for eng, folder in (("baseline", "diag/review-spike/sweep_base"), ("spike", "diag/review-spike/sweep")):
        for f in sorted(Path(folder).glob("saints_*_stitches.json")):
            name = f.name[:-len("_stitches.json")]
            if "_" in name[7:]: continue
            size = float(name.split("_")[1])
            o, bare = own(folder, name, "saints", size, "wh")
            print("%-10s %-9s %6.2f  %s" % (eng, name, bare, "  ".join("%5.1f" % v[1] for v in o.values())))
