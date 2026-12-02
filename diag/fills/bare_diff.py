import sys
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi
sys.path.insert(0, "diag/fills")
import zoom, importlib.util
spec = importlib.util.spec_from_file_location("bench", "bench.py"); bench = importlib.util.module_from_spec(spec); spec.loader.exec_module(bench)
case = sys.argv[3]
res = []
for d in sys.argv[1:3]:
    lab, pal, seq, shift, ppm = zoom.load_case(d, case)
    top = bench.simulate(lab.shape, seq, shift, pal, ppm)
    res.append((lab != -1) & (top == -1))
new = res[1] & ~res[0]
print("bare A %.1f mm2, bare B %.1f mm2, new in B %.1f mm2, gone in B %.1f" % (res[0].sum() / ppm**2, res[1].sum() / ppm**2, new.sum() / ppm**2, (res[0] & ~res[1]).sum() / ppm**2))
print("new bare by artwork colour:", {str(pal[k]): round(float((new & (lab == k)).sum() / ppm**2), 1) for k in range(len(pal)) if (new & (lab == k)).any()})
lbl, n = ndi.label(new)
rows = sorted(((lbl[sl] == i).sum() / ppm**2, sl[1].start / ppm, sl[0].start / ppm, sl[1].stop / ppm, sl[0].stop / ppm) for i, sl in enumerate(ndi.find_objects(lbl), 1))[::-1]
for r in rows[:10]: print("  %.2f mm2 at x %.1f y %.1f .. x %.1f y %.1f" % r)
