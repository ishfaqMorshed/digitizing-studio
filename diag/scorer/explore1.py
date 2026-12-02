import sys, json
sys.path.insert(0, ".")
import numpy as np, cv2
from scipy import ndimage as ndi
import bench
ref = bench.load_module(bench.REF / "digitize.py", "digitize_ref")
P = ref.PPM
cases = {c["name"]: c for c in json.loads((bench.REF / "cases.json").read_text())}
for name in ["saints", "bull", "frog"]:
    c = cases[name]
    lab, pal, size = ref.read_svg(bench.REF / (c.get("vector", name) + "_vector.svg"), c.get("width_mm"), c.get("height_mm"), set())
    print(name, lab.shape, size, [(i, ref.colour_name(p), p, round((lab == i).sum() / P**2, 1)) for i, p in enumerate(pal)])
    # connected components per label incl. BG
    S4 = None
    for k in range(-1, len(pal)):
        m = lab == k
        cc, n = ndi.label(m)
        if n == 0: continue
        areas = ndi.sum(m, cc, range(1, n + 1)) / P**2
        objs = ndi.find_objects(cc)
        for j in range(n):
            a = areas[j]
            if not (1 <= a <= 40): continue
            sl = objs[j]
            pad = tuple(slice(max(0, s.start - 4), s.stop + 4) for s in sl)
            mm = cc[pad] == j + 1
            if k == -1 and (pad[0].start == 0 or pad[1].start == 0 or pad[0].stop >= lab.shape[0] or pad[1].stop >= lab.shape[1]): continue
            ring = ndi.binary_dilation(mm, iterations=2) & ~mm
            vals, cnt = np.unique(lab[pad][ring], return_counts=True)
            comp = sorted(zip(cnt / cnt.sum(), vals), reverse=True)
            th = 2 * ndi.distance_transform_edt(np.pad(mm, 1)).max() / P
            print("   col %2d %-8s area %5.1f thick %.2f at (%.1f,%.1f) ring: %s" % (k, "BG" if k < 0 else ref.colour_name(pal[k]), a, th, (sl[1].start + sl[1].stop) / 2 / P, (sl[0].start + sl[0].stop) / 2 / P,
                  " ".join("%s:%.2f" % (v, f) for f, v in comp[:4])))
