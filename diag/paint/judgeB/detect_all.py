#!/usr/bin/env python3
"""Judge B: what does each prototype's complex-artwork switch measure, on every test input and on
degraded copies of the flat logos (small, anti-aliased, JPEG, blown up, blurred, noisy, dithered)?

    python diag/paint/judgeB/detect_all.py [make]      "make" (re)writes the degraded copies first

Each engine's OWN detector is called on the picture exactly as its digitize() would see it
(its own load_image). Results: diag/paint/judgeB/detect.json and a table on stdout.
"""
import io
import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
import bench  # noqa: E402

DEG = HERE / "degraded"
ENGINES = ["paint-colour", "paint-flatten", "paint-layers", "paint-lettering"]
LIMITS = {"paint-colour": dict(flat=0.52, fit=0.74, kept=0.42), "paint-flatten": dict(flat=0.53, fit=0.74),
          "paint-layers": dict(flat=0.53, fit=0.745), "paint-lettering": dict(flat=0.53, fit=0.72)}
FLAT = {"saints": "samples/saints_input.png", "bull": "samples/bull_input.png", "frog": "samples/frog_input.webp"}
PAINTED = {"muuu": "samples/muuu_input.png", "dog": "samples/muuu_dog.png", "title": "samples/muuu_title.png",
           "muuujpg": "samples/muuu_onwhite.jpg"}
ORIGINALS = [("flat", "samples/saints_input.png"), ("flat", "samples/bull_input.png"), ("flat", "samples/frog_input.webp"),
             ("ambig", "samples/frog_reference.png"),
             ("flat", "diag/scorer/holdout_inputs/saints_half.png"), ("flat", "diag/scorer/holdout_inputs/saints_jpg75.jpg"),
             ("flat", "diag/scorer/holdout_inputs/saints_rot90.png"), ("flat", "jobs/d75899ad52/artwork.png"),
             ("painted", "samples/muuu_input.png"), ("painted", "samples/muuu_dog.png"),
             ("painted", "samples/muuu_title.png"), ("painted", "samples/muuu_onwhite.jpg")]


def on_white(im):
    im = im.convert("RGBA")
    bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
    return Image.alpha_composite(bg, im).convert("RGB")


def sized(im, px):
    f = px / max(im.size)
    return im.resize((max(1, round(im.width * f)), max(1, round(im.height * f))), Image.LANCZOS)


def make():
    DEG.mkdir(exist_ok=True)
    rng = np.random.default_rng(5)
    for name, src in FLAT.items():
        im = Image.open(ROOT / src)
        im = im.convert("RGBA")
        for px in (150, 250, 400, 600, 1000):
            s = sized(im, px)
            s.save(DEG / ("flat__%s_%d.png" % (name, px)))
            for q in (75, 40):
                on_white(s).save(DEG / ("flat__%s_%d_q%d.jpg" % (name, px, q)), quality=q)
        on_white(sized(im, 600)).save(DEG / ("flat__%s_600_q20.jpg" % name), quality=20)
        on_white(im).save(DEG / ("flat__%s_full_q20.jpg" % name), quality=20)
        on_white(im).save(DEG / ("flat__%s_full_q50.jpg" % name), quality=50)
        up = sized(im, 200).resize((round(im.width * 1200 / max(im.size)), round(im.height * 1200 / max(im.size))), Image.BICUBIC)
        up.save(DEG / ("flat__%s_blownup200to1200.png" % name))
        on_white(up).save(DEG / ("flat__%s_blownup200to1200_q60.jpg" % name), quality=60)
        up = sized(im, 350).resize((round(im.width * 1400 / max(im.size)), round(im.height * 1400 / max(im.size))), Image.BICUBIC)
        on_white(up).save(DEG / ("flat__%s_blownup350to1400_q70.jpg" % name), quality=70)
        on_white(im).filter(ImageFilter.GaussianBlur(2)).save(DEG / ("flat__%s_blur2.png" % name))
        on_white(im).filter(ImageFilter.GaussianBlur(4)).save(DEG / ("flat__%s_blur4.png" % name))
        a = np.asarray(on_white(im)).astype(np.float32)
        for sg in (3, 6):
            n = np.clip(a + rng.normal(0, sg, a.shape), 0, 255).astype(np.uint8)
            Image.fromarray(n).save(DEG / ("flat__%s_noise%d_q85.jpg" % (name, sg)), quality=85)
        on_white(sized(im, 500)).convert("P", palette=Image.ADAPTIVE, colors=16).save(DEG / ("flat__%s_500_gif16.gif" % name))
        on_white(sized(im, 500)).quantize(colors=8, dither=Image.FLOYDSTEINBERG).save(DEG / ("flat__%s_500_dither8.png" % name))
        dark = Image.new("RGBA", im.size, (24, 28, 40, 255))            # the logo placed on a dark backdrop, as a JPEG
        Image.alpha_composite(dark, im).convert("RGB").save(DEG / ("flat__%s_ondark_q80.jpg" % name), quality=80)
    for name, src in PAINTED.items():
        im = Image.open(ROOT / src).convert("RGBA")
        for px in (2000, 1200, 800, 500, 300):
            if px < max(im.size):
                sized(im, px).save(DEG / ("painted__%s_%d.png" % (name, px)))
        on_white(sized(im, 1200)).save(DEG / ("painted__%s_1200_q60.jpg" % name), quality=60)
        on_white(sized(im, 1500)).filter(ImageFilter.GaussianBlur(3)).save(DEG / ("painted__%s_1500_blur3.png" % name))


def measure(name, eng, path):
    rgb, alpha = eng.load_image(str(path))
    if name == "paint-colour":
        m = eng.paint_measure(rgb, alpha)
        return dict(flat=m["flat"], fit=m["fit"], kept=m["kept"], on=bool(m["painted"]))
    if name == "paint-flatten":
        m = eng.paint_measure(rgb, alpha)
        return dict(flat=m["flat"], fit=m["near"], on=bool(m["complex"]))
    if name == "paint-layers":
        seen = {}
        eng.separate_colours(rgb, alpha, seen)
        return dict(flat=seen["flat_share"], fit=seen["palette_fit"], on=eng.paint_detect(seen) is not None)
    on, f, n = eng.paint_detect(rgb, alpha)
    return dict(flat=f, fit=n, on=bool(on))


def main():
    if "make" in sys.argv or not DEG.exists():
        make()
    files = [(kind, ROOT / p) for kind, p in ORIGINALS]
    files += [("flat" if p.name.startswith("flat__") else "painted", p) for p in sorted(DEG.iterdir())]
    engs = {n: bench.load_module(ROOT / "engines" / n / "digitize.py", "digitize_" + n.replace("-", "_")) for n in ENGINES}
    rows = []
    for kind, p in files:
        row = dict(kind=kind, file=str(p.relative_to(ROOT)), size=list(Image.open(p).size))
        for n in ENGINES:
            t0 = time.time()
            try:
                m = measure(n, engs[n], p)
                lim = LIMITS[n]
                gaps = {k: m[k] - lim[k] for k in lim}                       # positive = on the flat side of that limit
                m["margin"] = -max(gaps.values()) if kind == "painted" else max(gaps.values())   # positive = decided right, by this much
                m["right"] = True if kind == "ambig" else bool(m["on"] == (kind == "painted"))
            except BaseException as e:  # noqa: BLE001
                m = dict(error="%s: %s" % (type(e).__name__, e))
            m["seconds"] = round(time.time() - t0, 2)
            row[n] = m
        rows.append(row)
        cells = []
        for n in ENGINES:
            m = row[n]
            if "error" in m:
                cells.append("ERROR %-30s" % m["error"][:30])
            else:
                cells.append("%.3f %.3f %s %s%+.3f" % (m["flat"], m["fit"], ("%.3f" % m["kept"]) if "kept" in m else "  -  ",
                                                    "PAINT" if m["on"] else "flat ", m["margin"]))
        print("%-7s %-46s %-11s | %s" % (kind, p.name[:46], "%dx%d" % tuple(row["size"]), " | ".join(cells)))
        sys.stdout.flush()
    (HERE / "detect.json").write_text(json.dumps(rows, indent=1))
    print("\ncolumns per engine (%s): flat share, palette fit, contrast kept (paint-colour only), decision, margin" % ", ".join(ENGINES))
    print("margin: for a flat logo, how far its best measure lies ABOVE that engine's limit; for a painted piece, how far its worst measure lies BELOW. Negative = decided wrong.")
    for n in ENGINES:
        wrong = [r["file"] for r in rows if "error" not in r[n] and not r[n]["right"]]
        errs = [r["file"] for r in rows if "error" in r[n]]
        print("%-16s wrong decisions: %d  errors: %d" % (n, len(wrong), len(errs)))
        for w in wrong:
            print("      wrong: %s" % w)
        for w in errs:
            print("      error: %s" % w)


if __name__ == "__main__":
    main()
