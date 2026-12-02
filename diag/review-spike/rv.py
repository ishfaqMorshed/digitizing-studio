"""Reviewer's own helpers (independent of the engine under test and of the author's scripts).
Reads only <run>/<case>_stitches.json and bench_ref/, through bench.py's own simulation.

    rv.py crop <run> <case> x0 y0 x1 y1 <out.png> [scale]     artwork on top, stitch-out below (mm box)
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import bench  # noqa: E402

REF = ROOT / "bench_ref"
_ref = None


def ref():
    global _ref
    if _ref is None:
        _ref = bench.load_module(REF / "digitize.py", "digitize_ref")
    return _ref


def all_cases():
    c = json.loads((REF / "cases.json").read_text()) + json.loads((REF / "cases_holdout.json").read_text())
    return {x["name"]: x for x in c}


def load(run, case, sim=True, casedef=None):
    """-> dict(lab, pal, seq, shift, top, ppm). lab = frozen reference raster of the artwork."""
    c = casedef or all_cases()[case]
    r = ref()
    vec = REF / (c.get("vector", c["name"]) + "_vector.svg")
    lab, pal, _ = r.read_svg(vec, c.get("width_mm"), c.get("height_mm"), set())
    data = json.loads((Path(run) / (case + "_stitches.json")).read_text())
    seq = data["colours"]
    ppm = r.PPM
    shift = np.array([lab.shape[1] / ppm / 2 - data["centre"][0], lab.shape[0] / ppm / 2 - data["centre"][1]])
    top = bench.simulate(lab.shape, seq, shift, pal, ppm) if sim else None
    return dict(lab=lab, pal=pal, seq=seq, shift=shift, top=top, ppm=ppm)


def render_box(d, box, s=40, needles=False, ss=2):
    """Thread picture of a mm box (x0, y0, x1, y1) in the reference frame at s px/mm."""
    x0, y0, x1, y1 = box
    S = s * ss
    W, H = int((x1 - x0) * S), int((y1 - y0) * S)
    img = Image.new("RGB", (W, H), (221, 221, 221))
    dr = ImageDraw.Draw(img)
    w_out, w_in = max(2, round(0.40 * S)), max(1, round(0.24 * S))
    for c in d["seq"]:
        rgb = c["rgb"]
        dark, light = tuple(int(v * 0.78) for v in rgb), tuple(min(255, int(v * 0.97 + 8)) for v in rgb)
        for b in c["blocks"]:
            a = np.array(b) + d["shift"]
            if a[:, 0].max() < x0 - 1 or a[:, 0].min() > x1 + 1 or a[:, 1].max() < y0 - 1 or a[:, 1].min() > y1 + 1:
                continue
            pts = [((x - x0) * S, (y - y0) * S) for x, y in a]
            for p, q in zip(pts, pts[1:]):
                dr.line([p, q], fill=dark, width=w_out)
                dr.line([p, q], fill=light, width=w_in)
            if needles:
                for p in pts:
                    dr.ellipse([p[0] - 3, p[1] - 3, p[0] + 3, p[1] + 3], fill=(0, 0, 0))
    return img.resize((W // ss, H // ss), Image.LANCZOS)


def art_box(d, box, s=40):
    x0, y0, x1, y1 = box
    ppm = d["ppm"]
    cols = np.array([(221, 221, 221)] + [tuple(c) for c in d["pal"]], np.uint8)
    lab = d["lab"]
    sub = lab[max(0, int(y0 * ppm)):int(y1 * ppm), max(0, int(x0 * ppm)):int(x1 * ppm)]
    return Image.fromarray(cols[sub + 1]).resize((int((x1 - x0) * s), int((y1 - y0) * s)), Image.NEAREST)


def crop(run, case, box, out, s=40, needles=False, side=False):
    d = load(run, case, sim=False)
    a, b = art_box(d, box, s), render_box(d, box, s, needles)
    if side:
        pair = Image.new("RGB", (a.width + b.width + 8, max(a.height, b.height)), "white")
        pair.paste(a, (0, 0)); pair.paste(b, (a.width + 8, 0))
    else:
        pair = Image.new("RGB", (max(a.width, b.width), a.height + b.height + 8), "white")
        pair.paste(a, (0, 0)); pair.paste(b, (0, a.height + 8))
    pair.save(out)
    return out


if __name__ == "__main__":
    if sys.argv[1] == "crop":
        run, case = sys.argv[2], sys.argv[3]
        box = tuple(float(v) for v in sys.argv[4:8])
        out = sys.argv[8]
        s = int(sys.argv[9]) if len(sys.argv) > 9 else 40
        print(crop(run, case, box, out, s))
