"""High-zoom close-ups with the benchmark's own renderer (reference artwork on top, stitch-out below).
usage: closeup.py <bench out dir> <case> <name> x0 y0 x1 y1 [scale]   (box as fractions of the design, like bench_ref/cases.json)"""
import sys, json, importlib.util
from pathlib import Path
import numpy as np
from PIL import Image
spec = importlib.util.spec_from_file_location("bench", "bench.py"); bench = importlib.util.module_from_spec(spec); spec.loader.exec_module(bench)
ref = bench.load_module(bench.REF / "digitize.py", "digitize_ref")
out, case, name = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
fx0, fy0, fx1, fy1 = map(float, sys.argv[4:8])
scale = int(sys.argv[8]) if len(sys.argv) > 8 else 40
c = {x["name"]: x for x in json.load(open("bench_ref/cases.json"))}[case]
ppm = ref.PPM
lab, pal, _ = ref.read_svg(bench.REF / (c.get("vector", case) + "_vector.svg"), c.get("width_mm"), c.get("height_mm"), set())
data = json.loads((out / (case + "_stitches.json")).read_text())
shift = np.array([lab.shape[1] / ppm / 2 - data["centre"][0], lab.shape[0] / ppm / 2 - data["centre"][1]])
ys, xs = np.where(lab != -1)
bx0, by0, bx1, by1 = xs.min() / ppm, ys.min() / ppm, xs.max() / ppm, ys.max() / ppm
X0, Y0, X1, Y1 = bx0 + fx0 * (bx1 - bx0), by0 + fy0 * (by1 - by0), bx0 + fx1 * (bx1 - bx0), by0 + fy1 * (by1 - by0)
# render only the stitches near the box, shifted so the box starts at 0,0
seq = []
for col in data["colours"]:
    bl = []
    for b in col["blocks"]:
        a = np.array(b) + shift
        if (a[:, 0].max() < X0 - 2) or (a[:, 0].min() > X1 + 2) or (a[:, 1].max() < Y0 - 2) or (a[:, 1].min() > Y1 + 2):
            continue
        bl.append((a - [X0, Y0]).tolist())
    seq.append(dict(rgb=col["rgb"], blocks=bl))
shape = (int((Y1 - Y0) * ppm), int((X1 - X0) * ppm))
pv = bench.render(shape, seq, np.array([0.0, 0.0]), ppm, scale=scale)
cols = np.array([(221, 221, 221)] + [tuple(q) for q in pal], np.uint8)
art = cols[lab[int(Y0 * ppm):int(Y0 * ppm) + shape[0], int(X0 * ppm):int(X0 * ppm) + shape[1]] + 1]
art = Image.fromarray(art).resize(pv.size, Image.LANCZOS)
pair = Image.new("RGB", (pv.width, pv.height * 2 + 8), "white")
pair.paste(art, (0, 0)); pair.paste(pv, (0, pv.height + 8))
dst = Path("diag/spike") / ("%s__%s.png" % (out.name, name))
pair.save(dst)
print(dst, pair.size, "box mm %.1f x %.1f" % (X1 - X0, Y1 - Y0))
