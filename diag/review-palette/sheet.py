"""Reviewer: picture of the label maps (not stitches): artwork | baseline | deliverable | reviewer prototype f1."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
ROOT = Path(__file__).resolve().parents[2]; HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT/"diag/p1b"))
from p1b_common import load, used
engines = [("baseline", load("engines/baseline")), ("p1b-palette (deliverable)", load("engines/p1b-palette")), ("reviewer prototype f1", load("diag/review-palette/eng/f1"))]
names = sys.argv[2:]; T = 420
f = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 18)
sheet = Image.new("RGB", (T*4 + 50, (T + 34)*len(names)), (255, 255, 255)); d = ImageDraw.Draw(sheet)
for r, name in enumerate(names):
    p = HERE/"synth"/name
    src = Image.alpha_composite(Image.new("RGBA", Image.open(p).size, (221, 221, 221, 255)), Image.open(p).convert("RGBA")).convert("RGB")
    sheet.paste(src.resize((T, T), Image.LANCZOS), (0, r*(T + 34) + 30)); d.text((4, r*(T + 34) + 6), "artwork: " + name, fill=(0, 0, 0), font=f)
    for c, (en, dg) in enumerate(engines):
        rgb, alpha = dg.load_image(str(p)); lab, pal = dg.separate_colours(rgb, alpha)
        cols = np.array([(221, 221, 221)] + [tuple(int(round(v)) for v in q) for q in pal], np.uint8)
        im = Image.fromarray(cols[lab + 1]).resize((T, T), Image.NEAREST)
        x = (c + 1)*T + 10*(c + 1)
        sheet.paste(im, (x, r*(T + 34) + 30)); d.text((x + 4, r*(T + 34) + 6), "%s: %d colours" % (en, len(used(lab, pal))), fill=(0, 0, 0), font=f)
sheet.save(HERE/sys.argv[1]); print("saved", HERE/sys.argv[1])
