"""Designs added in the fix round, drawn before any rule was changed (colours and wanted thread counts are
fixed in this file; nothing is tuned to pass).  They probe the rules the fix touches, with colour pairs and
layouts that are in neither the original author's set nor the reviewer's:

  thin_pair_outline    two thin inks side by side that the OLD rule could merge into each other: dark-green
                       lettering with a navy outline (72.8 RGB apart), neither with a solid core
  cream_gold_outline   thin cream lettering with a thin gold outline on a red panel, a solid orange (30 RGB
                       from the gold) elsewhere that the gold never touches
  blur_outlined_text   thin navy lettering with a thin gold outline, the whole picture slightly out of focus
  blur_lines           thin black lines softened so they never reach black (a dilution of black by the yellow
                       under them), with solid black elsewhere: they must stay black, not become a thread
  hairlines_upscaled   the same situation from a 325 px logo enlarged four times
  blur_lines_apart     the same again, but the solid black never touches the yellow the lines lie on, so the
                       diluted line colour appears nowhere else in the picture
  diag_pairs           three pairs of real tones 26-28 RGB apart with the difference spread over the channels
  dark_pairs           black drawn four times with slightly different values (warm, cool, green, neutral)
                       beside a real navy: one black thread

Written to diag/fix-palette/synth/ as <name>.png (1300 px), _half.png, _jpg75.jpg, _half_jpg75.jpg, _truth.npy,
plus synth.json; and the harsher copies (JPEG 50, JPEG 30, quarter size, quarter-size JPEG 75) to synth/_stress/."""
import json
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
HERE = Path(__file__).resolve().parent
OUT = HERE/"synth"; (OUT/"_stress").mkdir(parents=True, exist_ok=True)
N, SS = 1300, 3
ARIALB = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"
ARIAL = "/System/Library/Fonts/Supplemental/Arial.ttf"
K, W = (0, 0, 0), (255, 255, 255)


class Canvas:
    """Draws the same shapes into an RGBA picture and an ink-index map, both at SS x n."""
    def __init__(s, inks, n=N, ss=SS):
        s.inks, s.n, s.ss = inks, n, ss
        s.im = Image.new("RGBA", (n*ss, n*ss), (255, 255, 255, 0)); s.ix = Image.new("L", (n*ss, n*ss), 255)
        s.d, s.di = ImageDraw.Draw(s.im), ImageDraw.Draw(s.ix); s.di.fontmode = "1"

    def col(s, i): return tuple(s.inks[i]) + (255,)
    def rect(s, i, box, r=0):
        b = [v*s.ss for v in box]; s.d.rounded_rectangle(b, r*s.ss, fill=s.col(i)); s.di.rounded_rectangle(b, r*s.ss, fill=i)
    def ell(s, i, box):
        b = [v*s.ss for v in box]; s.d.ellipse(b, fill=s.col(i)); s.di.ellipse(b, fill=i)
    def poly(s, i, pts):
        p = [(x*s.ss, y*s.ss) for x, y in pts]; s.d.polygon(p, fill=s.col(i)); s.di.polygon(p, fill=i)
    def line(s, i, pts, width):
        p = [(x*s.ss, y*s.ss) for x, y in pts]; w = int(round(width*s.ss))
        s.d.line(p, fill=s.col(i), width=w, joint="curve"); s.di.line(p, fill=i, width=w, joint="curve")
    def text(s, i, xy, t, size, font=ARIALB, stroke=0, stroke_ink=None):
        f = ImageFont.truetype(font, int(size*s.ss)); p = (xy[0]*s.ss, xy[1]*s.ss)
        if stroke:
            s.d.text(p, t, font=f, fill=s.col(stroke_ink), stroke_width=int(stroke*s.ss), stroke_fill=s.col(stroke_ink))
            s.di.text(p, t, font=f, fill=stroke_ink, stroke_width=int(stroke*s.ss), stroke_fill=stroke_ink)
        s.d.text(p, t, font=f, fill=s.col(i)); s.di.text(p, t, font=f, fill=i)
    def done(s):
        img = s.im.resize((s.n, s.n), Image.LANCZOS)
        t = np.asarray(s.ix)[s.ss//2::s.ss, s.ss//2::s.ss].astype(np.int16); t[t == 255] = -1
        a = np.asarray(img).copy(); a[a[..., 3] == 0, :3] = 255
        return Image.fromarray(a), t


def _blur(img, sigma):
    """Out-of-focus copy: colours blurred on white, the outline of the design kept sharp."""
    flat = Image.alpha_composite(Image.new("RGBA", img.size, (255, 255, 255, 255)), img).convert("RGB").filter(ImageFilter.GaussianBlur(sigma))
    a = np.dstack([np.asarray(flat), np.asarray(img)[..., 3]]).copy(); a[a[..., 3] == 0, :3] = 255
    return Image.fromarray(a)


def thin_pair_outline():
    """Thin dark-green lettering (stroke about 17 px, no solid core) with a thin navy outline (5 px), 72.8 RGB
    apart, on a white panel; black and red elsewhere."""
    inks = [K, (230, 20, 20), W, (10, 70, 30), (20, 30, 90)]
    c = Canvas(inks)
    c.rect(0, (50, 250, 1250, 1050), 70); c.rect(1, (85, 285, 1215, 1015), 50)
    c.rect(0, (140, 420, 1160, 880), 30); c.rect(2, (160, 440, 1140, 860), 20)
    c.text(3, (205, 480), "GREEN & NAVY", 105, ARIAL, stroke=5, stroke_ink=4)
    c.text(3, (205, 640), "THIN LETTERS", 105, ARIAL, stroke=5, stroke_ink=4)
    return c.done(), inks, ["black", "red", "white", "dark green", "navy"], [[0], [1], [2], [3], [4]]


def cream_gold_outline():
    """Thin cream lettering with a thin gold outline on a red panel; solid orange flames (30 RGB from the gold)
    elsewhere that the gold never touches; black frame."""
    inks = [K, (234, 1, 12), (254, 160, 11), (255, 233, 179), (253, 190, 12)]
    c = Canvas(inks)
    c.ell(0, (50, 50, 1250, 1250)); c.ell(1, (85, 85, 1215, 1215))
    for cx in (400, 650, 900):
        c.poly(0, [(cx - 110, 520), (cx - 60, 330), (cx, 180), (cx + 70, 340), (cx + 110, 520)])
        c.poly(2, [(cx - 90, 505), (cx - 45, 340), (cx, 220), (cx + 55, 350), (cx + 90, 505)])
    c.text(3, (215, 600), "CREAM INK", 150, ARIAL, stroke=5, stroke_ink=4)
    c.text(3, (330, 800), "GOLD EDGE", 110, ARIAL, stroke=4, stroke_ink=4)
    return c.done(), inks, ["black", "red", "orange", "cream", "gold"], [[0], [1], [2], [3], [4]]


def blur_outlined_text():
    """Thin navy lettering with a thin gold outline on a white panel, black and red elsewhere, the picture
    blurred with sigma 1.5 px (a slightly soft scan): soft edges AND two thin inks in one picture."""
    inks = [K, (200, 20, 30), W, (20, 30, 90), (253, 190, 12)]
    c = Canvas(inks)
    c.rect(0, (50, 200, 1250, 1100), 80); c.rect(1, (85, 235, 1215, 1065), 60)
    c.rect(0, (140, 440, 1160, 860), 30); c.rect(2, (160, 460, 1140, 840), 20)
    c.text(3, (200, 500), "SOFT NAVY", 160, stroke=7, stroke_ink=4)
    c.text(3, (290, 700), "GOLD OUTLINE 2025", 62, stroke=5, stroke_ink=4)
    img, t = c.done()
    return (_blur(img, 1.5), t), inks, ["black", "red", "white", "navy", "gold"], [[0], [1], [2], [3], [4]]


def _line_logo(c):
    c.ell(0, (60, 60, 1240, 1240)); c.ell(1, (100, 100, 1200, 1200))
    c.ell(2, (430, 250, 870, 690)); c.ell(0, (560, 380, 740, 560))


def blur_lines():
    """Solid black ring and pupil, yellow field, blue disc, and thin black lines on the yellow: twelve 9 px and
    twelve 6 px lines. Blurred with sigma 3 px, the lines peak at 87% and 68% black (33,29,4 and 79,70,10): a
    dilution of black by the yellow under them. A digitizer stitches them black."""
    inks = [K, (250, 220, 30), (30, 70, 200)]
    c = Canvas(inks); _line_logo(c)
    for i in range(12):
        y = 730 + i*34
        c.line(0, [(250 + 6*i, y), (620, y + 14)], 9); c.line(0, [(680, y + 14), (1050 - 6*i, y)], 6)
    img, t = c.done()
    return (_blur(img, 3.0), t), inks, ["black", "yellow", "blue"], [[0], [1], [2]]


def hairlines_upscaled():
    """A 325 px logo enlarged four times (bicubic): solid black ring and pupil, yellow field, blue disc, and
    black hairlines 1.6 px wide in the small picture, which come out as soft dark lines that never reach black."""
    inks = [K, (250, 220, 30), (30, 70, 200)]
    c = Canvas(inks, n=325, ss=4); k = 325/1300.0
    S = lambda *v: tuple(x*k for x in v)
    c.ell(0, S(60, 60, 1240, 1240)); c.ell(1, S(100, 100, 1200, 1200))
    c.ell(2, S(430, 250, 870, 690)); c.ell(0, S(560, 380, 740, 560))
    for i in range(12):
        y = 730 + i*34
        c.line(0, [S(250 + 6*i, y), S(620, y + 14)], 1.6); c.line(0, [S(680, y + 14), S(1050 - 6*i, y)], 1.6)
    img, t = c.done()
    a = np.asarray(img.resize((1300, 1300), Image.BICUBIC)).copy()
    a[..., 3] = np.where(a[..., 3] >= 128, 255, 0).astype(np.uint8); a[a[..., 3] == 0, :3] = 255
    return (Image.fromarray(a), np.repeat(np.repeat(t, 4, axis=0), 4, axis=1)), inks, ["black", "yellow", "blue"], [[0], [1], [2]]


def blur_lines_apart():
    """Red frame; a white panel with a solid black disc and a blue square; a yellow panel with sixteen 9 px black
    lines. Blurred with sigma 3 px the lines peak at 87% black (33,29,4), a dilution of black by yellow, and the
    solid black touches only white. The baseline stitches the lines black; so would a digitizer."""
    inks = [(230, 20, 20), W, K, (30, 70, 200), (250, 220, 30)]
    c = Canvas(inks)
    c.rect(0, (50, 250, 1250, 1050), 60); c.rect(1, (90, 290, 640, 1010), 30); c.rect(4, (680, 290, 1210, 1010), 30)
    c.ell(2, (170, 340, 560, 730)); c.rect(3, (220, 790, 510, 950), 20)
    for i in range(16):
        y = 350 + i*40
        c.line(2, [(740, y), (1150, y + 18)], 9)
    img, t = c.done()
    return (_blur(img, 3.0), t), inks, ["red", "white", "black", "blue", "yellow"], [[0], [1], [2], [3], [4]]


def diag_pairs():
    """Three pairs of real tones whose 26-28 RGB difference is spread over the channels, each pair solid and
    sharing a long edge: purple (120,40,160)/(136,56,144), brown (150,90,40)/(134,74,24), pink
    (240,150,170)/(226,134,152). Black frame, white ground."""
    inks = [K, W, (120, 40, 160), (136, 56, 144), (150, 90, 40), (134, 74, 24), (240, 150, 170), (226, 134, 152)]
    c = Canvas(inks)
    c.rect(0, (50, 50, 1250, 1250), 70); c.rect(1, (85, 85, 1215, 1215), 50)
    c.ell(2, (130, 130, 620, 620)); c.poly(3, [(375, 130), (620, 375), (375, 620)])
    c.rect(4, (680, 130, 1170, 620), 30); c.rect(5, (680, 390, 1170, 620), 0)
    c.rect(6, (130, 700, 1170, 1170), 40); c.ell(7, (420, 760, 880, 1110))
    return c.done(), inks, ["black", "white", "purple", "purple 2", "brown", "brown 2", "pink", "pink 2"], [[i] for i in range(8)]


def dark_pairs():
    """Black drawn four times with slightly different values in different objects: #000000, warm (26,8,8), cool
    (8,8,27) and green-black (10,24,10), 25-29 RGB from #000000; beside a real navy (20,30,90), red and white.
    One black thread."""
    inks = [K, (26, 8, 8), (8, 8, 27), (10, 24, 10), (20, 30, 90), (230, 20, 20), W]
    c = Canvas(inks)
    c.rect(5, (50, 50, 1250, 1250), 70); c.rect(6, (90, 90, 1210, 1210), 50)
    c.ell(0, (130, 130, 600, 600)); c.rect(1, (680, 130, 1170, 600), 40)
    c.rect(2, (130, 680, 600, 1170), 40); c.ell(3, (680, 680, 1170, 1170))
    c.rect(4, (520, 520, 780, 780), 30)
    return c.done(), inks, ["black", "warm black", "cool black", "green black", "navy", "red", "white"], [[0, 1, 2, 3], [4], [5], [6]]


DESIGNS = [thin_pair_outline, cream_gold_outline, blur_outlined_text, blur_lines, hairlines_upscaled, blur_lines_apart, diag_pairs, dark_pairs]

if __name__ == "__main__":
    meta = {}
    for fn in DESIGNS:
        (img, truth), inks, names, groups = fn(); name = fn.__name__
        flat = Image.alpha_composite(Image.new("RGBA", img.size, (255, 255, 255, 255)), img.convert("RGBA")).convert("RGB")
        h, q = (img.width//2, img.height//2), (img.width//4, img.height//4)
        img.save(OUT/(name + ".png")); flat.save(OUT/(name + "_jpg75.jpg"), quality=75)
        img.resize(h, Image.LANCZOS).save(OUT/(name + "_half.png")); flat.resize(h, Image.LANCZOS).save(OUT/(name + "_half_jpg75.jpg"), quality=75)
        flat.save(OUT/"_stress"/(name + "_jpg50.jpg"), quality=50); flat.save(OUT/"_stress"/(name + "_jpg30.jpg"), quality=30)
        img.resize(q, Image.LANCZOS).save(OUT/"_stress"/(name + "_quarter.png")); flat.resize(q, Image.LANCZOS).save(OUT/"_stress"/(name + "_quarter_jpg75.jpg"), quality=75)
        np.save(OUT/(name + "_truth.npy"), truth)
        meta[name] = dict(inks=[list(c) for c in inks], names=names, groups=groups, expected=len(groups), doc=" ".join(fn.__doc__.split()))
        print("%-20s %d inks drawn, %d threads wanted, ink areas %s" % (name, len(inks), len(groups), [int((truth == i).sum()) for i in range(len(inks))]))
    (OUT/"synth.json").write_text(json.dumps(meta, indent=1))
