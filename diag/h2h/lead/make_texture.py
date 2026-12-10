#!/usr/bin/env python3
"""Photographed and mock-up artwork (8 Dec 2026). Applies to an engine that already has make_wolffix.py.

    .venv/bin/python diag/h2h/lead/make_texture.py <source digitize.py> <target digitize.py>

Two orders (a gold logo shown on dark red woven cloth, JPEG, 2,752 and 2,528 px wide) failed with
"FileNotFoundError: ... design_vector.svg.tmp.png". The colour separation only trusts flat pixels (3 x 3 range of 18 or
less). On a mock-up the cloth weave and the thread texture leave under 0.1 % of the gold flat, so the palette held the
cloth colour alone, the whole picture became background, and the vector stage then deleted a temporary file it had
never written.

  1. When the flat-colour separation leaves no design at all, separate_textured() takes over: the texture is smoothed
     away, the cloth colour is read from the border of the picture, and the design is whatever stands clear of it by
     contrast (Otsu on the Lab distance, never closer than TEXTURE_MIN_DE or 1.5 x the cloth's own variation). Light
     and shadow of one hue are one thread colour. Artwork that separated before is not touched: the new path runs only
     where the old one found nothing.
  2. The worksheet says when a design was read this way, so the reviewer checks the shapes.
  3. If nothing stands out either, the job fails with a plain message instead of a missing-file error.
  4. The vector stage no longer assumes its temporary files exist.
"""
import sys
from pathlib import Path

src = Path(sys.argv[1]).read_text()


def rep(old, new, count=1):
    global src
    assert src.count(old) == count, (src.count(old), old[:90])
    src = src.replace(old, new)


# ------------------------------------------------------------------ constants
rep('''                        # trims; checked on 16 designs and the 12 flat-guard cases (diag/h2h/verify, checker vstudio).
''', '''                        # trims; checked on 16 designs and the 12 flat-guard cases (diag/h2h/verify, checker vstudio).
TEXTURE_BLUR = 0.003    # of the picture's longer side: the window that smooths cloth weave and thread texture away on a
                        # photographed or mock-up artwork (9 px on a 2,750 px picture, 0.1 mm at 30 mm wide)
TEXTURE_MIN_DE = 18.0   # CIE Lab units: on such artwork the design stands at least this far from the cloth colour
TEXTURE_SHADE = 20.0    # ... and two of its colours closer than this, lightness counted at TEXTURE_L, are light and
TEXTURE_L = 0.5         # shadow on one thread (gold 208,169,108 and its shade 187,148,92), not two threads
TEXTURED = [False]      # the last separate_colours() call read its design this way (digitize() puts it on the worksheet)
''')

# ------------------------------------------------------------------ 1. the textured path
rep('''    lab = lab.copy()
    lab[bg] = BG
    return merge_near_colours(lab, pal)
''', '''    lab = lab.copy()
    lab[bg] = BG
    if not (lab != BG).any():                       # nothing but background: a photo or mock-up, not flat artwork
        tex = separate_textured(rgb, alpha)
        if tex is not None:
            TEXTURED[0] = True
            return tex
    return merge_near_colours(lab, pal)


def separate_textured(rgb, alpha):
    """Photographed or mock-up artwork: a logo shown on woven cloth, with thread texture and soft shadows. Hardly any
    pixel of it is flat, so the flat-colour separation finds the cloth and nothing else. Here the texture is smoothed
    away, the cloth colour is read from the border of the picture, and the design is whatever stands clear of the cloth
    by contrast. Shades of one hue (light and shadow on thread) are one thread colour. Returns (label map, palette)
    like separate_colours(), or None when nothing stands out."""
    h, w = rgb.shape[:2]
    k = max(3, int(round(TEXTURE_BLUR * max(h, w))) | 1)
    sm = cv2.GaussianBlur(cv2.medianBlur(np.ascontiguousarray(rgb), k), (0, 0), k / 4.0)
    L = cv2.cvtColor(sm, cv2.COLOR_RGB2LAB).astype(np.float32)
    L[..., 0] *= 100.0 / 255.0
    L[..., 1:] -= 128.0
    band = max(4, int(round(0.02 * min(h, w))))
    edge = np.concatenate([L[:band].reshape(-1, 3), L[-band:].reshape(-1, 3),
                           L[:, :band].reshape(-1, 3), L[:, -band:].reshape(-1, 3)])
    ground = np.median(edge, axis=0)                 # the cloth
    dist = np.linalg.norm(L - ground, axis=2)
    spread = float(np.percentile(np.linalg.norm(edge - ground, axis=1), 99))   # how much the cloth itself varies
    otsu, _ = cv2.threshold(np.clip(dist * 2.55, 0, 255).astype(np.uint8), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    design = (dist > max(otsu / 2.55, TEXTURE_MIN_DE, 1.5 * spread)) & (alpha >= 0.5)
    if not 2e-4 < design.mean() < 0.7:               # a speck, or most of the picture: no design on a ground
        return None
    core = cv2.erode(design.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))) > 0
    if core.sum() < 0.2 * design.sum():              # a design of hairlines has no core: read its colours everywhere
        core = design
    pal = detect_palette(sm, core)
    if not len(pal):
        pal = np.array([sm[core].mean(axis=0)])
    px = sm[core].astype(np.float32)
    count = np.bincount(np.stack([np.linalg.norm(px - c.astype(np.float32), axis=1) for c in pal], axis=1).argmin(axis=1),
                        minlength=len(pal))
    weight = np.array([TEXTURE_L, 1.0, 1.0])
    threads = []                                     # [rgb, weighted Lab, pixels], largest first
    for i in np.argsort(-count):
        c = lab_of(pal[i]) * weight
        for t in threads:
            if np.linalg.norm(t[1] - c) < TEXTURE_SHADE:
                t[0] = (t[0] * t[2] + pal[i] * count[i]) / max(1, t[2] + count[i])
                t[2] += count[i]
                break
        else:
            threads.append([np.asarray(pal[i], float), c, int(count[i])])
    lab = np.stack([np.linalg.norm(L * weight - t[1], axis=2) for t in threads], axis=2).argmin(axis=2)
    lab[~design] = BG
    return lab, np.array([t[0] for t in threads])
''')

# ------------------------------------------------------------------ 2 and 3. worksheet note, plain message
rep('''        rgb, alpha = load_image(image)
        lab0, pal0 = separate_colours(rgb, alpha)
''', '''        rgb, alpha = load_image(image)
        TEXTURED[0] = False
        lab0, pal0 = separate_colours(rgb, alpha)
        if not (lab0 != BG).any():
            raise SystemExit("No design found in the artwork: the whole picture reads as one background colour. "
                             "Send the logo on a plain background, with clear colours.")
        if TEXTURED[0]:
            warnings.add("The artwork is a photo or mock-up (cloth and thread texture), not flat colours: the design was "
                         "picked out from its background by contrast, and light and shadow of one colour were joined "
                         "into one thread. Check the shapes; flat artwork gives cleaner edges.")
''')

# ------------------------------------------------------------------ 4. temporary files
rep('''        Path(tmp + ext).unlink()
''', '''        Path(tmp + ext).unlink(missing_ok=True)
''')

Path(sys.argv[2]).write_text(src)
print("written", sys.argv[2])
