"""Sixth patch: no closing of letters (it shut the u's); small script gets a run-stitch keyline."""
from pathlib import Path
f = Path(__file__).resolve().parents[3] / "engines" / "paint-lettering" / "digitize.py"
s = f.read_text()

def rep(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old[:70])
    s = s.replace(old, new, 1)

# --- revert the closing
rep('''            # dark marks cut into the letter that are narrower than two threads (distress texture, slits) are closed
            dark = (lab[sl] != BG) & (lum_map[np.clip(lab[sl], 0, None)] <= lums[ci] - GROUND_LUM)
            fill = (cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_CLOSE, close_ker) > 0) & ~m & dark
            holes, nh = ndi.label(ndi.binary_fill_holes(m | fill) & ~(m | fill))
            if nh:
                small = np.flatnonzero(np.bincount(holes.ravel())[1:] < PAINT_LETTER_HOLE * PPM ** 2) + 1
                fill |= np.isin(holes, small)
            if fill.any():
                lab[sl][fill] = ci
                m = m | fill
            out[sl] |= m
''', '''            holes, nh = ndi.label(ndi.binary_fill_holes(m) & ~m)
            if nh:
                small = np.flatnonzero(np.bincount(holes.ravel())[1:] < PAINT_LETTER_HOLE * PPM ** 2) + 1
                fill = np.isin(holes, small)
                lab[sl][fill] = ci
                m = m | fill
            out[sl] |= m
            c = measure(m)
            width[sl][m] = c["med"] if c else 0.0
''')
rep('''    rc = max(1, int(round(PAINT_LETTER_CLOSE * PPM)))
    close_ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * rc + 1, 2 * rc + 1))
    lum_map = np.array(lums, np.float32)
    out, log = np.zeros(lab.shape, bool), []
''', '''    out, log = np.zeros(lab.shape, bool), []
    width = np.zeros(lab.shape, np.float32)          # stroke width (median, mm) of the letter at each of its pixels
''')
rep('''    return out, log


def paint_letter(''', '''    return dict(mask=out, width=width), log


def paint_letter(''')
rep("PAINT_LETTER_CLOSE = 0.45 # mm, closing radius on a letter: a dark mark cut into it narrower than two threads (0.9 mm) is closed (the padding of every cut-out, PADC, is 1.2 mm, so the closing never meets the border)\n",
    "PAINT_SCRIPT = 2.0        # mm, a letter with strokes under this (small script) gets its keyline as run stitch: a satin keyline (0.9 mm) on both sides would be as wide as the stroke itself\n")
rep("texture holes (under PAINT_LETTER_HOLE) are closed in `lab`. Returns (mask of those shapes, log).",
    "texture holes (under PAINT_LETTER_HOLE) are closed in `lab`. Returns (dict(mask of those shapes, width = their stroke width in mm), log).")
# --- analyse_colour hooks use the dict
rep('''        if keyed is not None and area >= PAINT_LETTER_MIN and keyed[sl][m].mean() >= 0.5:     # PAINT HOOK 5: a letter in a keyline stays ONE piece
            c = measure(m)
            if c:
                c.update(sl=sl, stroke=False, keyed=True, facing=keyed[sl])
''', '''        if keyed is not None and area >= PAINT_LETTER_MIN and keyed["mask"][sl][m].mean() >= 0.5:     # PAINT HOOK 5: a letter in a keyline stays ONE piece
            c = measure(m)
            if c:
                c.update(sl=sl, stroke=False, keyed=True, facing=keyed["mask"][sl])
''')
rep('''                kk = keyed[x["sl"]]
                if kk.any() and ndi.binary_dilation(kk, iterations=int(PAINT_KEY_NEAR * PPM))[x["m"]].mean() >= 0.5:
                    x["keyline"], x["avoid"] = True, kk
''', '''                kk = keyed["mask"][x["sl"]]
                if kk.any() and ndi.binary_dilation(kk, iterations=int(PAINT_KEY_NEAR * PPM))[x["m"]].mean() >= 0.5:
                    x["keyline"], x["avoid"] = True, kk
                    touch = kk & ndi.binary_dilation(x["m"], iterations=int(PAINT_KEY_NEAR * PPM))
                    x["script"] = bool(touch.any() and float(np.median(keyed["width"][x["sl"]][touch])) < PAINT_SCRIPT)
''')
rep('''        if keyed_mask[0].any():
            comps = analyse_all()''', '''        if keyed_mask[0]["mask"].any():
            comps = analyse_all()''')
rep('''                if cj != ci and not any(x.get("keyed") for x in cc_) and''', '''                if cj != ci and not any(x.get("keyed") for x in cc_) and''')
# --- hairline-only keyline through stroke_stitches / mixed_stitches
rep("def mixed_stitches(edges, deg, mask, fab, off, avoid=None):", "def mixed_stitches(edges, deg, mask, fab, off, avoid=None, hair=False):")
rep("        secs = split_sections(a)\n        prev = u\n", "        secs = [(0, len(a) - 1, False)] if hair else split_sections(a)     # PAINT HOOK 10: hair = the whole keyline as run stitch\n        prev = u\n")
rep("def stroke_stitches(mask, dt, fab, as_run, fine=False, min_hw=0.3, off=(0, 0), mixed=False, avoid=None):",
    "def stroke_stitches(mask, dt, fab, as_run, fine=False, min_hw=0.3, off=(0, 0), mixed=False, avoid=None, hair=False):")
rep("        return mixed_stitches(edges, deg, mask, fab, off, avoid)", "        return mixed_stitches(edges, deg, mask, fab, off, avoid, hair)")
rep('''                                     mixed=key, avoid=(c["avoid"] if c.get("keyline") else ctx["letters"][sl]) if key else None)
''', '''                                     mixed=key, avoid=(c["avoid"] if c.get("keyline") else ctx["letters"][sl]) if key else None,
                                     hair=bool(c.get("script")))
''')
f.write_text(s)
print("patched 6")
