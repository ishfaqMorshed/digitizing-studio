"""Letter counters (enclosed black islands inside the lettering): source vs reference vector vs what the engine keeps open."""
import sys, json; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from common import *
sys.path.insert(0, str(ROOT)); import bench
dg = load(); P = dg.PPM
d = np.load(ROOT/"diag/vector/saints_labels.npz"); labs, labv, palv = d["labs"], d["labv"], d["palv"]
data = json.loads((ROOT/"out/bench/baseline/saints_stitches.json").read_text())
shift = np.array([labv.shape[1]/P/2 - data["centre"][0], labv.shape[0]/P/2 - data["centre"][1]])
top = bench.simulate(labv.shape, data["colours"], shift, [tuple(int(v) for v in c) for c in palv], P)
cc, n = ndi.label(labv == 0)
sizes = ndi.sum(labv == 0, cc, range(1, n+1))/P**2
print("black islands in the vector between 0.3 and 40 mm2 (counters and gaps): area in vector | area in source | black on top in baseline stitch-out | silver/gold on top instead")
rows = []
for i, sl in enumerate(ndi.find_objects(cc), 1):
    a = sizes[i-1]
    if not (0.3 <= a <= 40): continue
    m = cc[sl] == i
    cy, cx = (sl[0].start+sl[0].stop)/2/P, (sl[1].start+sl[1].stop)/2/P
    if not (20 < cy < 62): continue                       # lettering band only
    # source island at the same place
    ccs, _ = ndi.label(labs[sl] == 0)
    ids = np.unique(ccs[m]); ids = ids[ids > 0]
    a_src = sum((ccs == j).sum() for j in ids)/P**2 if len(ids) else 0.0
    t = top[sl][m]
    rows.append((cx, cy, a, a_src, 100*(t == 0).mean(), 100*np.isin(t, [1, 3]).mean(), 2*ndi.distance_transform_edt(m).max()/P))
for r in sorted(rows, key=lambda r: (round(r[1]/12), r[0])):
    print("   (%.1f, %.1f) mm  vector %6.2f mm2  source %6.2f mm2  max width %.2f mm | stitched black %5.1f%%  covered by silver/gold %5.1f%%" % (r[0], r[1], r[2], r[3], r[6], r[4], r[5]))
