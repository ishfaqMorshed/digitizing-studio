"""crop.py <case> <x0mm> <y0mm> <x1mm> <y1mm> <out.png> [zoom]  -> source | source labels | vector | diff"""
import sys; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from common import *
from PIL import ImageDraw
def make(name, x0, y0, x1, y1, outp, zoom=None, extra=None):
    out = ROOT/"diag/vector"
    d = np.load(out/("%s_labels.npz" % name))
    labs, labv, palv = d["labs"], d["labv"], d["palv"]
    src = np.asarray(Image.open(out/("%s_src_work.png" % name)).convert("RGB"))
    P = 16
    sl = (slice(int(y0*P), int(y1*P)), slice(int(x0*P), int(x1*P)))
    a = src[sl]; b = colourise(labs[sl], palv); c = colourise(labv[sl], palv)
    diff = labs[sl] != labv[sl]
    dpic = (0.35*c + 0.65*255).astype(np.uint8); dpic[diff] = (230, 0, 160)
    panels = [("source image", a), ("source labels (separate_colours)", b), ("vector (read_svg)", c), ("difference", dpic)]
    if extra:
        for lab_, e in extra: panels.append((lab_, e[sl]))
    h, w = a.shape[:2]
    z = zoom or max(1, int(900 // w))
    ims = [Image.fromarray(p).resize((w*z, h*z), Image.NEAREST) for _, p in panels]
    ncol = 2 if w*z*len(ims) > 1900 else len(ims)
    nrow = -(-len(ims)//ncol)
    sheet = Image.new("RGB", (ncol*(w*z+6), nrow*(h*z+22)), "white")
    dr = ImageDraw.Draw(sheet)
    for i, im in enumerate(ims):
        x, y = (i % ncol)*(w*z+6), (i//ncol)*(h*z+22)
        sheet.paste(im, (x, y+22)); dr.text((x+3, y+4), panels[i][0], fill="black")
    sheet.save(outp)
    print(outp, sheet.size)
if __name__ == "__main__":
    a = sys.argv
    make(a[1], *map(float, a[2:6]), a[6], int(a[7]) if len(a) > 7 else None)
