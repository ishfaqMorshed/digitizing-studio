"""Reviewer's own synthetic colour situations (none of them in the author's set), drawn with separate code,
at 1400 px (the author used 1200), each saved full size, half size and JPEG 75, plus half-size JPEG 75.
    rsynth.py make            draws the pictures into diag/review-palette/synth/
    rsynth.py test <engine>.. label maps from separate_colours; per ink: which label owns it
"""
import sys, json
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[2]; HERE = Path(__file__).resolve().parent
OUT = HERE/"synth"; OUT.mkdir(exist_ok=True)
N, SS = 1400, 3
ARIALB = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"
IMPACT = "/System/Library/Fonts/Supplemental/Impact.ttf"
K, W = (0, 0, 0), (255, 255, 255)


class C:
    def __init__(s, inks, n=N):
        s.inks, s.n = inks, n
        s.im = Image.new("RGBA", (n*SS, n*SS), (255, 255, 255, 0)); s.ix = Image.new("L", (n*SS, n*SS), 255)
        s.d, s.di = ImageDraw.Draw(s.im), ImageDraw.Draw(s.ix); s.di.fontmode = "1"
    def col(s, i): return tuple(s.inks[i]) + (255,)
    def S(s, v): return [x*SS for x in v]
    def rect(s, i, box, r=0): s.d.rounded_rectangle(s.S(box), r*SS, fill=s.col(i)); s.di.rounded_rectangle(s.S(box), r*SS, fill=i)
    def ell(s, i, box): s.d.ellipse(s.S(box), fill=s.col(i)); s.di.ellipse(s.S(box), fill=i)
    def poly(s, i, pts):
        p = [(x*SS, y*SS) for x, y in pts]; s.d.polygon(p, fill=s.col(i)); s.di.polygon(p, fill=i)
    def text(s, i, xy, t, size, font=ARIALB, stroke=0, stroke_ink=None):
        f = ImageFont.truetype(font, int(size*SS)); p = (xy[0]*SS, xy[1]*SS)
        if stroke:
            s.d.text(p, t, font=f, fill=s.col(stroke_ink), stroke_width=int(stroke*SS), stroke_fill=s.col(stroke_ink))
            s.di.text(p, t, font=f, fill=stroke_ink, stroke_width=int(stroke*SS), stroke_fill=stroke_ink)
        s.d.text(p, t, font=f, fill=s.col(i)); s.di.text(p, t, font=f, fill=i)
    def star(s, i, cx, cy, R, r=None, n=5):
        r = r or R*0.42
        pts = [(cx + (R if k % 2 == 0 else r)*np.sin(k*np.pi/n), cy - (R if k % 2 == 0 else r)*np.cos(k*np.pi/n)) for k in range(2*n)]
        s.poly(i, pts)
    def done(s):
        img = s.im.resize((s.n, s.n), Image.LANCZOS)
        t = np.asarray(s.ix)[SS//2::SS, SS//2::SS].astype(np.int16); t[t == 255] = -1
        a = np.asarray(img).copy(); a[a[..., 3] == 0, :3] = 255
        return Image.fromarray(a), t


# ---------------------------------------------------------------- designs
def outlined_text():
    """Two thin inks side by side (the author's stated untested case): thin navy lettering with a thin gold outline
    on a white panel, in a badge that also has black and red. Neither navy nor gold has a solid core."""
    inks = [K, (200, 20, 30), W, (20, 30, 90), (253, 190, 12)]
    c = C(inks)
    c.rect(0, (60, 200, 1340, 1200), 80); c.rect(1, (95, 235, 1305, 1165), 60)
    c.rect(0, (150, 470, 1250, 930), 30); c.rect(2, (170, 490, 1230, 910), 20)
    c.text(3, (215, 520), "NAVY CLUB", 170, stroke=6, stroke_ink=4)       # navy stroke about 30 px, gold outline 6 px
    c.text(3, (300, 745), "EST. 1987 OUTLINED", 62, stroke=4, stroke_ink=4)
    return c.done(), inks, ["black", "red", "white", "navy", "gold"], 5


def green_on_navy_text():
    """Thin dark-green lettering with a thin navy outline (72.8 RGB apart, both thin) on white, black elsewhere."""
    inks = [K, W, (10, 70, 30), (20, 30, 90), (230, 20, 20)]
    c = C(inks)
    c.rect(0, (60, 300, 1340, 1100), 60); c.rect(1, (90, 330, 1310, 1070), 40)
    c.text(2, (150, 420), "GREEN CO", 190, stroke=6, stroke_ink=3)
    c.rect(4, (150, 760, 1250, 1000), 20)
    return c.done(), inks, ["black", "white", "dark green", "navy", "red"], 5


def two_tone_shadow():
    """Thick white lettering on royal blue with a shadow in two tones: a 9 px dark-blue step and a further 9 px
    navy step (an extruded / 3-D letter effect). Both shadow tones are thin crescents with no core."""
    inks = [K, (30, 70, 200), W, (20, 45, 140), (10, 20, 70)]
    c = C(inks)
    c.rect(0, (60, 300, 1340, 1100), 70); c.rect(1, (95, 335, 1305, 1065), 45)
    c.text(4, (198, 458), "BOLD", 430, IMPACT)
    c.text(3, (189, 449), "BOLD", 430, IMPACT)
    c.text(2, (180, 440), "BOLD", 430, IMPACT)
    return c.done(), inks, ["black", "royal blue", "white", "shadow dark blue", "shadow navy"], 5


def shade_shadow():
    """One-tone shadows that ARE a darker shade of the face colour: sky-blue letters with a thin shadow 43 RGB darker,
    red letters with a thin shadow 71 RGB darker. On white."""
    inks = [K, (120, 170, 230), (95, 145, 205), (230, 20, 20), (160, 10, 15), W]
    c = C(inks)
    c.rect(0, (60, 150, 1340, 1250), 70); c.rect(5, (95, 185, 1305, 1215), 45)
    c.text(2, (212, 262), "SKY", 400, IMPACT); c.text(1, (200, 250), "SKY", 400, IMPACT)
    c.text(4, (212, 742), "RED", 400, IMPACT); c.text(3, (200, 730), "RED", 400, IMPACT)
    return c.done(), inks, ["black", "sky", "sky shadow (43 away)", "red", "red shadow (71 away)", "white"], 6


def small_accents():
    """A mascot head with very small accent colours of different sizes and colour distances to what they sit on."""
    inks = [K, (150, 90, 40), W, (240, 120, 150), (253, 190, 12), (230, 20, 20), (105, 58, 22), (254, 160, 11), (60, 200, 220)]
    c = C(inks)
    c.ell(0, (150, 150, 1250, 1250)); c.ell(1, (185, 185, 1215, 1215))
    c.ell(0, (380, 420, 600, 640)); c.ell(2, (400, 440, 580, 620)); c.ell(0, (455, 495, 525, 565))
    c.ell(0, (800, 420, 1020, 640)); c.ell(2, (820, 440, 1000, 620)); c.ell(0, (875, 515, 945, 585))
    c.ell(8, (470, 505, 492, 527)); c.ell(8, (890, 525, 912, 547))            # 22 px cyan eye glints on black
    c.ell(0, (560, 760, 840, 980)); c.ell(3, (640, 900, 760, 960))            # pink tongue 120x60 on black
    c.ell(6, (600, 690, 640, 716)); c.ell(6, (760, 690, 800, 716))            # dark-brown nostrils 40x26 on brown (51 away)
    c.ell(5, (300, 760, 336, 796)); c.ell(5, (1064, 760, 1100, 796))          # 36 px red cheek dots on brown
    c.star(4, 700, 300, 70)                                                   # gold star on brown
    c.star(7, 700, 304, 26)                                                   # small orange star on the gold star (30 away)
    c.ell(4, (690, 800, 712, 822))                                            # 22 px gold tooth on black
    return c.done(), inks, ["black", "brown", "white", "pink", "gold", "red", "dark brown", "orange", "cyan"], 9


def gradient_edge():
    """Gradients: a red sun whose edge fades into the yellow field over 70 px (soft glow), a banner filled with a
    left-to-right blue gradient (30,70,200)->(120,170,230), crisp black lettering and outline."""
    inks = [K, (250, 220, 30), (230, 20, 20), (30, 70, 200), W]
    c = C(inks)
    c.rect(0, (60, 60, 1340, 1340), 80); c.rect(1, (95, 95, 1305, 1305), 55)
    c.rect(0, (180, 850, 1220, 1150), 30); c.rect(3, (200, 870, 1200, 1130), 18)
    c.text(4, (300, 915), "GRADIENT", 150)
    (img, t) = c.done()
    a = np.asarray(img).astype(np.float32).copy()
    yy, xx = np.mgrid[0:N, 0:N]
    rad = np.hypot(xx - 700, yy - 450)
    g = np.clip((330 - rad)/70.0, 0, 1)[..., None]                            # 1 inside 260 px, 0 beyond 330 px
    field = (t == 1)
    a[field, :3] = (a[..., :3]*(1 - g) + np.array([230, 20, 20.])*g)[field]
    t = t.copy(); t[field & (rad <= 295)] = 2; t[field & (rad > 265) & (rad < 325)] = -2   # the ramp: either is fine
    ban = (t == 3)
    u = np.clip((xx - 200)/1000.0, 0, 1)[..., None]
    a[ban, :3] = (np.array([30, 70, 200.])*(1 - u) + np.array([120, 170, 230.])*u)[ban]
    return (Image.fromarray(a.astype(np.uint8)), t), inks, ["black", "yellow", "red sun", "blue gradient banner", "white"], 5


def warm_black():
    """The author's near_black design with the second black made slightly warm: #000000 beside (24,11,10), 28.2 RGB
    apart (the author's pair was #111111, exactly neutral). A digitizer threads one black."""
    inks = [K, (24, 11, 10), (230, 20, 20), W]
    c = C(inks)
    c.rect(2, (90, 90, 1310, 1310), 70)
    c.ell(0, (170, 170, 720, 720)); c.rect(1, (650, 650, 1230, 1230), 45)
    c.ell(3, (350, 350, 550, 550))
    return c.done(), inks, ["black", "warm black", "red", "white"], 3


def dup_colours():
    """Sloppy artwork: the same navy, white and green drawn twice with slightly different values in different objects
    (pasted from two files): navy (20,30,90)/(20,30,112), white (255,255,255)/(255,255,233), green (30,150,60)/(30,128,60).
    Each pair is 22 RGB apart in one channel. A digitizer threads 3 colours plus black."""
    inks = [K, (20, 30, 90), (20, 30, 112), W, (255, 255, 233), (30, 150, 60), (30, 128, 60)]
    c = C(inks)
    c.rect(0, (60, 60, 1340, 1340), 70)
    c.rect(1, (100, 100, 690, 500), 30); c.rect(2, (710, 100, 1300, 500), 30)
    c.rect(3, (100, 520, 690, 900), 30); c.rect(4, (710, 520, 1300, 900), 30)
    c.rect(5, (100, 920, 690, 1300), 30); c.rect(6, (710, 920, 1300, 1300), 30)
    return c.done(), inks, ["black", "navy A", "navy B", "white A", "white B", "green A", "green B"], 4


def spread_pair():
    """Two real tones whose 26-28 RGB difference is spread over the channels: skin (250,205,170) with a cheek/shadow
    tone (236,189,152), and teal (0,130,128) with (16,146,112). Both pairs solid, sharing long edges."""
    inks = [K, (250, 205, 170), (236, 189, 152), (0, 130, 128), (16, 146, 112), W]
    c = C(inks)
    c.rect(0, (60, 60, 1340, 1340), 70); c.rect(5, (95, 95, 1305, 1305), 50)
    c.ell(0, (150, 150, 690, 690)); c.ell(1, (175, 175, 665, 665)); c.ell(2, (420, 175, 665, 665))
    c.ell(1, (300, 175, 560, 665))
    c.rect(0, (740, 150, 1250, 690), 30); c.rect(3, (765, 175, 1225, 665), 20); c.poly(4, [(765, 665), (1225, 175), (1225, 665)])
    c.rect(0, (150, 760, 1250, 1250), 30); c.rect(1, (175, 785, 700, 1225), 0); c.rect(4, (700, 785, 1225, 1225), 0)
    c.rect(2, (175, 1000, 700, 1225), 0); c.rect(3, (700, 1000, 1225, 1225), 0)
    return c.done(), inks, ["black", "skin", "skin shadow", "teal", "teal 2", "white"], 6


def outlined_text_fat():
    """As outlined_text, with the pixel counts the other way round: thinner navy lettering inside a fatter (12 px)
    gold outline, so the navy is examined before the gold. Still no core in either."""
    inks = [K, (200, 20, 30), W, (20, 30, 90), (253, 190, 12)]
    c = C(inks)
    c.rect(0, (60, 200, 1340, 1200), 80); c.rect(1, (95, 235, 1305, 1165), 60)
    c.rect(0, (150, 470, 1250, 930), 30); c.rect(2, (170, 490, 1230, 910), 20)
    c.text(3, (240, 540), "NAVY CLUB TEAM", 105, stroke=12, stroke_ink=4)
    c.text(3, (240, 720), "OUTLINED 1987", 105, stroke=12, stroke_ink=4)
    return c.done(), inks, ["black", "red", "white", "navy", "gold"], 5


def outlined_orange():
    """Thin navy lettering with a thin ORANGE outline on white; a solid gold star elsewhere that the orange never
    touches (gold is 30 RGB from orange)."""
    inks = [K, W, (20, 30, 90), (254, 160, 11), (253, 190, 12), (200, 20, 30)]
    c = C(inks)
    c.rect(0, (60, 60, 1340, 1340), 80); c.rect(5, (95, 95, 1305, 1305), 60)
    c.star(4, 700, 330, 200)
    c.rect(0, (150, 620, 1250, 1080), 30); c.rect(1, (170, 640, 1230, 1060), 20)
    c.text(2, (215, 670), "NAVY CLUB", 170, stroke=6, stroke_ink=3)
    c.text(2, (300, 895), "EST. 1987 OUTLINED", 62, stroke=4, stroke_ink=3)
    return c.done(), inks, ["black", "white", "navy", "orange", "gold", "red"], 6


def thin_silver_keyline():
    """Saints-like lettering but thin: silver letters (stroke about 22 px) with a gold keyline offset under them, on a
    black ground, transparent background (so white is a large palette colour 85 RGB from silver)."""
    inks = [K, (206, 206, 206), (253, 190, 12), (234, 1, 12)]
    c = C(inks)
    c.ell(3, (100, 100, 1300, 1300))
    c.rect(0, (140, 480, 1260, 920), 40)
    c.text(2, (207, 527), "STORY BOOK", 150); c.text(1, (200, 520), "STORY BOOK", 150)
    c.text(2, (307, 717), "SAINTS", 150); c.text(1, (300, 710), "SAINTS", 150)
    return c.done(), inks, ["black", "silver", "gold", "red"], 4


DESIGNS = [outlined_text, green_on_navy_text, two_tone_shadow, shade_shadow, small_accents, gradient_edge, warm_black, dup_colours, spread_pair, outlined_text_fat, outlined_orange, thin_silver_keyline]
GROUPS = {"warm_black": [[0, 1], [2], [3]], "dup_colours": [[0], [1, 2], [3, 4], [5, 6]]}
VARS = [("full", ".png"), ("half", "_half.png"), ("jpg75", "_jpg75.jpg"), ("half_jpg75", "_half_jpg75.jpg")]


def make():
    meta = {}
    for fn in DESIGNS:
        (img, truth), inks, names, expected = fn(); name = fn.__name__
        img.save(OUT/(name + ".png"))
        flat = Image.alpha_composite(Image.new("RGBA", img.size, (255, 255, 255, 255)), img.convert("RGBA")).convert("RGB")
        flat.save(OUT/(name + "_jpg75.jpg"), quality=75)
        img.resize((N//2, N//2), Image.LANCZOS).save(OUT/(name + "_half.png"))
        flat.resize((N//2, N//2), Image.LANCZOS).save(OUT/(name + "_half_jpg75.jpg"), quality=75)
        np.save(OUT/(name + "_truth.npy"), truth)
        meta[name] = dict(inks=[list(c) for c in inks], names=names, expected=expected,
                          groups=GROUPS.get(name, [[i] for i in range(len(inks))]), doc=" ".join(fn.__doc__.split()))
        print(name, "ink areas", [int((truth == i).sum()) for i in range(len(inks))])
    (OUT/"meta.json").write_text(json.dumps(meta, indent=1))


def analyse(dg, name, suf, meta):
    sys.path.insert(0, str(ROOT/"diag/p1b"))
    rgb, alpha = dg.load_image(str(OUT/(name + suf))); lab, pal = dg.separate_colours(rgb, alpha)
    truth = np.load(OUT/(name + "_truth.npy"))
    if truth.shape != lab.shape:
        truth = np.asarray(Image.fromarray(truth).resize((lab.shape[1], lab.shape[0]), Image.NEAREST))
    n = (lab != -1).sum(); use = [k for k in range(len(pal)) if (lab == k).sum() > 0.0005*n]
    owner, notes = {}, []
    for g in meta["groups"]:
        gname = "+".join(meta["names"][i] for i in g)
        m = np.isin(truth, g); core = ndi.binary_erosion(m, iterations=2)
        if core.sum() < 0.3*m.sum(): core = m
        if core.sum() == 0: notes.append("%s: not drawn" % gname); continue
        v, cn = np.unique(lab[core], return_counts=True); k = int(v[cn.argmax()]); rec = cn.max()/core.sum()
        if k == -1: notes.append("%s -> fabric" % gname)
        elif k in owner: notes.append("%s MERGED into %s" % (gname, owner[k]))
        elif rec < 0.8: notes.append("%s only %.0f%% one label" % (gname, 100*rec)); owner[k] = gname
        else: owner[k] = gname
    extra = [k for k in use if k not in owner]
    for k in extra:
        notes.append("EXTRA colour (%d,%d,%d) %.2f%% of design" % (*[int(round(x)) for x in pal[k]], 100*(lab == k).sum()/n))
    return len(use), notes, lab, pal


if __name__ == "__main__":
    if sys.argv[1] == "make":
        make(); sys.exit()
    import importlib.util
    meta = json.loads((OUT/"meta.json").read_text())
    for e in sys.argv[2:]:
        spec = importlib.util.spec_from_file_location("dg_x", ROOT/e/"digitize.py"); dg = importlib.util.module_from_spec(spec); spec.loader.exec_module(dg)
        print("engine", e)
        print("%-20s %-6s" % ("design", "want") + "".join("%-12s" % v for v, _ in VARS))
        detail = []
        for name, m in meta.items():
            row = "%-20s %-6d" % (name, len(m["groups"]))
            for v, suf in VARS:
                n, notes, lab, pal = analyse(dg, name, suf, m)
                ok = n == len(m["groups"]) and not notes
                row += "%-12s" % ("%d %s" % (n, "ok" if ok else "WRONG"))
                if not ok: detail.append("  %-20s %-11s %d colours: %s" % (name, v, n, "; ".join(notes) or "count"))
            print(row, flush=True)
        print("\n".join(detail)); print()
