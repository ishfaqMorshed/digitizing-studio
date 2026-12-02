"""Artwork colour vs thread on top, using bench.py's own reference raster and simulation."""
import sys, json, importlib.util
from pathlib import Path
import numpy as np
sys.path.insert(0, ".")
import bench
ref = bench.load_module(bench.REF / "digitize.py", "digitize_ref")
case = [c for c in json.loads((bench.REF / "cases.json").read_text()) if c["name"] == "saints"][0]
lab, pal, _ = ref.read_svg(bench.REF / "saints_vector.svg", 88, 88, set())
names = ["%s#%02x%02x%02x" % ((ref.colour_name(c),) + tuple(c)) for c in pal]
P = ref.PPM
print("palette", list(zip(names, pal)))
def run(d):
    data = json.loads((Path("out/bench") / d / "saints_stitches.json").read_text())
    shift = np.array([lab.shape[1] / P / 2 - data["centre"][0], lab.shape[0] / P / 2 - data["centre"][1]])
    top = bench.simulate(lab.shape, data["colours"], shift, pal, P)
    out = {}
    for k, nm in enumerate(names):
        t = lab == k
        a = t.sum() / P ** 2
        own = (t & (top == k)).sum() / P ** 2
        over = ((top == k) & ~t & (lab != -1)).sum() / P ** 2
        out[nm] = (a, 100 * own / a, over)
    return out
runs = sys.argv[1:]
res = {d: run(d) for d in runs}
for nm in names:
    print("\n%s (drawn %.0f mm2): %% of drawn area with own thread on top | mm2 of this thread lying on other colours" % (nm, res[runs[0]][nm][0]))
    for d in runs:
        print("   %-75s %5.1f%% | %6.1f" % (d[-75:], res[d][nm][1], res[d][nm][2]))
