"""view_tails.py <case> x0 y0 x1 y1 out.png zoom : source | vector | after clean_tails (removed = magenta) | kept/dropped by analysis"""
import sys; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from common import *
from PIL import ImageDraw
name = sys.argv[1]; x0, y0, x1, y1 = map(float, sys.argv[2:6]); outp = sys.argv[6]; z = int(sys.argv[7])
dg = load(); P = dg.PPM
case = CASES[name]
vec = ROOT/"bench_ref"/(case.get("vector", name) + "_vector.svg")
lab_t, pal, size = dg.read_svg(vec, case["args"].get("width_mm"), case["args"].get("height_mm"), set())
lab = dg.clean_tails(lab_t, len(pal))
src = np.asarray(Image.open(ROOT/"diag/vector"/("%s_src_work.png" % name)).convert("RGB"))
drop = np.asarray(Image.open(ROOT/"diag/vector"/("%s_dropped.png" % name)).convert("RGB"))
sl = (slice(int(y0*P), int(y1*P)), slice(int(x0*P), int(x1*P)))
a = src[sl]; b = colourise(lab_t, pal)[sl]
c = (0.45*colourise(lab, pal)[sl] + 0.55*255).astype(np.uint8); c[(lab != lab_t)[sl]] = (230, 0, 160)
d = drop[sl]
panels = [("source image", a), ("reference vector (read_svg)", b), ("clean_tails: magenta = pixels re-assigned", c), ("analysis: grey=fill, blue=line work, magenta=never stitched", d)]
h, w = a.shape[:2]
ims = [Image.fromarray(p).resize((w*z, h*z), Image.NEAREST) for _, p in panels]
sheet = Image.new("RGB", (2*(w*z+6), 2*(h*z+22)), "white"); dr = ImageDraw.Draw(sheet)
for i, im in enumerate(ims):
    x, y = (i % 2)*(w*z+6), (i//2)*(h*z+22)
    sheet.paste(im, (x, y+22)); dr.text((x+3, y+4), panels[i][0], fill="black")
sheet.save(outp); print(outp, sheet.size)
