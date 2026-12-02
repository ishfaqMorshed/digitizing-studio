"""Side-by-side zoom of bench previews around a canvas point (mm).
    python diag/p1/zoom.py <case> <x_mm> <y_mm> <half_mm> <out.png> <bench_out_dir> [<bench_out_dir> ...]
Left to right: reference artwork, then each run's stitch-out. Uses the benchmark's own render."""
import sys, json, importlib.util
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import bench
ref = bench.load_module(bench.REF / "digitize.py", "digitize_ref")
case, x, y, half, outp = sys.argv[1], float(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4]), sys.argv[5]
cases = {c["name"]: c for c in json.loads((bench.REF / "cases.json").read_text())}
c = cases[case]
lab, pal, _ = ref.read_svg(bench.REF / (c.get("vector", case) + "_vector.svg"), c.get("width_mm"), c.get("height_mm"), set())
ppm = ref.PPM; S = 40
def crop_art():
    cols = np.array([(221, 221, 221)] + [tuple(q) for q in pal], np.uint8)
    art = Image.fromarray(cols[lab + 1])
    box = tuple(int(v * ppm) for v in (x - half, y - half, x + half, y + half))
    return art.crop(box).resize((int(2 * half * S),) * 2, Image.NEAREST)
def crop_run(d):
    data = json.loads((Path(d) / (case + "_stitches.json")).read_text())
    shift = np.array([lab.shape[1] / ppm / 2 - data["centre"][0], lab.shape[0] / ppm / 2 - data["centre"][1]])
    ss = 2; s = S * ss
    img = Image.new("RGB", (int(2 * half * s),) * 2, (221, 221, 221)); dr = ImageDraw.Draw(img)
    w_out, w_in = max(2, round(0.44 * s)), max(1, round(0.26 * s))
    for col in data["colours"]:
        rgb = col["rgb"]; dark = tuple(int(v * 0.8) for v in rgb); light = tuple(min(255, int(v * 0.97 + 8)) for v in rgb)
        for b in col["blocks"]:
            a = (np.array(b) + shift - [x - half, y - half]) * s
            keep = ((a[:, 0] > -8 * s) & (a[:, 0] < (2 * half + 8) * s) & (a[:, 1] > -8 * s) & (a[:, 1] < (2 * half + 8) * s))
            for i in range(len(a) - 1):
                if keep[i] or keep[i + 1]:
                    p, q = tuple(a[i]), tuple(a[i + 1])
                    dr.line([p, q], fill=dark, width=w_out); dr.line([p, q], fill=light, width=w_in)
            for i in np.nonzero(keep)[0]:
                dr.ellipse([a[i, 0] - 3, a[i, 1] - 3, a[i, 0] + 3, a[i, 1] + 3], fill=(40, 40, 40))
    return img.resize((img.width // ss, img.height // ss), Image.LANCZOS)
tiles = [crop_art()] + [crop_run(d) for d in sys.argv[6:]]
sheet = Image.new("RGB", (sum(t.width for t in tiles) + 8 * (len(tiles) - 1), tiles[0].height), "white")
xx = 0
for t in tiles:
    sheet.paste(t, (xx, 0)); xx += t.width + 8
sheet.save(outp); print(outp, sheet.size)
