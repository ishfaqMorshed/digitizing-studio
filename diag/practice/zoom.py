"""Zoomed render of a region of a stitch plan, artwork beside it.
usage: zoom.py <bench_out_dir> <case> x0 y0 x1 y1 [outname] [passes=a,b,c]   (mm, in reference frame)"""
import importlib.util, json, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("ref", ROOT / "bench_ref/digitize.py"); ref = importlib.util.module_from_spec(spec); spec.loader.exec_module(ref)
out, case_name = Path(sys.argv[1]), sys.argv[2]
x0, y0, x1, y1 = map(float, sys.argv[3:7])
name = sys.argv[7] if len(sys.argv) > 7 else "zoom"
only = None
for a in sys.argv[8:]:
    if a.startswith("passes="):
        only = {int(v) for v in a[7:].split(",")}
case = [c for c in json.loads((ROOT / "bench_ref/cases.json").read_text()) if c["name"] == case_name][0]
vec = ROOT / "bench_ref" / (case.get("vector", case_name) + "_vector.svg")
lab, pal, _ = ref.read_svg(vec, case.get("width_mm"), case.get("height_mm"), set())
data = json.loads((out / (case_name + "_stitches.json")).read_text())
ppm = ref.PPM
shift = np.array([lab.shape[1] / ppm / 2 - data["centre"][0], lab.shape[0] / ppm / 2 - data["centre"][1]])
S = min(60, int(1400 / max(x1 - x0, 1e-6)))
W, H = int((x1 - x0) * S), int((y1 - y0) * S)
cols = np.array([(221, 221, 221)] + [tuple(c) for c in pal], np.uint8)
art = Image.fromarray(cols[lab + 1]).crop((int(x0 * ppm), int(y0 * ppm), int(x1 * ppm), int(y1 * ppm))).resize((W, H), Image.NEAREST)
img = Image.new("RGB", (W, H), (221, 221, 221)); d = ImageDraw.Draw(img)
for n, c in enumerate(data["colours"], 1):
    if only and n not in only:
        continue
    rgb = tuple(c["rgb"])
    dark = tuple(int(v * 0.75) for v in rgb); light = tuple(min(255, int(v * 0.97 + 8)) for v in rgb)
    for b in c["blocks"]:
        a = (np.array(b) + shift - [x0, y0]) * S
        if a[:, 0].max() < -50 or a[:, 0].min() > W + 50 or a[:, 1].max() < -50 or a[:, 1].min() > H + 50:
            continue
        pts = [tuple(p) for p in a]
        for p, q in zip(pts, pts[1:]):
            d.line([p, q], fill=dark, width=max(2, round(0.40 * S)))
            d.line([p, q], fill=light, width=max(1, round(0.24 * S)))
        if S >= 30:
            for p in pts:
                d.ellipse([p[0] - 2, p[1] - 2, p[0] + 2, p[1] + 2], fill=(0, 90, 255))
pair = Image.new("RGB", (W * 2 + 10, H), "white"); pair.paste(art, (0, 0)); pair.paste(img, (W + 10, 0))
p = ROOT / "diag/practice" / (name + ".png"); pair.save(p); print(p, pair.size, "scale", S, "px/mm")
