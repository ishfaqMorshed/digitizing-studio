"""Picture of what colour separation returns: source | baseline | plan prototypes | deliverable, one row per
chosen synthetic image.  Each label is painted in its palette colour, fabric light grey; the number of
colours is written in the corner.  -> diag/p1b/labels_sheet.png"""
import sys; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from p1b_common import *
from PIL import ImageDraw, ImageFont
ROWS = ["gold_orange_half.png", "navy_black.png", "thin_gold_jpg75.jpg", "blend_fringe.png", "two_greys.png", "near_black.png"]
ENG = [("baseline", "engines/baseline"), ("plan prototypes", "diag/p1b/eng/plan_port"), ("p1b-palette", "engines/p1b-palette")]
W = 360; font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 20)
sheet = Image.new("RGB", (W*4, (W + 4)*len(ROWS)), (255, 255, 255)); d = ImageDraw.Draw(sheet)
engs = [(n, load(p)) for n, p in ENG]
for r, f in enumerate(ROWS):
    src = Image.open(HERE/"synth"/f).convert("RGBA"); bg = Image.new("RGBA", src.size, (221, 221, 221, 255))
    sheet.paste(Image.alpha_composite(bg, src).convert("RGB").resize((W, W), Image.LANCZOS), (0, r*(W + 4)))
    d.text((6, r*(W + 4) + 4), f, fill=(0, 0, 0), font=font)
    for c, (n, dg) in enumerate(engs):
        rgb, alpha = dg.load_image(str(HERE/"synth"/f)); lab, pal = dg.separate_colours(rgb, alpha)
        cols = np.array([(221, 221, 221)] + [tuple(int(round(v)) for v in p) for p in pal], np.uint8)
        sheet.paste(Image.fromarray(cols[lab + 1]).resize((W, W), Image.NEAREST), ((c + 1)*W, r*(W + 4)))
        d.text(((c + 1)*W + 6, r*(W + 4) + 4), "%s: %d colours" % (n, len(used(lab, pal))), fill=(0, 0, 0), font=font)
sheet.save(HERE/"labels_sheet.png")
