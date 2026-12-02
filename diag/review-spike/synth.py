"""Reviewer's synthetic artwork for the ground rule: cases where a digitizer WOULD lay a dark ground
under lettering (banners) and cases where one must not (eyes, stripes). Drawn with PIL, no real order."""
import importlib.util, json, sys, time
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "diag/review-spike/synth"
F = "/System/Library/Fonts/Supplemental/"
def font(name, size): return ImageFont.truetype(F + name, size)
def text_centre(d, box, s, f, fill, stroke=None, sw=0):
    l, t, r, b = d.textbbox((0, 0), s, font=f, stroke_width=sw)
    x = (box[0] + box[2]) / 2 - (l + r) / 2; y = (box[1] + box[3]) / 2 - (t + b) / 2
    d.text((x, y), s, font=f, fill=fill, stroke_width=sw, stroke_fill=stroke)

def banner_navy():            # white word on a navy banner, plenty of banner showing (typical team banner)
    im = Image.new("RGBA", (1400, 560), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle([20, 20, 1380, 540], 70, fill=(20, 30, 90, 255))
    text_centre(d, (20, 20, 1380, 540), "EAGLES", font("Arial Black.ttf", 250), (255, 255, 255, 255))
    return im
def banner_navy_small():      # same banner, smaller word: more ground than letters
    im = Image.new("RGBA", (1400, 560), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle([20, 20, 1380, 540], 70, fill=(20, 30, 90, 255))
    text_centre(d, (20, 20, 1380, 540), "EAGLES", font("Arial Black.ttf", 160), (255, 255, 255, 255))
    return im
def patch_two_lines():        # black oval patch, gold word above white word, red rim
    im = Image.new("RGBA", (1300, 900), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.ellipse([10, 10, 1290, 890], fill=(200, 20, 20, 255)); d.ellipse([50, 50, 1250, 850], fill=(0, 0, 0, 255))
    text_centre(d, (50, 150, 1250, 470), "RIVER", font("Georgia Bold.ttf", 250), (255, 200, 0, 255))
    text_centre(d, (50, 440, 1250, 760), "CITY", font("Georgia Bold.ttf", 250), (255, 255, 255, 255))
    return im
def dense_word():             # like saints: letters dominate a black field, with a gold keyline
    im = Image.new("RGBA", (1500, 520), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle([10, 10, 1490, 510], 40, fill=(0, 0, 0, 255))
    text_centre(d, (10, 10, 1490, 510), "STORM", font("Impact.ttf", 430), (210, 210, 210, 255))
    return im
def panda():                  # must NOT fire: black eye patches each hold one white eye with a black pupil
    im = Image.new("RGBA", (1000, 1000), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.ellipse([170, 40, 400, 270], fill=(0, 0, 0, 255)); d.ellipse([600, 40, 830, 270], fill=(0, 0, 0, 255))
    d.ellipse([100, 150, 900, 950], fill=(0, 0, 0, 255)); d.ellipse([130, 180, 870, 920], fill=(255, 255, 255, 255))
    for cx in (350, 650):
        d.ellipse([cx - 110, 380, cx + 110, 640], fill=(0, 0, 0, 255)); d.ellipse([cx - 50, 450, cx + 50, 550], fill=(255, 255, 255, 255))
        d.ellipse([cx - 22, 478, cx + 22, 522], fill=(0, 0, 0, 255))
    d.ellipse([450, 660, 550, 730], fill=(0, 0, 0, 255))
    return im
def striped_ball():           # must NOT fire: red ball with white stripes and a black outline
    im = Image.new("RGBA", (1000, 1000), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.ellipse([40, 40, 960, 960], fill=(0, 0, 0, 255)); d.ellipse([90, 90, 910, 910], fill=(210, 20, 20, 255))
    mask = Image.new("L", (1000, 1000), 0); ImageDraw.Draw(mask).ellipse([90, 90, 910, 910], fill=255)
    st = Image.new("RGBA", (1000, 1000), (0, 0, 0, 0)); sd = ImageDraw.Draw(st)
    for x in (230, 450, 670):
        sd.rectangle([x, 0, x + 100, 1000], fill=(255, 255, 255, 255))
    im.paste(st, (0, 0), Image.composite(st.split()[3], Image.new("L", (1000, 1000), 0), mask))
    return im
def cat_eyes():               # must NOT fire: black cat head, two green eyes (a few small lights in a big dark shape)
    im = Image.new("RGBA", (1000, 900), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.polygon([(150, 380), (200, 40), (430, 250)], fill=(0, 0, 0, 255)); d.polygon([(850, 380), (800, 40), (570, 250)], fill=(0, 0, 0, 255))
    d.ellipse([100, 150, 900, 860], fill=(0, 0, 0, 255))
    for cx in (350, 650):
        d.ellipse([cx - 90, 400, cx + 90, 520], fill=(120, 220, 60, 255)); d.ellipse([cx - 18, 410, cx + 18, 510], fill=(0, 0, 0, 255))
    d.polygon([(460, 600), (540, 600), (500, 650)], fill=(240, 130, 160, 255))
    return im

CASES = [("banner_navy", banner_navy, 90, True), ("banner_navy_small", banner_navy_small, 90, True), ("patch_two_lines", patch_two_lines, 85, True),
         ("dense_word", dense_word, 90, True), ("panda", panda, 60, False), ("striped_ball", striped_ball, 60, False), ("cat_eyes", cat_eyes, 60, False)]
if __name__ == "__main__":
    eng_dir = (ROOT / sys.argv[1]).resolve(); tag = sys.argv[2]
    sys.path.insert(0, str(eng_dir))
    spec = importlib.util.spec_from_file_location("digitize", eng_dir / "digitize.py"); eng = importlib.util.module_from_spec(spec); spec.loader.exec_module(eng)
    sizes = [float(v) for v in sys.argv[3:]] or [None]
    for name, fn, w, want in CASES:
        p = OUT / (name + ".png")
        if not p.exists(): fn().save(p)
        for sz in sizes:
            width = sz or w
            o = OUT / tag / ("%s_%g" % (name, width)); o.parent.mkdir(exist_ok=True)
            try:
                s = eng.digitize(str(p), str(o), width_mm=width, machine="Tajima", fabric="twill")
            except BaseException as e:
                print("%-18s %5g mm ERROR %s: %s" % (name, width, type(e).__name__, e)); continue
            dec = s.get("decisions", [])
            f = [r for r in dec if r["kind"] == "field"]
            g = [r for r in f if r["decision"] == "ground"]
            best = max(f, key=lambda r: r["ratio"], default=None)
            st = json.loads(Path(str(o) + "_stitches.json").read_text())
            print("%-18s %5g mm  expected %-9s got %-9s %s | best field %s | passes %s | trims %d" % (
                name, width, "GROUND" if want else "no ground", "GROUND" if g else "no ground", "ok  " if bool(g) == want else "MISS",
                ("%s ratio %.2f margin %+.2f shapes %d dark %.0f mm2" % (best["colour"], best["ratio"], best["margin"], best["shapes_in_field"], best["dark_mm2"])) if best else "none (no candidate piece)",
                " > ".join("%s:%d" % (c["name"], len(c["blocks"])) for c in st["colours"]), s["trims"]))
