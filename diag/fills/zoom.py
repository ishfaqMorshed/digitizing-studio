#!/usr/bin/env python3
"""Zoomed view of a stitch plan with the reference artwork underneath.
Usage: zoom.py <bench out dir> <case> x0 y0 x1 y1 out.png [passes e.g. 0,1,4 or all] [scale px/mm]
Coordinates are mm in the reference frame (same frame as the bench pictures: x right, y down)."""
import importlib.util, json, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]


def load_ref():
    spec = importlib.util.spec_from_file_location("digitize_ref", ROOT / "bench_ref" / "digitize.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def load_case(outdir, case_name, ref=None):
    ref = ref or load_ref()
    cases = {c["name"]: c for c in json.loads((ROOT / "bench_ref" / "cases.json").read_text())}
    case = cases[case_name]
    vec = ROOT / "bench_ref" / (case.get("vector", case["name"]) + "_vector.svg")
    lab, pal, _ = ref.read_svg(vec, case.get("width_mm"), case.get("height_mm"), set())
    data = json.loads((Path(outdir) / (case_name + "_stitches.json")).read_text())
    ppm = ref.PPM
    shift = np.array([lab.shape[1] / ppm / 2 - data["centre"][0], lab.shape[0] / ppm / 2 - data["centre"][1]])
    return lab, pal, data["colours"], shift, ppm


if __name__ == "__main__":
    outdir, case_name = sys.argv[1], sys.argv[2]
    x0, y0, x1, y1 = map(float, sys.argv[3:7])
    out = sys.argv[7]
    which = sys.argv[8] if len(sys.argv) > 8 else "all"
    s = float(sys.argv[9]) if len(sys.argv) > 9 else 40.0
    lab, pal, seq, shift, ppm = load_case(outdir, case_name)
    cols = np.array([(221, 221, 221)] + [tuple(c) for c in pal], np.uint8)
    art = cols[lab + 1]
    crop = art[int(y0 * ppm):int(y1 * ppm), int(x0 * ppm):int(x1 * ppm)]
    W, H = int((x1 - x0) * s), int((y1 - y0) * s)
    base = Image.fromarray(crop).resize((W, H), Image.NEAREST)
    base = Image.blend(base, Image.new("RGB", (W, H), "white"), 0.55)
    d = ImageDraw.Draw(base)
    sel = None if which == "all" else {int(v) for v in which.split(",")}
    for n, c in enumerate(seq):
        if sel is not None and n not in sel:
            continue
        rgb = tuple(int(v * 0.85) for v in c["rgb"])
        for b in c["blocks"]:
            a = (np.array(b) + shift - [x0, y0]) * s
            if (a[:, 0].max() < 0) or (a[:, 0].min() > W) or (a[:, 1].max() < 0) or (a[:, 1].min() > H):
                continue
            d.line([tuple(p) for p in a], fill=rgb, width=max(1, int(0.18 * s)))
            for p in a:
                if 0 <= p[0] < W and 0 <= p[1] < H:
                    d.ellipse([p[0] - 2, p[1] - 2, p[0] + 2, p[1] + 2], fill=(0, 0, 255))
    base.save(out)
    print("wrote", out, base.size, "passes:", [(n, c["name"], len(c["blocks"])) for n, c in enumerate(seq)])
