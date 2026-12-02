"""Where is the bare fabric / wrong colour? Re-uses the benchmark's own simulation.
    python diag/outlines/bare.py <bench_out_dir> <case> [<other_bench_out_dir>]
"""
import json, sys
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import bench

def maps(outdir, case_name):
    ref = bench.load_module(bench.REF / "digitize.py", "digitize_ref")
    case = {c["name"]: c for c in json.loads((bench.REF / "cases.json").read_text())}[case_name]
    ppm = ref.PPM
    vec = bench.REF / (case.get("vector", case["name"]) + "_vector.svg")
    lab, pal, _ = ref.read_svg(vec, case.get("width_mm"), case.get("height_mm"), set())
    data = json.loads((Path(outdir) / (case_name + "_stitches.json")).read_text())
    shift = np.array([lab.shape[1] / ppm / 2 - data["centre"][0], lab.shape[0] / ppm / 2 - data["centre"][1]])
    top = bench.simulate(lab.shape, data["colours"], shift, pal, ppm)
    design = lab != -1
    edges = np.zeros(lab.shape, bool)
    edges[:, 1:] |= lab[:, 1:] != lab[:, :-1]
    edges[1:] |= lab[1:] != lab[:-1]
    depth = ndi.distance_transform_edt(~edges) / ppm
    return dict(lab=lab, pal=pal, top=top, bare=design & (top == -1), wrong=design & (top != lab) & (depth > bench.TOL), shift=shift, ppm=ppm)

def clusters(mask, ppm, min_px=6):
    lbl, n = ndi.label(mask)
    out = []
    for k, sl in enumerate(ndi.find_objects(lbl), 1):
        a = (lbl[sl] == k).sum()
        if a >= min_px:
            out.append((a / ppm ** 2, (sl[1].start + sl[1].stop) / 2 / ppm, (sl[0].start + sl[0].stop) / 2 / ppm))
    return sorted(out, reverse=True)

if __name__ == "__main__":
    m = maps(sys.argv[1], sys.argv[2])
    print("shift", m["shift"])
    for key in ("bare", "wrong"):
        cl = clusters(m[key], m["ppm"])
        print(key, "total mm2 %.2f in %d clusters" % (m[key].sum() / m["ppm"] ** 2, len(cl)))
        if len(sys.argv) > 3:
            o = maps(sys.argv[3], sys.argv[2])
            new = m[key] & ~ndi.binary_dilation(o[key], iterations=3)
            cl = clusters(new, m["ppm"], 4)
            print("  new versus %s: %.2f mm2" % (sys.argv[3], new.sum() / m["ppm"] ** 2))
        for a, x, y in cl[:14]:
            print("   %.2f mm2 at (%.1f, %.1f)  lab=%d" % (a, x, y, m["lab"][int(y * m["ppm"]), int(x * m["ppm"])]))
