"""Where does the valley test start to split?  Two solid inks A and B share an edge inside a black ring;
B is moved away from A in steps.  Prints, per engine, 2 (two threads), 1 (merged) for full / half / JPEG 75.
pair_sweep.py <engine> [<engine> ...]"""
import sys, io; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from p1b_common import *
from PIL import ImageDraw
from skimage.color import rgb2lab, deltaE_ciede2000
engines = [(e, load(e)) for e in sys.argv[1:]]
TMP = HERE/"synth"/"_sweep"; TMP.mkdir(exist_ok=True)
FAM = [("grey 128 lighter", (128, 128, 128), (1, 1, 1)), ("grey 200 lighter", (200, 200, 200), (1, 1, 1)), ("black lighter", (0, 0, 0), (1, 1, 1)),
       ("white darker", (255, 255, 255), (-1, -1, -1)), ("white to cream", (255, 255, 255), (0, -0.24, -0.97)),
       ("red darker", (225, 30, 35), (-0.93, -0.25, -0.26)), ("gold to orange", (253, 190, 12), (0, -1, 0)),
       ("blue darker", (30, 70, 200), (0, 0, -1)), ("green darker", (30, 160, 60), (0, -1, 0)), ("navy darker", (20, 30, 90), (-0.2, -0.3, -0.93))]
STEPS = (12, 16, 20, 24, 28, 32)


def lab(c): return rgb2lab(np.array(c, float).reshape(1, 1, 3)/255.0).reshape(3)


def draw(a, b):
    ss, n = 3, 900
    im = Image.new("RGBA", (n*ss, n*ss), (255, 255, 255, 0)); d = ImageDraw.Draw(im)
    d.ellipse([60*ss, 60*ss, 840*ss, 840*ss], fill=(120, 20, 140, 255))                 # far third colour as outline
    d.ellipse([90*ss, 90*ss, 810*ss, 810*ss], fill=tuple(a) + (255,))
    d.chord([90*ss, 90*ss, 810*ss, 810*ss], -70, 110, fill=tuple(b) + (255,))            # B on the right, slanted edge
    d.ellipse([230*ss, 330*ss, 370*ss, 470*ss], fill=tuple(b) + (255,))                  # a B island inside A
    im = im.resize((n, n), Image.LANCZOS); x = np.asarray(im).copy(); x[x[..., 3] == 0, :3] = 255
    return Image.fromarray(x)


def count(dg, path, a, b):
    rgb, alpha = dg.load_image(str(path)); lab_, pal = dg.separate_colours(rgb, alpha)
    u = [k for k in used(lab_, pal) if np.linalg.norm(pal[k] - np.array([120, 20, 140.])) > 40]
    return len(u)


print("%-18s %-5s %-16s %-6s " % ("family", "RGB", "B", "dE00") + "  ".join("%-22s" % e.split("/")[-1] for e, _ in engines))
print(" "*49 + "  ".join("%-22s" % "full half jpg75" for _ in engines))
for name, a, dirn in FAM:
    u = np.array(dirn, float); u /= np.linalg.norm(u)
    for s in STEPS:
        b = tuple(int(v) for v in np.clip(np.round(np.array(a, float) + u*s), 0, 255))
        im = draw(a, b)
        im.save(TMP/"p.png"); im.resize((450, 450), Image.LANCZOS).save(TMP/"p_half.png")
        Image.alpha_composite(Image.new("RGBA", im.size, (255, 255, 255, 255)), im).convert("RGB").save(TMP/"p.jpg", quality=75)
        row = "%-18s %-5.1f %-16s %-6.1f " % (name, np.linalg.norm(np.array(a, float) - np.array(b, float)), b, deltaE_ciede2000(lab(a), lab(b)))
        for e, dg in engines:
            row += "%-24s" % ("   %d    %d    %d" % tuple(count(dg, TMP/f, a, b) for f in ("p.png", "p_half.png", "p.jpg")))
        print(row, flush=True)
