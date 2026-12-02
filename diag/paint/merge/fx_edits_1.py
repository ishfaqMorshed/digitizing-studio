EDITS = []
E = lambda old, new: EDITS.append((old, new))

# ---- constants
E('''PAINT_PLACE_TOL = 0.5      # mm, the vector and the drawing it was traced from may differ by this much in width or height and still be laid over each other
''', '''PAINT_PLACE_TOL = 0.5      # mm, the vector and the drawing it was traced from may differ by this much in width or height and still be laid over each other
PAINT_LOST_WARN = 3.0      # mm2 of line work (paint_lines) the plan could not keep, from which the worksheet says so
# Thread names on the worksheet of a painted job (the flat path keeps colour_name, whose 16 stock names call charcoal 'navy' and leaf green 'grey'):
PAINT_GREY_C = 10.0        # Lab chroma under which a thread has no hue and is named by its lightness alone. Measured on muuu: charcoal 4.7, cream 7.5, grey 7.7; its dullest coloured thread, the dark brown, 21
PAINT_GREYS = ((15, "black"), (35, "charcoal"), (65, "grey"), (80, "light grey"), (101, "cream"))      # CIE L under which a hueless thread takes each name (muuu: charcoal 23, grey 53, cream 85)
PAINT_HUES = ((30, "red"), (85, "brown"), (110, "yellow"), (170, "green"), (215, "teal"), (290, "blue"), (330, "purple"), (361, "red"))      # Lab hue angle in degrees under which a coloured thread belongs to each family (muuu: tongue pink 20, browns and tans 68-77, leaf green 136, teal 192)
PAINT_VIVID = 55.0         # Lab chroma from which a thread of the brown family is an orange (muuu: the orange of the lettering 70, the strongest brown 43)
PAINT_DARK_L = 40.0        # CIE L under which a coloured thread is 'dark ...' (muuu: the darkest brown 35, the next 48)
PAINT_LIGHT_L = 65.0       # CIE L from which it is 'light ...' (muuu: the tans 66-70, tongue pink 67, the mid browns up to 62)
PAINT_RENAME = {"light red": "pink", "light brown": "tan", "dark blue": "navy", "light blue": "sky blue"}      # the trade's own words for four of those
''')

# ---- names
E('''def paint_measure(rgb, alpha):
''', '''def paint_names(pal):
    """Thread names for the worksheet of a painted job, one per thread of the palette: what an operator would
    call the thread, read from its lightness and hue in Lab (a dark thread without hue is charcoal, never navy;
    a green hue is green), numbered from dark to light where two threads share a name, and always with the
    hex code, because the app prints this name beside each run."""
    names, plab = [], paint_lab(np.asarray(pal, np.float32))
    for L, a, b in plab:
        chroma = math.hypot(a, b)
        if chroma < PAINT_GREY_C:
            name = next(nm for top, nm in PAINT_GREYS if L < top)
        else:
            name = next(nm for top, nm in PAINT_HUES if math.degrees(math.atan2(b, a)) % 360 < top)
            if name == "brown" and chroma >= PAINT_VIVID:
                name = "orange"
            else:
                name = ("dark " if L < PAINT_DARK_L else "light " if L >= PAINT_LIGHT_L else "") + name
        names.append(PAINT_RENAME.get(name, name))
    for nm in set(names):
        same = sorted((i for i, x in enumerate(names) if x == nm), key=lambda i: plab[i][0])
        if len(same) > 1:
            for k, i in enumerate(same, 1):
                names[i] = "%s %d" % (nm, k)
    return ["%s #%02x%02x%02x" % ((nm,) + tuple(int(v) for v in c)) for nm, c in zip(names, pal)]


def paint_measure(rgb, alpha):
''')

# ---- merge_small with the line-work exemption
E('''def paint_merge_small(lab, n):
    """A piece of tone under PAINT_MIN_AREA cannot be stitched as a shape: it joins the colours
    round it (each of its points takes the nearest stitchable neighbour). A piece that stands
    alone on the fabric stays, and is judged later like any small shape."""
    small = np.zeros(lab.shape, bool)
    for k in range(n):
        cc, m = ndi.label(lab == k)
        if m:
            bad = np.bincount(cc.ravel()) < PAINT_MIN_AREA * PPM ** 2
            bad[0] = False
            small |= bad[cc]
''', '''def paint_lines(fine, coarse, plab, fields):
    """Line work that a coarser tone map has lost: where the thread of `fine` is far (PAINT_NEAR_TONE) from
    the thread `coarse` has at the same point, outside the tone fields, in connected stretches at least
    PAINT_LINE_MIN long (half their outline). That is ink, not tone: the line between two letters, a stroke
    or a gap of small lettering. Print speckle is shorter, and the hairs of fur are near shades or lie in a
    tone field. Both maps number their threads as plab does. Returns the mask of those stretches."""
    both = (fine != BG) & (coarse != BG) & ~fields
    lost = np.zeros(fine.shape, bool)
    lost[both] = (np.linalg.norm(plab[:, None] - plab[None], axis=2) > PAINT_NEAR_TONE)[fine[both], coarse[both]]
    cc, m = ndi.label(lost, structure=np.ones((3, 3)))
    rim = lost & ~(cv2.erode(lost.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0)
    return (np.bincount(cc[rim], minlength=m + 1) / 2.0 >= PAINT_LINE_MIN * PPM)[cc] & lost


def paint_merge_small(lab, plab, fields):
    """A piece of tone under PAINT_MIN_AREA cannot be stitched as a shape: it joins the colours
    round it (each of its points takes the nearest stitchable neighbour). A piece that stands
    alone on the fabric stays, and is judged later like any small shape. So does line work outside
    the tone fields (fields): a piece at least PAINT_LINE_MIN long (half its outline) in a thread far
    (PAINT_NEAR_TONE) from the threads round it is a drawn line, to be stitched as a run or a column."""
    n, one = len(plab), np.ones((3, 3), np.uint8)
    far = np.linalg.norm(plab[:, None] - plab[None], axis=2) > PAINT_NEAR_TONE
    small = np.zeros(lab.shape, bool)
    for k in range(n):
        cc, m = ndi.label(lab == k)
        if m:
            bad = np.bincount(cc.ravel()) < PAINT_MIN_AREA * PPM ** 2
            bad[0] = False
            own = cc > 0
            rim = own & ~(cv2.erode(own.astype(np.uint8), one) > 0)
            line = bad & (np.bincount(cc[rim], minlength=m + 1) / 2.0 >= PAINT_LINE_MIN * PPM)
            if line.any():                           # long and thin: is the thread round it a different ink, and is it outside the fur?
                near = cv2.dilate(np.where(line[cc], cc, 0).astype(np.float32), one).astype(np.int32)
                ring = (near > 0) & ~own & (lab != BG)
                round_it = np.bincount(near[ring], minlength=m + 1)
                ink = np.bincount(near[ring], weights=far[k][lab[ring]], minlength=m + 1) > 0.5 * round_it
                bad &= ~(line & ink & (np.bincount(cc[own & fields], minlength=m + 1) < 0.5 * np.bincount(cc.ravel())))
            small |= bad[cc]
''')

# ---- paint_simplify
E('''    n, design = len(pal), lab != BG
    best = np.full(lab.shape, -1.0, np.float32)
    out = lab.copy()
''', '''    n, design = len(pal), lab != BG
    best = np.full(lab.shape, -1.0, np.float32)
    out, fields = lab.copy(), np.zeros(lab.shape, bool)
''')
E('''        out[where] = np.asarray(ramp)[near]
    return paint_merge_small(out, n)
''', '''        out[where] = np.asarray(ramp)[near]
        fields |= where
    lines = paint_lines(lab, out, plab, fields)      # line work stays as drawn: the majority filter is for tone, not for ink
    out[lines] = lab[lines]
    return paint_merge_small(out, plab, fields)
''')
E('''    Then pieces too small to stitch join their surroundings."""
    n, design = len(pal), lab != BG''', '''    Line work (paint_lines) is put back as it was drawn: thinner than the filter's window, it would vanish or,
    as the gap between two letters, close up. Then pieces too small to stitch join their surroundings."""
    n, design = len(pal), lab != BG''')
