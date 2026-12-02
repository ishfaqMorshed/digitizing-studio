"""A direct number for 'the finishing is not clean': how much longer (more serrated / more fragmented) is the
boundary of each thread colour in the stitch simulation than the boundary of that colour in the artwork?
1.00 = as smooth and as whole as drawn. Uses bench.py's raster and simulation only (no engine internals)."""
import sys, json
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi
sys.path.insert(0, ".")
import bench
ref = bench.load_module(bench.REF / "digitize.py", "digitize_ref")
P = ref.PPM
cases = {c["name"]: c for c in json.loads((bench.REF / "cases.json").read_text())}
def perim(m):
    return float((m[:, 1:] != m[:, :-1]).sum() + (m[1:] != m[:-1]).sum()) / P
def run(d, case):
    c = cases[case]
    lab, pal, _ = ref.read_svg(bench.REF / (c.get("vector", case) + "_vector.svg"), c.get("width_mm"), c.get("height_mm"), set())
    data = json.loads((Path("out/bench") / d / (case + "_stitches.json")).read_text())
    shift = np.array([lab.shape[1] / P / 2 - data["centre"][0], lab.shape[0] / P / 2 - data["centre"][1]])
    top = bench.simulate(lab.shape, data["colours"], shift, pal, P)
    out = []
    tot_a = tot_s = 0.0
    for k in range(len(pal)):
        a, s = perim(lab == k), perim(top == k)
        na = ndi.label(lab == k)[1]; ns = ndi.label(top == k)[1]
        tot_a += a; tot_s += s
        out.append("%s %.2f (%d->%d parts)" % (ref.colour_name(pal[k])[:6], s / max(a, 1e-9), na, ns))
    print("%-62s %-8s edge-length ratio %.2f | %s" % (d[-62:], case, tot_s / tot_a, "  ".join(out)))
for arg in sys.argv[1:]:
    d, case = arg.rsplit(":", 1)
    try: run(d, case)
    except Exception as e: print(d, case, "ERR", e)
