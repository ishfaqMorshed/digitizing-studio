"""crop_variant.py <variantfile> <x0mm y0mm x1mm y1mm> out.png zoom [enginename] : variant source | reference vector | variant vector | diff"""
import sys, os; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from common import *
from PIL import ImageDraw
f = sys.argv[1]; x0, y0, x1, y1 = map(float, sys.argv[2:6]); outp = sys.argv[6]; z = int(sys.argv[7]); eng = sys.argv[8] if len(sys.argv) > 8 else "baseline"
dg = load(); P = dg.PPM
tag = os.path.splitext(os.path.basename(f))[0]
O = ROOT/"diag/vector/variants_out"/eng
labr, palr, _ = dg.read_svg(ROOT/"bench_ref/saints_vector.svg", 88, 88, set())
vec = O/(tag + "_vector.svg")
lab, pal, _ = dg.read_svg(vec, 88, 88, set())
rgb, alpha = dg.load_image(str(ROOT/"diag/vector/variants"/f))
frame = svg_frame(vec, 88, 88)
src = warp_to_work(rgb, frame, lab.shape, cv2.INTER_CUBIC, (255, 255, 255))
def cut(a, shape_from):
    return a[int(y0*P):int(y1*P), int(x0*P):int(x1*P)]
a = cut(src, lab.shape); b = cut(colourise(labr, palr), labr.shape); c = cut(colourise(lab, pal), lab.shape)
panels = [("variant source: " + tag, a), ("reference vector (from pristine PNG)", b), ("vector from this variant", c)]
h = min(p.shape[0] for _, p in panels); w = min(p.shape[1] for _, p in panels)
ims = [Image.fromarray(p[:h, :w]).resize((w*z, h*z), Image.NEAREST) for _, p in panels]
ncol = 3 if 3*w*z < 1900 else 1
sheet = Image.new("RGB", (ncol*(w*z+6), (-(-3//ncol))*(h*z+22)), "white"); dr = ImageDraw.Draw(sheet)
for i, im in enumerate(ims):
    x, y = (i % ncol)*(w*z+6), (i//ncol)*(h*z+22)
    sheet.paste(im, (x, y+22)); dr.text((x+3, y+4), panels[i][0], fill="black")
sheet.save(outp); print(outp, sheet.size)
