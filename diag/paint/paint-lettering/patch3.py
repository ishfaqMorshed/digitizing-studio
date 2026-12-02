"""Third patch: letters in a keyline (keyed shapes) as satin columns, satin keylines, same-tone travel."""
from pathlib import Path
f = Path(__file__).resolve().parents[3] / "engines" / "paint-lettering" / "digitize.py"
s = f.read_text()

def rep(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old[:70])
    s = s.replace(old, new, 1)

# --- letter_satin: optional miss limit
rep("def letter_satin(m, fab, off, spacing, facing=None):", "def letter_satin(m, fab, off, spacing, facing=None, miss_max=None):")
rep("    if miss > LETTER_MISS or spill > LETTER_SPILL:", "    if miss > (LETTER_MISS if miss_max is None else miss_max) or spill > LETTER_SPILL:     # PAINT HOOK 6: miss_max")
# --- analyse_colour: a keyed shape stays one piece
rep("def analyse_colour(lab, ci, fillable=None, hosts=None, whole=False):", "def analyse_colour(lab, ci, fillable=None, hosts=None, whole=False, keyed=None):")
rep("        on = hosts is not None and hosts[sl][m].mean() >= 0.5\n",
    "        if keyed is not None and area >= PAINT_LETTER_MIN and keyed[sl][m].mean() >= 0.5:     # PAINT HOOK 5: a letter in a keyline stays ONE piece\n"
    "            c = measure(m)\n"
    "            if c:\n"
    "                c.update(sl=sl, stroke=False, keyed=True, facing=keyed[sl])\n"
    "                comps.append(c)\n"
    "                continue\n"
    "        on = hosts is not None and hosts[sl][m].mean() >= 0.5\n")
# --- stitch_colour: keyed shapes and satin keylines
rep('''            as_run = c["med"] < (MIN_SATIN if fine else 0.7)    # hairlines are run stitch, not satin
''', '''            as_run = c["med"] < (MIN_SATIN if (fine or fab.get("paint")) else 0.7)    # hairlines are run stitch, not satin (PAINT HOOK 7: complex artwork keeps its outlines satin down to MIN_SATIN)
''')
rep('''        if not blocks:
            grown = (cv2.dilate(m.astype(np.uint8), ker) > 0) & (m | later[sl])
''', '''        if c.get("keyed"):                                   # PAINT HOOK 4: a letter in a keyline
            blocks = paint_letter(c, later, fab, angle)
        if not blocks:
            grown = (cv2.dilate(m.astype(np.uint8), ker) > 0) & (m | later[sl])
''')
# --- digitize: flags and hooks
rep('''    fab["bold"] = bold                           # house style: bolder outlines and satin edges, added outside the cap
''', '''    fab["bold"] = bold                           # house style: bolder outlines and satin edges, added outside the cap
    keyed_mask = [None]                          # PAINT HOOK 3a: mask of the letters in a keyline (complex artwork only)
''')
rep("                c = analyse_colour(lab, ci, fillable(ci) if fillable else None, hosts_mask[0], ci in fill_colour)",
    "                c = analyse_colour(lab, ci, fillable(ci) if fillable else None, hosts_mask[0], ci in fill_colour, keyed_mask[0])")
rep('''    comps = analyse_all()
    if not comps:
        raise SystemExit(too_small)
''', '''    comps = analyse_all()
    if paint and comps:                          # PAINT HOOK 3b: find the letters in a keyline, clean them, analyse again
        fab["paint"] = True
        keyed_mask[0], klog = paint_keyed(lab, pal, comps)
        DECISIONS_PAINT = klog
        if keyed_mask[0].any():
            comps = analyse_all()
            notes.append("Lettering: %d shapes set in a dark keyline are stitched whole, as satin columns that turn with their "
                         "strokes where the strokes allow it, with the keyline as satin on top. Not yet sewn."
                         % sum(1 for r in klog if r["decision"] == "letter"))
    else:
        DECISIONS_PAINT = []
    if not comps:
        raise SystemExit(too_small)
''')
rep('''            if lum(pal[cj]) <= lum(pal[ci]) + 30:        # a darker thread on top hides the travel run
                cover |= mk
''', '''            if lum(pal[cj]) <= lum(pal[ci]) + 30:        # a darker thread on top hides the travel run
                cover |= mk
        if paint:                                    # PAINT HOOK 8: a travel run is lost in stitched texture of the same tone
            mine = paint_lab(np.array([[pal[ci]]], np.float32))[0, 0]
            for (cj, cc_), mk in zip(passes, pmask):
                if cj != ci and not any(x.get("keyed") for x in cc_) and float(np.linalg.norm(paint_lab(np.array([[pal[cj]]], np.float32))[0, 0] - mine)) <= PAINT_TONE:
                    cover |= mk
''')
rep("    DECISIONS.clear()\n", "    DECISIONS.clear()\n    DECISIONS.extend(DECISIONS_PAINT)\n")
# --- new functions
rep('''# ================================================================= END OF PAINT PATH''', '''# --- stage 2 for complex artwork: lettering and small graphics
PAINT_KEY_WIDTH = 1.5     # mm, dark line work up to this wide (median) counts as a keyline: an outline with its drop shadow
PAINT_KEY_RIM = 0.2       # mm, half a thread: the rim of a shape in which its keyline is looked for
PAINT_KEYED = 0.70        # share of that rim that must be darker line work for the shape to be 'set in a keyline' (measured here: block letters 0.95-1.00, script letters 0.73-0.86, petals and fur patches under 0.6)
PAINT_LETTER_MIN = 3.0    # mm2, smaller shapes are not treated as letters (a dot of 2 mm across)
PAINT_LETTER_HOLE = 2.0   # mm2, a hole in a letter smaller than this is print texture, not a counter: it is closed and the mark in it dropped
PAINT_LETTER_MISS = 0.15  # share of a letter the satin columns may leave to small patch fills underneath (the M of the test piece: 0.13) before the letter becomes one flat fill
PAINT_LETTER_LAP = 0.3    # mm, a flat-filled letter reaches this far under its keyline (less than the keyline's own half width, so nothing shows beyond it)
PAINT_TONE = 25.0         # Lab distance up to which stitched thread counts as 'the same tone': a travel run across it is lost in the texture
PAINT_DETAIL_LEN = 3.0    # mm, a narrow dark mark at least this long is a drawn line (an eye, a mouth) and is kept; shorter ones are specks


def paint_keyed(lab, pal, comps):
    """Letters and small graphics drawn with an outline: every connected shape of a colour at least
    GROUND_LUM lighter than the dark line work that surrounds it (PAINT_KEYED of its rim). Their
    texture holes (under PAINT_LETTER_HOLE) are closed in `lab`. Returns (mask of those shapes, log)."""
    lums = [luminance(c) for c in pal]
    line_lum = np.full(lab.shape, 999.0, np.float32)
    for ci, c in comps.items():
        for x in c:
            if x["stroke"] and x["med"] < PAINT_KEY_WIDTH:
                v = line_lum[x["sl"]]
                v[x["m"]] = lums[ci]
    r = max(1, int(round(PAINT_KEY_RIM * PPM)))
    out, log = np.zeros(lab.shape, bool), []
    for ci in comps:
        cc, n = ndi.label(lab == ci, structure=np.ones((3, 3)))
        sizes = np.bincount(cc.ravel())
        for k, sl in enumerate(ndi.find_objects(cc), 1):
            if sizes[k] < PAINT_LETTER_MIN * PPM ** 2:
                continue
            sl = padded(sl, lab.shape)
            m = cc[sl] == k
            rim = ndi.binary_dilation(m, iterations=r) & ~m
            share = float((line_lum[sl][rim] <= lums[ci] - GROUND_LUM).mean()) if rim.any() else 0.0
            is_letter = share >= PAINT_KEYED
            log.append(dict(kind="keyline shape", colour=colour_name(pal[ci]), area_mm2=round(sizes[k] / PPM ** 2, 1),
                            at_mm=[sl[1].start // PPM, sl[0].start // PPM], keyline_share=round(share, 2),
                            margin=round(share - PAINT_KEYED, 2), decision="letter" if is_letter else "not a letter"))
            if not is_letter:
                continue
            holes, nh = ndi.label(ndi.binary_fill_holes(m) & ~m)
            if nh:
                small = np.flatnonzero(np.bincount(holes.ravel())[1:] < PAINT_LETTER_HOLE * PPM ** 2) + 1
                fill = np.isin(holes, small)
                lab[sl][fill] = ci
                m = m | fill
            out[sl] |= m
    return out, log


def paint_letter(c, later, fab, angle):
    """Stitches for one letter in a keyline: satin columns that turn with its strokes (letter_satin, the
    routine for letters on a ground: it carries its own underlay, so it also stands on bare fabric);
    if the columns do not cover the letter, one flat fill reaching PAINT_LETTER_LAP under the keyline."""
    m, sl = c["m"], c["sl"]
    off = (sl[0].start, sl[1].start)
    blocks = None
    if LETTER_SATIN and c["p90"] <= LETTER_MAX_STROKE:
        blocks = letter_satin(m, fab, off, fab["spacing"], c.get("facing"), miss_max=PAINT_LETTER_MISS)
    if blocks is None:
        r = max(1, int(round(PAINT_LETTER_LAP * PPM)))
        ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
        grown = m | ((cv2.dilate(m.astype(np.uint8), ker) > 0) & later[sl])
        blocks = []
        for poly in mask_to_polys(grown, off):
            if poly.area >= 0.25:
                blocks.extend(tatami(poly, angle, fab))
    return [b for b in blocks if len(b) > 1]

# ================================================================= END OF PAINT PATH''')
# --- sliver rule: dark drawn lines are kept
rep('''        narrow = np.flatnonzero((wide < PAINT_MIN_WIDTH) & (area / np.maximum(wide, 1e-6) < PAINT_LINE_LEN))
''', '''        length = area / np.maximum(wide, 1e-6)
        narrow = np.flatnonzero((wide < PAINT_MIN_WIDTH) & (length < PAINT_LINE_LEN))
''')
rep('''            j = int(vals[np.argmin(np.linalg.norm(cen[vals] - cen[k], axis=1))])
            out[sl][m] = j
''', '''            j = int(vals[np.argmin(np.linalg.norm(cen[vals] - cen[k], axis=1))])
            if cen[k][0] < cen[j][0] and length[i] >= PAINT_DETAIL_LEN:
                continue                             # a dark line on a lighter colour: a drawn detail (eye, mouth), kept for line work
            out[sl][m] = j
''')
f.write_text(s)
print("patched 3")
