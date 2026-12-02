"""Reviewer check: degraded copies of ALL THREE real sources (the author only degraded saints), label maps from
separate_colours, baseline against the deliverable.  Writes copies under diag/review-palette/real/ ."""
import sys, io, time
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter
ROOT = Path(__file__).resolve().parents[2]; HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT/"diag/p1b"))
from p1b_common import load, used, fmt
OUT = HERE/"real"; OUT.mkdir(exist_ok=True)
SRC = {"saints": ROOT/"samples/saints_input.png", "bull": ROOT/"samples/bull_input.png", "frog": ROOT/"samples/frog_input.webp"}


def variants(name, path):
    im = Image.open(path).convert("RGBA"); W, H = im.size
    white = Image.new("RGBA", im.size, (255, 255, 255, 255)); flat = Image.alpha_composite(white, im).convert("RGB")
    out = {}
    def save(tag, img, **kw):
        ext = ".jpg" if "quality" in kw else ".png"
        p = OUT/("%s_%s%s" % (name, tag, ext)); img.save(p, **kw); out[tag] = p
    out["orig"] = path
    save("flat", flat)
    for q in (90, 75, 60, 40):
        save("jpg%d" % q, flat, quality=q)
    save("jpg75_444", flat, quality=75, subsampling=0)
    half = im.resize((W//2, H//2), Image.LANCZOS); save("half", half)
    save("half_bicubic", im.resize((W//2, H//2), Image.BICUBIC))
    save("half_jpg75", flat.resize((W//2, H//2), Image.LANCZOS), quality=75)
    save("third", im.resize((W//3, H//3), Image.LANCZOS))
    save("x2_bicubic", im.resize((W*2, H*2), Image.BICUBIC))
    save("blur1", flat.filter(ImageFilter.GaussianBlur(1.0)))
    save("blur2_jpg80", flat.filter(ImageFilter.GaussianBlur(2.0)), quality=80)
    rng = np.random.default_rng(7)
    a = np.asarray(flat).astype(np.float32)
    save("noise2", Image.fromarray(np.clip(a + rng.normal(0, 2, a.shape), 0, 255).astype(np.uint8)))
    save("noise4_jpg85", Image.fromarray(np.clip(a + rng.normal(0, 4, a.shape), 0, 255).astype(np.uint8)), quality=85)
    save("gif32", flat.quantize(32, dither=Image.NONE).convert("RGB"))
    save("gif16_dither", flat.quantize(16, dither=Image.FLOYDSTEINBERG).convert("RGB"))
    save("sharpen_jpg80", flat.filter(ImageFilter.UnsharpMask(radius=2, percent=150, threshold=0)), quality=80)
    # re-saved twice as JPEG (a logo that has been passed around)
    b = io.BytesIO(); flat.save(b, "JPEG", quality=70); b.seek(0)
    save("jpg70x2", Image.open(b).convert("RGB").resize((int(W*0.8), int(H*0.8)), Image.BILINEAR), quality=70)
    return out


if __name__ == "__main__":
    engines = [("base", load("engines/baseline")), ("p1b", load("engines/p1b-palette"))]
    only = sys.argv[1:]
    print("%-8s %-14s %-22s %-22s %s" % ("source", "copy", "baseline n (sec)", "p1b n (sec)", "same label map?  palettes if different"))
    for name, path in SRC.items():
        if only and name not in only: continue
        for tag, p in variants(name, path).items():
            res = []
            for en, dg in engines:
                t = time.time(); rgb, alpha = dg.load_image(str(p)); lab, pal = dg.separate_colours(rgb, alpha); dt = time.time() - t
                res.append((lab, pal, used(lab, pal), dt))
            (l0, p0, u0, t0), (l1, p1, u1, t1) = res
            same = l0.shape == l1.shape and len(p0) == len(p1) and np.array_equal(l0, l1) and np.allclose(p0, p1)
            extra = "" if same else "  base: %s | p1b: %s" % (" ".join(fmt(p0[k]) for k in u0), " ".join(fmt(p1[k]) for k in u1))
            print("%-8s %-14s %-22s %-22s %s%s" % (name, tag, "%d (%.1fs)" % (len(u0), t0), "%d (%.1fs)" % (len(u1), t1), "same" if same else "DIFFERENT", extra), flush=True)
