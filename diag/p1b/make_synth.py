"""Synthetic colour-separation test set for the palette track.

Each design is drawn from flat inks at 3x and reduced, so every edge is anti-aliased; the ink index of every
pixel is kept as the ground truth.  Written to diag/p1b/synth/:
    <name>.png         full size (1200 px, transparent background)
    <name>_half.png    half size (600 px, LANCZOS)
    <name>_jpg75.jpg   full size flattened on white, JPEG quality 75 (PIL default 4:2:0 chroma)
    <name>_half_jpg75.jpg  half size JPEG quality 75 (extra stress, not required by the brief)
    <name>_truth.npy   ink index per pixel at full size (-1 = fabric)
    synth.json         inks, expected thread count and notes per design
Nothing here is tuned to pass: colours and expected counts are fixed in this file before the engine is run.
"""
import json, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
HERE = Path(__file__).resolve().parent
OUT = HERE/"synth"; OUT.mkdir(exist_ok=True)
N, SS = 1200, 3
FONT_BOLD = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"
FONT_IMPACT = "/System/Library/Fonts/Supplemental/Impact.ttf"

BLACK, WHITE = (0, 0, 0), (255, 255, 255)


class Canvas:
    """Draws the same shapes into an RGBA picture and an ink-index map, both at SS x N."""
    def __init__(self, inks, n=N, ss=SS):
        self.inks, self.n, self.ss = inks, n, ss
        self.img = Image.new("RGBA", (n*ss, n*ss), (255, 255, 255, 0))
        self.idx = Image.new("L", (n*ss, n*ss), 255)
        self.d, self.di = ImageDraw.Draw(self.img), ImageDraw.Draw(self.idx)
        self.di.fontmode = "1"                            # no anti-aliasing in the truth map

    def _s(self, pts):
        return [(x*self.ss, y*self.ss) for x, y in pts]

    def poly(self, ink, pts):
        self.d.polygon(self._s(pts), fill=self.inks[ink] + (255,)); self.di.polygon(self._s(pts), fill=ink)

    def ellipse(self, ink, box):
        b = [v*self.ss for v in box]
        self.d.ellipse(b, fill=self.inks[ink] + (255,)); self.di.ellipse(b, fill=ink)

    def rect(self, ink, box, radius=0):
        b = [v*self.ss for v in box]
        self.d.rounded_rectangle(b, radius*self.ss, fill=self.inks[ink] + (255,)); self.di.rounded_rectangle(b, radius*self.ss, fill=ink)

    def line(self, ink, pts, width):
        self.d.line(self._s(pts), fill=self.inks[ink] + (255,), width=int(round(width*self.ss)), joint="curve")
        self.di.line(self._s(pts), fill=ink, width=int(round(width*self.ss)), joint="curve")

    def ring(self, ink, box, width):
        b = [v*self.ss for v in box]; w = int(round(width*self.ss))
        self.d.ellipse(b, outline=self.inks[ink] + (255,), width=w); self.di.ellipse(b, outline=ink, width=w)

    def text(self, ink, xy, s, size, font=FONT_BOLD):
        f = ImageFont.truetype(font, int(size*self.ss)); p = (xy[0]*self.ss, xy[1]*self.ss)
        self.d.text(p, s, font=f, fill=self.inks[ink] + (255,)); self.di.text(p, s, font=f, fill=ink)

    def finish(self):
        img = self.img.resize((self.n, self.n), Image.LANCZOS)
        truth = np.asarray(self.idx)[self.ss//2::self.ss, self.ss//2::self.ss].astype(np.int16)
        truth[truth == 255] = -1
        a = np.asarray(img).copy(); a[a[..., 3] == 0, :3] = 255
        return Image.fromarray(a), truth


def flame(cv, ink, cx, base, w, h, lean=0.0):
    """A flame-like lick: polygon with a pointed tip."""
    pts = [(cx - w/2, base), (cx - w*0.55, base - h*0.35), (cx - w*0.25 + lean*h, base - h*0.70), (cx + lean*h, base - h),
           (cx + w*0.30 + lean*h, base - h*0.62), (cx + w*0.55, base - h*0.30), (cx + w/2, base)]
    cv.poly(ink, pts)


def d_gold_orange():
    """The saints pair, but with gold lying directly on orange (long shared edges) and a gold-only keyline."""
    inks = [BLACK, (234, 1, 12), (254, 160, 11), (253, 190, 12)]            # black, red, orange, gold
    cv = Canvas(inks)
    cv.ellipse(0, (60, 60, 1140, 1140)); cv.ellipse(1, (90, 90, 1110, 1110))
    for cx, w, h, lean in ((330, 250, 560, -0.05), (600, 330, 760, 0.0), (870, 250, 560, 0.05)):
        flame(cv, 0, cx, 980, w + 44, h + 40, lean); flame(cv, 2, cx, 968, w, h, lean)
        flame(cv, 3, cx, 968, w*0.52, h*0.60, lean)                           # gold core straight on orange
    cv.rect(0, (200, 960, 1000, 1040), 20)
    cv.ring(3, (120, 120, 1080, 1080), 7)                                     # thin gold keyline on red
    return cv, inks, ["black", "red", "orange", "gold"], "gold/orange 30.0 RGB apart, gold directly on orange; baseline loses one"


def d_gold_orange_rays():
    """Adversarial for the valley test: gold and orange only ever touch each other, in 30 px rays."""
    inks = [BLACK, (254, 160, 11), (253, 190, 12)]
    cv = Canvas(inks)
    cv.ellipse(0, (80, 80, 1120, 1120))
    c, R = 600.0, 500.0
    for i in range(48):
        a0, a1 = np.deg2rad(i*7.5), np.deg2rad((i + 1)*7.5)
        cv.poly(1 + i % 2, [(c, c), (c + R*np.cos(a0), c + R*np.sin(a0)), (c + R*np.cos(a1), c + R*np.sin(a1))])
    cv.ellipse(0, (470, 470, 730, 730))
    return cv, inks, ["black", "orange", "gold"], "48 alternating gold/orange rays, 0-65 px wide: the most shared edge per area a logo can have"


def d_navy_black():
    """Thin navy and dark-green lettering beside black: no solid core anywhere in either ink."""
    inks = [BLACK, WHITE, (20, 30, 90), (10, 70, 30), (230, 20, 20)]          # black, white, navy, dark green, red
    cv = Canvas(inks)
    cv.poly(0, [(150, 120), (1050, 120), (1050, 700), (600, 1120), (150, 700)])
    cv.poly(4, [(200, 170), (1000, 170), (1000, 400), (200, 400)])
    cv.rect(0, (110, 430, 1090, 760), 24); cv.rect(1, (128, 448, 1072, 742), 12)
    cv.text(2, (165, 462), "NAVY INK", 150)                                   # stroke about 26 px
    cv.text(3, (200, 640), "DARK GREEN LETTERING 2024", 56)                   # stroke about 9 px
    cv.line(2, [(240, 800), (600, 1030), (960, 800)], 8)                      # navy keyline on black
    cv.line(3, [(330, 790), (600, 962), (870, 790)], 8)                       # dark-green keyline on black: beside black on both sides
    return cv, inks, ["black", "white", "navy", "dark green", "red"], "navy 95.5 and dark green 75.4 RGB from black, lettering only; baseline turns both black"


def d_red_darkred():
    """Two reds 29 RGB apart, both in solid areas, sharing an edge."""
    inks = [BLACK, (225, 30, 35), (198, 22, 28), WHITE]
    cv = Canvas(inks)
    cv.ellipse(0, (100, 100, 1100, 1100)); cv.ellipse(2, (135, 135, 1065, 1065))
    cv.ellipse(1, (135, 135, 800, 1065))                                           # red on the left, dark-red crescent on the right
    cv.ellipse(0, (300, 300, 520, 520)); cv.ellipse(3, (330, 330, 490, 490))
    cv.poly(2, [(250, 700), (520, 760), (480, 900), (300, 860)])                 # a dark-red patch inside the red
    return cv, inks, ["black", "red", "dark red", "white"], "red/dark red 29.0 RGB apart; baseline merges them"


def d_two_greys():
    """Silver lettering with a darker grey drop shadow, 27.7 RGB apart."""
    inks = [BLACK, (206, 206, 206), (190, 190, 190), (30, 70, 200)]
    cv = Canvas(inks)
    cv.rect(0, (60, 300, 1140, 900), 60); cv.rect(3, (90, 330, 1110, 870), 40)
    cv.text(2, (158, 398), "GREY", 400, FONT_IMPACT)                             # shadow, offset
    cv.text(1, (140, 380), "GREY", 400, FONT_IMPACT)
    cv.rect(2, (140, 800, 1060, 850), 10)
    return cv, inks, ["black", "silver", "grey", "blue"], "two greys 27.7 RGB apart, shadow under lettering; baseline merges them"


def d_cream_white():
    """Cream page shadows on white pages, 24.7 RGB apart, inside a black outline."""
    inks = [BLACK, WHITE, (255, 249, 231), (20, 30, 90)]
    cv = Canvas(inks)
    cv.rect(3, (80, 250, 1120, 1000), 30)
    cv.poly(0, [(130, 300), (600, 360), (1070, 300), (1070, 900), (600, 960), (130, 900)])
    cv.poly(1, [(160, 335), (585, 390), (585, 925), (160, 870)]); cv.poly(1, [(615, 390), (1040, 335), (1040, 870), (615, 925)])
    cv.poly(2, [(430, 370), (585, 390), (585, 925), (430, 905)]); cv.poly(2, [(615, 390), (770, 370), (770, 905), (615, 925)])
    for y in (470, 560, 650, 740):
        cv.line(0, [(200, y), (400, y + 26)], 9); cv.line(0, [(800, y + 26), (1000, y)], 9)
    return cv, inks, ["black", "white", "cream", "navy"], "cream/white 24.7 RGB apart; baseline merges them"


def _soft_logo(n, ss, scale):
    """Small web logo drawn at n px and enlarged `scale` times (bicubic): every edge becomes a soft ramp."""
    inks = [BLACK, (30, 70, 200), (250, 220, 30), WHITE]
    cv = Canvas(inks, n=n, ss=ss); k = n/300.0
    S = lambda *v: tuple(x*k for x in v)
    cv.ellipse(0, S(20, 20, 280, 280)); cv.ellipse(2, S(32, 32, 268, 268))
    cv.poly(1, [S(150, 50), S(240, 200), S(60, 200)])
    cv.ellipse(0, S(118, 120, 182, 184)); cv.ellipse(3, S(128, 130, 172, 174))
    img, truth = cv.finish()
    return img, np.repeat(np.repeat(truth, scale, axis=0), scale, axis=1), inks


def _enlarge(img, size=1200):
    a = np.asarray(img.resize((size, size), Image.BICUBIC)).copy()
    a[..., 3] = np.where(a[..., 3] >= 128, 255, 0).astype(np.uint8); a[a[..., 3] == 0, :3] = 255
    return a


def _blurred_logo(sigma):
    """The logo drawn crisp at 1200 px, then Gaussian-blurred (an out-of-focus photo or a soft scan). From
    sigma 7 px the ramps are shallow enough to count as flat, so their colours reach the palette."""
    img, truth, inks = _soft_logo(1200, 3, 1)
    flat = Image.alpha_composite(Image.new("RGBA", img.size, (255, 255, 255, 255)), img).convert("RGB").filter(ImageFilter.GaussianBlur(sigma))
    a = np.dstack([np.asarray(flat), np.asarray(img)[..., 3]]).copy(); a[a[..., 3] == 0, :3] = 255
    return a, truth, inks


def d_blend_fringe():
    """A real blend fringe: the logo blurred with sigma 10 px (0.8% of its width). Every edge is a ramp about
    40 px wide whose colours are true blends of the two inks it separates (blue/yellow gives grey-greens,
    black/yellow olives, black/white greys); twelve of them reach the palette. None is an ink."""
    a, truth, inks = _blurred_logo(10)
    return (Image.fromarray(a), truth), inks, ["black", "blue", "yellow", "white"], "blurred logo: ramp colours reach the palette and must NOT become threads"


def d_blend_fringe_green():
    """The same blurred logo with an unrelated, sharp, solid green badge beside it. Green (100,190,100) is
    nearer in RGB to the blue/yellow ramp colours than blue or yellow are; the ramp must still go to the
    inks it lies between, not to the green."""
    a, truth, inks = _blurred_logo(10)
    yy, xx = np.mgrid[0:1200, 0:1200]
    rad = np.sqrt((xx - 1100.0)**2 + (yy - 100.0)**2)
    soft = np.clip(71 - rad, 0, 1)[..., None]                                       # 70 px badge, 1 px anti-aliased rim
    a[..., :3] = (a[..., :3]*(1 - soft) + np.array([100, 190, 100.])*soft).astype(np.uint8)
    a[..., 3] = np.maximum(a[..., 3], ((soft[..., 0] > 0.5)*255).astype(np.uint8)); a[a[..., 3] == 0, :3] = 255
    truth = truth.copy(); truth[rad <= 70] = 4
    return (Image.fromarray(a), truth), inks + [(100, 190, 100)], ["black", "blue", "yellow", "white", "green"], "ramp colours must merge into their own neighbours, not into the unrelated green"


def d_soft_thumbnail():
    """A 150 px thumbnail enlarged 8x (bicubic). Edges are soft but too steep to count as flat, so no ramp
    colour reaches the palette: a control that the easy kind of soft edge is untouched."""
    img, truth, inks = _soft_logo(150, 6, 8)
    return (Image.fromarray(_enlarge(img)), truth), inks, ["black", "blue", "yellow", "white"], "150 px thumbnail enlarged 8x: control"


def d_shadow_band():
    """Ambiguous on purpose, scored for information only: a 300 px logo enlarged 4x with a half-transparent
    black stroke round the blue triangle. The stroke is a constant dark-blue band (11,31,98), almost the
    navy of the lettering test, lying between blue and yellow. A digitizer could call it a dark outline
    (merge: 4 threads) or a navy keyline (keep: 5 threads); both are accepted."""
    img, truth, inks = _soft_logo(300, 4, 4)
    ov = Image.new("RGBA", (1200, 1200), (0, 0, 0, 0)); ImageDraw.Draw(ov).polygon([(600, 200), (960, 800), (240, 800)], outline=(0, 0, 0, 128), width=12)
    ov = ov.resize((300, 300), Image.LANCZOS)
    img = Image.alpha_composite(img, ov)
    stroke = np.asarray(ov.resize((1200, 1200), Image.BICUBIC))[..., 3] > 16
    truth[stroke & (truth >= 0)] = -2                                              # under the stroke: either reading is acceptable
    return (Image.fromarray(_enlarge(img)), truth), inks, ["black", "blue", "yellow", "white"], "half-transparent stroke band: 4 or 5 threads both accepted (information only)"


def d_orange_keyline():
    """Known-ambiguous: a real thin orange keyline between red and yellow fills. Its colour is a blend of its
    two neighbours, so by colour alone it cannot be told from an edge blend."""
    inks = [BLACK, (230, 20, 20), (250, 220, 30), (242, 120, 25)]
    cv = Canvas(inks)
    cv.ellipse(0, (80, 80, 1120, 1120)); cv.ellipse(1, (110, 110, 1090, 1090))
    cv.ellipse(3, (290, 290, 910, 910)); cv.ellipse(2, (302, 302, 898, 898))       # 12 px orange ring between red and yellow
    cv.text(3, (385, 520), "KEY", 180)                                             # orange lettering on yellow only
    return cv, inks, ["black", "red", "yellow", "orange"], "thin orange between red and yellow: a human counts 4; expected to be the rule's limit"


def d_one_ink_controls():
    """Negative controls for the valley test: things that must stay ONE thread.
    A smooth gold-to-orange gradient, and one red drawn in two near-identical values (11 RGB apart)."""
    inks = [BLACK, (253, 190, 12), (230, 20, 20)]
    cv = Canvas(inks)
    cv.rect(0, (60, 60, 1140, 1140), 50); cv.rect(1, (95, 95, 1105, 560), 30); cv.rect(2, (95, 600, 1105, 1105), 30)
    img, truth = cv.finish()
    a = np.asarray(img).copy().astype(np.float32)
    yy, xx = np.mgrid[0:N, 0:N]
    g = (truth == 1)
    t = np.clip((xx - 95)/1010.0, 0, 1)[..., None]
    grad = np.array([253, 190, 12.])*(1 - t) + np.array([254, 160, 11.])*t        # gradient fill across the top panel
    a[g, :3] = grad[g]
    r2 = (truth == 2) & (xx > 600)
    a[r2, :3] = np.array([236, 26, 27.])                                           # same red, 11 RGB away, hard edge
    return (Image.fromarray(a.astype(np.uint8)), truth), inks, ["black", "gold-orange gradient", "red"], "gradient and a near-duplicate red must stay one thread each"


def d_near_black():
    """Two blacks 29.4 RGB apart (#000000 and #111111, which fall in different histogram bins), both solid.
    A digitizer threads one black."""
    inks = [BLACK, (17, 17, 17), (230, 20, 20), WHITE]
    cv = Canvas(inks)
    cv.rect(2, (80, 80, 1120, 1120), 60)
    cv.ellipse(0, (150, 150, 620, 620)); cv.rect(1, (560, 560, 1050, 1050), 40)
    cv.ellipse(3, (300, 300, 470, 470))
    return cv, inks, ["black", "black #111111", "red", "white"], "two near-identical blacks: a human counts 3 threads"


def d_thin_gold():
    """Both rules at once: orange in solid flames, gold 30 RGB away but ONLY as a keyline and small lettering
    that never touch the orange. Gold has no solid core, so the fringe merge decides its fate."""
    inks = [BLACK, (234, 1, 12), (254, 160, 11), (253, 190, 12), (206, 206, 206)]
    cv = Canvas(inks)
    cv.ellipse(0, (60, 60, 1140, 1140)); cv.ellipse(1, (90, 90, 1110, 1110))
    for cx, w, h, lean in ((330, 230, 420, -0.05), (600, 300, 520, 0.0), (870, 230, 420, 0.05)):
        flame(cv, 0, cx, 600, w + 44, h + 40, lean); flame(cv, 2, cx, 588, w, h, lean)
    cv.rect(0, (150, 610, 1050, 900), 30)
    cv.text(3, (207, 647), "SAINTS", 190, FONT_IMPACT)                             # gold keyline = offset copy under the silver
    cv.text(4, (200, 640), "SAINTS", 190, FONT_IMPACT)
    cv.text(3, (330, 930), "EST. 1998", 70)                                        # small gold lettering on red
    return cv, inks, ["black", "red", "orange", "gold", "silver"], "thin gold (no core) 30 RGB from a solid orange it never touches"


# name, builder, groups of ink indices that are ONE thread (expected thread count = number of groups)
ONE = lambda n: [[i] for i in range(n)]
DESIGNS = [("gold_orange", d_gold_orange, ONE(4)), ("gold_orange_rays", d_gold_orange_rays, ONE(3)), ("navy_black", d_navy_black, ONE(5)),
           ("red_darkred", d_red_darkred, ONE(4)), ("two_greys", d_two_greys, ONE(4)), ("cream_white", d_cream_white, ONE(4)),
           ("blend_fringe", d_blend_fringe, ONE(4)), ("orange_keyline", d_orange_keyline, ONE(4)), ("one_ink_controls", d_one_ink_controls, ONE(3)),
           ("near_black", d_near_black, [[0, 1], [2], [3]]), ("blend_fringe_green", d_blend_fringe_green, ONE(5)),
           ("soft_thumbnail", d_soft_thumbnail, ONE(4)), ("thin_gold", d_thin_gold, ONE(5)), ("shadow_band", d_shadow_band, ONE(4))]
ALSO_OK = {"shadow_band": 5}                      # a second acceptable thread count (the extra colour must sit on the 'either' pixels)

if __name__ == "__main__":
    meta = {}
    for name, fn, groups in DESIGNS:
        expected = len(groups)
        cv, inks, names, note = fn()
        img, truth = cv.finish() if isinstance(cv, Canvas) else cv
        img.save(OUT/(name + ".png"))
        white = Image.new("RGBA", img.size, (255, 255, 255, 255)); flat = Image.alpha_composite(white, img).convert("RGB")
        flat.save(OUT/(name + "_jpg75.jpg"), quality=75)
        half = img.resize((img.width//2, img.height//2), Image.LANCZOS); half.save(OUT/(name + "_half.png"))
        flat.resize((img.width//2, img.height//2), Image.LANCZOS).save(OUT/(name + "_half_jpg75.jpg"), quality=75)
        np.save(OUT/(name + "_truth.npy"), truth)
        meta[name] = dict(inks=[list(c) for c in inks], names=names, groups=groups, expected=expected, also_ok=ALSO_OK.get(name), note=note, doc=' '.join(fn.__doc__.split()))
        print("%-18s %d inks drawn, expected threads %d, ink areas %s" % (name, len(inks), expected, [int((truth == i).sum()) for i in range(len(inks))]))
    (OUT/"synth.json").write_text(json.dumps(meta, indent=1))
