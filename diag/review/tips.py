"""Sharp points of the artwork: how far short of the drawn tip does the thread of that colour stop?
Tip = end point of the skeleton of a drawn colour shape (pruned of twigs under 1 mm), every colour.
Shortfall = distance from the drawn tip (skeleton end extended to the shape edge) to the nearest pixel where the
bench simulation has that colour on top. Uses bench.py's own raster and simulation."""
import sys, json
from pathlib import Path
import numpy as np, cv2
from scipy import ndimage as ndi
from skimage.morphology import skeletonize
sys.path.insert(0, ".")
import bench
ref = bench.load_module(bench.REF / "digitize.py", "digitize_ref")
P = ref.PPM
cases = {c["name"]: c for c in json.loads((bench.REF / "cases.json").read_text())}
def tips_of(lab, k):
    m = lab == k
    dt = ndi.distance_transform_edt(m)
    out = []
    cc, n = ndi.label(m, structure=np.ones((3, 3)))
    for j, sl in enumerate(ndi.find_objects(cc), 1):
        sl = tuple(slice(max(0, a.start - 2), a.stop + 2) for a in sl)
        mm = cc[sl] == j
        if mm.sum() < 2 * P * P: continue
        d = dt[sl]
        br = ref.skeleton_branches(mm, d, 1.0 * P)
        deg = {}
        for u, v, p in br:
            deg[u] = deg.get(u, 0) + 1; deg[v] = deg.get(v, 0) + 1
        for u, v, p in br:
            for end, path in ((u, p), (v, p[::-1])):
                if deg[end] != 1 or len(path) < 2 * P: continue
                # sharp: the shape narrows towards this end (half-width at the end under 0.45 mm, and 2 mm back at least 1.6x wider)
                r0 = d[path[0]] / P; r1 = d[path[min(len(path) - 1, 2 * P)]] / P
                if r0 > 0.45 or r1 < 1.6 * r0: continue
                a = np.array(path[0], float); b = np.array(path[min(len(path) - 1, P // 2)], float)
                dirv = (a - b) / max(np.linalg.norm(a - b), 1e-9)
                tip = a.copy()
                for s in range(1, 4 * P):          # walk on to the edge of the shape
                    q = np.round(a + dirv * s).astype(int)
                    if not (0 <= q[0] < mm.shape[0] and 0 <= q[1] < mm.shape[1]) or not mm[q[0], q[1]]: break
                    tip = a + dirv * s
                out.append((tip[0] + sl[0].start, tip[1] + sl[1].start, r1))
    return out
def run(d, case):
    c = cases[case]
    lab, pal, _ = ref.read_svg(bench.REF / (c.get("vector", case) + "_vector.svg"), c.get("width_mm"), c.get("height_mm"), set())
    data = json.loads((Path("out/bench") / d / (case + "_stitches.json")).read_text())
    shift = np.array([lab.shape[1] / P / 2 - data["centre"][0], lab.shape[0] / P / 2 - data["centre"][1]])
    top = bench.simulate(lab.shape, data["colours"], shift, pal, P)
    allsf = []
    for k in range(len(pal)):
        tp = tips_of(lab, k)
        if not tp: continue
        dist = ndi.distance_transform_edt(top != k) / P
        sf = np.array([dist[int(round(y)), int(round(x))] for y, x, _ in tp])
        allsf.extend(sf.tolist())
        print("   %-28s %-10s#%02x%02x%02x sharp tips %3d  median shortfall %.2f mm  >0.5 mm: %3d  >1.0 mm: %3d  worst %.2f" % (
            (d[-28:], ref.colour_name(pal[k])) + tuple(pal[k]) + (len(sf), np.median(sf), (sf > 0.5).sum(), (sf > 1.0).sum(), sf.max())))
    a = np.array(allsf)
    print(" %s %s: ALL sharp tips %d, short by >0.5 mm: %d (%.0f%%), >1.0 mm: %d (%.0f%%)" % (case, d, len(a), (a > 0.5).sum(), 100 * (a > 0.5).mean(), (a > 1.0).sum(), 100 * (a > 1.0).mean()))
for arg in sys.argv[1:]:
    d, case = arg.split(":")
    run(d, case)
