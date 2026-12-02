#!/usr/bin/env python3
"""Attribute the benchmark's wrong pixels to the kind of object that put the wrong thread on top
(tatami fill / blob satin / stroke satin), using the capture from capture.py.
Usage: attribute.py <engine name> <case>"""
import importlib.util, pickle, sys
from pathlib import Path
from collections import defaultdict
import cv2
import numpy as np
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import zoom

spec = importlib.util.spec_from_file_location("bench", ROOT / "bench.py")
bench = importlib.util.module_from_spec(spec); spec.loader.exec_module(bench)


def cover(shape, blocks, shift, ppm):
    r = int(0.2 * ppm)
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    layer = np.zeros(shape, np.uint8)
    for b in blocks:
        if len(b) < 2:
            continue
        pts = np.round((np.array(b) + shift) * ppm).astype(np.int32)
        cv2.polylines(layer, [pts], False, 1, thickness=2)
    return cv2.morphologyEx(layer, cv2.MORPH_CLOSE, ker) > 0


def load(engine, case):
    cap = pickle.load(open(ROOT / "diag" / "fills" / ("cap_%s_%s.pkl" % (engine, case)), "rb"))
    ref = zoom.load_ref()
    import json
    cases = {c["name"]: c for c in json.loads((ROOT / "bench_ref" / "cases.json").read_text())}
    c = cases[case]
    vec = ROOT / "bench_ref" / (c.get("vector", c["name"]) + "_vector.svg")
    lab, pal, _ = ref.read_svg(vec, c.get("width_mm"), c.get("height_mm"), set())
    ppm = ref.PPM
    shift = np.array([lab.shape[1] / ppm / 2 - cap["centre"][0], lab.shape[0] / ppm / 2 - cap["centre"][1]])
    return cap, lab, pal, shift, ppm


if __name__ == "__main__":
    engine, case = sys.argv[1], sys.argv[2]
    cap, lab, pal, shift, ppm = load(engine, case)
    seq = cap["colours"]
    top = bench.simulate(lab.shape, seq, shift, pal, ppm)
    # kind map: which kind of object last covered each pixel (in pass order; within a pass stroke > blob > tatami)
    kind = np.zeros(lab.shape, np.uint8)        # 0 none 1 tatami 2 blob 3 stroke 4 link/travel only
    KN = {0: "none", 1: "tatami", 2: "blob", 3: "stroke", 4: "link"}
    # passes in capture include passes that produced no blocks; align by walking colours
    si = 0
    for p in cap["passes"]:
        if not p["objs"]:
            continue
        # final blocks of this pass (linked): anything they cover that the raw objects do not is link travel
        fin = cover(lab.shape, seq[si]["blocks"], shift, ppm) if si < len(seq) else None
        si += 1
        if fin is not None:
            kind[fin] = 4
        for k, name in ((1, "tatami"), (2, "blob"), (3, "stroke")):
            blocks = [b for o in p["objs"] if o["kind"] == name for b in o["blocks"]]
            if blocks:
                kind[cover(lab.shape, blocks, shift, ppm)] = k
    design = lab != -1
    edges = np.zeros(lab.shape, bool)
    edges[:, 1:] |= lab[:, 1:] != lab[:, :-1]
    edges[1:] |= lab[1:] != lab[:-1]
    depth = ndi.distance_transform_edt(~edges) / ppm
    wrong = design & (top != lab) & (top != -1)
    names = {-1: "fabric"}
    for i, c in enumerate(pal):
        names[i] = "#%02x%02x%02x" % tuple(c)
    tot = defaultdict(lambda: [0.0, 0.0])
    pair = defaultdict(lambda: [0.0, 0.0])
    for k in range(5):
        m = wrong & (kind == k)
        tot[KN[k]][0] += m.sum() / ppm ** 2
        tot[KN[k]][1] += (m & (depth > 0.3)).sum() / ppm ** 2
        for a in range(len(pal)):
            for b in range(len(pal)):
                mm = m & (lab == a) & (top == b)
                if mm.any():
                    pair[(names[a], names[b], KN[k])][0] += mm.sum() / ppm ** 2
                    pair[(names[a], names[b], KN[k])][1] += (mm & (depth > 0.3)).sum() / ppm ** 2
    n = design.sum() / ppm ** 2
    print("wrong thread on top, by the kind of object that put it there (mm2 total / beyond 0.3 mm / %% of design beyond 0.3):")
    for k, v in sorted(tot.items(), key=lambda kv: -kv[1][1]):
        print("  %-8s %7.1f %7.2f  %.2f%%" % (k, v[0], v[1], 100 * v[1] / n))
    print("top pairs beyond 0.3 mm:")
    for k, v in sorted(pair.items(), key=lambda kv: -kv[1][1])[:16]:
        print("  art %-8s under %-8s by %-7s %7.1f %7.2f" % (k[0], k[1], k[2], v[0], v[1]))
    np.save(ROOT / "diag" / "fills" / ("kind_%s_%s.npy" % (engine, case)), kind)
