"""Second one-off patch: ground rule, panel, letters on top, keyline on top. Applied to the file
written by build_engine.py."""
p = "engines/spike-layers/digitize.py"
src = open(p).read()
def rep(old, new, count=1):
    global src
    assert src.count(old) == count, (src.count(old), old[:90])
    src = src.replace(old, new)

# ------------------------------------------------------------------ tatami: fills stitched on top of a ground
rep('''def tatami(poly, angle, fab):
    blocks = []
    for p in sorted(polys_of(poly), key=lambda g: -g.area):
        router = Router(p)
        seq = []
        if p.area > 40:                                     # edge-run underlay
            inner = polys_of(p.buffer(-0.5))
            if inner:
                seq.append([run_points(list(max(inner, key=lambda g: g.area).exterior.coords), 2.5)])
        if p.area > 15:                                     # tatami underlay, across the top stitching''',
'''def tatami(poly, angle, fab, on_top=False):
    """on_top: a light fill stitched on a dark ground. The ground is its underlay, so it gets an edge
    run round every ring (outline and counters) and a closer top layer, and no tatami underlay."""
    blocks = []
    spacing = fab["fill"] / LIGHT_ON_DARK if on_top else fab["fill"]
    for p in sorted(polys_of(poly), key=lambda g: -g.area):
        router = Router(p)
        seq = []
        if on_top:
            for q in sorted(polys_of(p.buffer(-0.4)), key=lambda g: -g.area):
                for ring in [q.exterior] + [r for r in q.interiors if Polygon(r).area > 1.0]:
                    seq.append([run_points(list(ring.coords), 2.0)])
        elif p.area > 40:                                   # edge-run underlay
            inner = polys_of(p.buffer(-0.5))
            if inner:
                seq.append([run_points(list(max(inner, key=lambda g: g.area).exterior.coords), 2.5)])
        if p.area > 15 and not on_top:                      # tatami underlay, across the top stitching''')
rep('''                part = fill_points(p, angle, fab["fill"], FILL_STITCH, cur[-1] if cur else None, router, True)''',
    '''                part = fill_points(p, angle, spacing, FILL_STITCH, cur[-1] if cur else None, router, True)''')

# ------------------------------------------------------------------ analyse_colour: whole shapes on a ground
rep('''def analyse_colour(lab, ci, fillable=None):
    """Split one colour into the pieces to stitch and measure each one."""
    cc, n = ndi.label(lab == ci, structure=np.ones((3, 3)))
    comps = []
    for k, sl in enumerate(ndi.find_objects(cc), 1):
        sl = padded(sl, lab.shape)
        m = cc[sl] == k
        area = m.sum() / PPM ** 2
        if area < 0.25:
            continue
        if area >= 12:
            m = fill_thin_holes(m, lab[sl], fillable)
        comps.extend(x for x in split_comp(m, sl, lab.shape) if not (x["stroke"] and x["med"] < (0.5 if x["length"] >= 20 else 0.32)))
    return comps
''', '''def analyse_colour(lab, ci, fillable=None, hosts=None, whole=False):
    """Split one colour into the pieces to stitch and measure each one.
    hosts: mask of the shapes that sit on a ground. whole: this is a fill colour, so each of its
    shapes on the ground (a letter) stays ONE piece: no split into stubs, counters left open."""
    cc, n = ndi.label(lab == ci, structure=np.ones((3, 3)))
    comps = []
    for k, sl in enumerate(ndi.find_objects(cc), 1):
        sl = padded(sl, lab.shape)
        m = cc[sl] == k
        area = m.sum() / PPM ** 2
        if area < 0.25:
            continue
        on = hosts is not None and hosts[sl][m].mean() >= 0.5
        if on and whole:
            c = measure(m)
            if c and c["med"] >= 1.2:                # not a thin line: a letter-like shape
                c.update(sl=sl, stroke=False, on_ground=True, whole=True)
                comps.append(c)
                continue
        if area >= 12:
            m = fill_thin_holes(m, lab[sl], fillable)
        for x in split_comp(m, sl, lab.shape):
            if on:                                   # the ground shows where a hairline is not stitched, so keep all but specks
                x["on_ground"] = True
                hair = x["stroke"] and (x["p90"] < 0.25 or (x["p90"] < KEY_SATIN_OFF and x["length"] < 3))
            else:
                hair = x["stroke"] and x["med"] < (0.5 if x["length"] >= 20 else 0.32)
            if not hair:
                comps.append(x)
    return comps


def luminance(c):
    return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]


def find_grounds(lab, pal, comps, base=None):
    """THE GROUND RULE, decided per dark piece (never per colour pair).
    A solid piece D of a colour A is part of a GROUND, laid first under the shapes that sit in it, when
      1. D is a non-stroke piece and A is not the base-layer colour;
      2. D is not a detail sitting inside ONE lighter shape (pupil, nostril, letter counter):
         less than INSIDE_ONE of its rim lies on one lighter fill shape and it is not in that shape's hole;
      3. together with the other such pieces of A within 2 x GROUND_SPAN it forms a field whose
         concavities hold lighter shapes (each at least GROUND_LUM lighter, not the base colour, at
         least HOST_SHARE of its area inside the field) worth at least GROUND_CARRY of the field's
         own dark area, and the field holds at least GROUND_MIN_AREA of dark solid area.
    Returns (grounds, log): grounds = [dict(colour, panel, hosts, ...)], log = one row per piece and field."""
    k = PPM // RULE_PPM
    small = lab[::k, ::k]
    lums = [luminance(c) for c in pal]
    disc = lambda mm: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * int(round(mm * RULE_PPM)) + 1,) * 2)
    thin = np.zeros(lab.shape, bool)                 # thin lines (keylines) are not 'a shape something sits inside'
    for ci, c in comps.items():
        for x in c:
            if x["stroke"] and x["med"] < 1.2:
                thin[x["sl"]] |= x["m"]
    thin_s = thin[::k, ::k]
    fills = {ci: ndi.label((small == ci) & ~thin_s, structure=np.ones((3, 3)))[0] for ci in comps}
    holes = {ci: ndi.binary_fill_holes(small == ci) & (small != ci) for ci in comps}
    full = {}                                        # full-resolution connected shapes per colour, made on demand
    grounds, log = [], []
    for A, c in comps.items():
        lighter = [cj for cj in comps if cj != A and cj != base and lums[cj] >= lums[A] + GROUND_LUM]
        solid = [x for x in c if not x["stroke"] and x["area"] >= 4.0 and x["m"].shape != lab.shape]
        if A == base or not lighter or not solid:
            continue
        ids = np.zeros(lab.shape, np.int32)
        cand = []
        for i, x in enumerate(solid, 1):
            ids[x["sl"]][x["m"]] = i
        ids_s = ids[::k, ::k]
        for i, x in enumerate(solid, 1):
            d = ids_s == i
            if not d.any():
                continue
            rim = ndi.binary_dilation(d, structure=np.ones((3, 3))) & ~d
            inside = 0.0
            for cj in comps:
                if cj == A or lums[cj] <= lums[A]:
                    continue
                v = fills[cj][rim]
                v = v[v > 0]
                if v.size:
                    inside = max(inside, float(np.bincount(v).max()) / max(int(rim.sum()), 1))
                inside = max(inside, float((holes[cj] & d).sum()) / float(d.sum()))
            row = dict(kind="piece", colour=colour_name(pal[A]), area_mm2=round(x["area"], 1),
                       at_mm=[x["sl"][1].start // PPM, x["sl"][0].start // PPM], inside_one=round(inside, 2))
            if inside >= INSIDE_ONE:
                row.update(decision="detail on top", margin=round(inside - INSIDE_ONE, 2))
            else:
                row.update(margin_inside=round(INSIDE_ONE - inside, 2))
                cand.append((i, x, row))
            log.append(row)
        if not cand:
            continue
        U = np.isin(ids_s, [i for i, _, _ in cand])
        pad = int(GROUND_SPAN * RULE_PPM) + 2
        F = cv2.morphologyEx(np.pad(U, pad).astype(np.uint8), cv2.MORPH_CLOSE, disc(GROUND_SPAN))[pad:-pad, pad:-pad] > 0
        F = ndi.binary_fill_holes(F)
        fl, nf = ndi.label(F, structure=np.ones((3, 3)))
        fl_full = np.repeat(np.repeat(fl, k, axis=0), k, axis=1)[:lab.shape[0], :lab.shape[1]]
        if fl_full.shape != lab.shape:
            fl_full = np.pad(fl_full, ((0, lab.shape[0] - fl_full.shape[0]), (0, lab.shape[1] - fl_full.shape[1])))
        for f in range(1, nf + 1):
            members = [(i, x, row) for i, x, row in cand if (fl[ids_s == i] == f).mean() > 0.5]
            if not members:
                continue
            dark = sum(x["area"] for _, x, _ in members)
            field = fl_full == f
            hosts, carried, nhost = np.zeros(lab.shape, bool), 0.0, 0
            for cj in lighter:
                if cj not in full:
                    full[cj] = ndi.label(lab == cj, structure=np.ones((3, 3)))[0]
                L = full[cj]
                tot = np.bincount(L.ravel())
                ins = np.bincount(L[field], minlength=len(tot))
                ok = np.nonzero((ins >= HOST_SHARE * tot) & (tot > 0))[0]
                ok = ok[ok > 0]
                if len(ok):
                    hosts |= np.isin(L, ok)
                    carried += float(ins[ok].sum()) / PPM ** 2
                    nhost += int((tot[ok] >= 4 * PPM ** 2).sum())
            ratio = carried / max(dark, 1e-6)
            is_ground = bool(ratio >= GROUND_CARRY and dark >= GROUND_MIN_AREA)
            frow = dict(kind="field", colour=colour_name(pal[A]), pieces=len(members), dark_mm2=round(dark, 1),
                        carried_mm2=round(carried, 1), shapes_on_it=nhost, ratio=round(ratio, 2),
                        margin=round(ratio - GROUND_CARRY, 2), marginal=bool(abs(ratio - GROUND_CARRY) < GROUND_BAND),
                        decision="ground" if is_ground else "stays on top")
            log.append(frow)
            for _, _, row in members:
                row.update(decision=frow["decision"], field_ratio=frow["ratio"], margin=frow["margin"])
            if not is_ground:
                continue
            # the panel: the dark pieces, the shapes on them, and the dark channels and counters between
            Um = np.zeros(lab.shape, bool)
            for _, x, _ in members:
                Um[x["sl"]] |= x["m"]
            base_s = (Um | hosts)[::k, ::k]
            pad = int(PANEL_GAP * RULE_PPM) + 2
            closed = cv2.morphologyEx(np.pad(base_s, pad).astype(np.uint8), cv2.MORPH_CLOSE, disc(PANEL_GAP))[pad:-pad, pad:-pad] > 0
            closed = ndi.binary_fill_holes(closed)
            up = np.repeat(np.repeat(closed, k, axis=0), k, axis=1)[:lab.shape[0], :lab.shape[1]]
            if up.shape != lab.shape:
                up = np.pad(up, ((0, lab.shape[0] - up.shape[0]), (0, lab.shape[1] - up.shape[1])))
            panel = Um | hosts | ((lab == A) & up)
            pl, npn = ndi.label(panel)                # drop crumbs cut off from the panel
            if npn > 1:
                sizes = ndi.sum(panel, pl, range(1, npn + 1))
                panel &= np.isin(pl, [j + 1 for j in range(npn) if sizes[j] >= 4 * PPM ** 2])
            frow.update(panel_mm2=round(float(panel.sum()) / PPM ** 2, 1), panel_pieces=int(ndi.label(panel)[1]))
            grounds.append(dict(colour=A, panel=panel, hosts=hosts & panel, row=frow))
    return grounds, log


def extend_rows(m, others, angle, reach):
    """Pull compensation for a fill stitched on top: move each row end outwards by `reach` pixels
    along the stitch direction, but by no more than GAP_SHARE of the gap to the edge it faces
    (a counter or the next letter), so narrow gaps stay open."""
    if reach < 1:
        return m
    quarter = int(round(angle / 90.0)) % 2 if abs(angle / 90.0 - round(angle / 90.0)) < 1e-6 else None
    if quarter is None:                              # general angle: work on a rotated copy
        h, w = m.shape
        c = (w / 2.0, h / 2.0)
        R = cv2.getRotationMatrix2D(c, angle, 1.0)
        d = int(math.ceil(math.hypot(h, w)))
        R[0, 2] += d / 2.0 - c[0]
        R[1, 2] += d / 2.0 - c[1]
        rm = cv2.warpAffine(m.astype(np.uint8), R, (d, d), flags=cv2.INTER_NEAREST) > 0
        ro = cv2.warpAffine(others.astype(np.uint8), R, (d, d), flags=cv2.INTER_NEAREST) > 0
        ext = extend_rows(rm, ro, 0.0, reach)
        back = cv2.warpAffine(ext.astype(np.uint8), cv2.invertAffineTransform(R), (w, h), flags=cv2.INTER_NEAREST) > 0
        return m | (back & ~others)
    if quarter:
        return extend_rows(m.T, others.T, 0.0, reach).T
    X = m | others
    h, w = m.shape
    col = np.broadcast_to(np.arange(w), (h, w))
    left = np.maximum.accumulate(np.where(X, col, -10 ** 6), axis=1)             # nearest occupied column on the left
    right = np.minimum.accumulate(np.where(X, col, 10 ** 6)[:, ::-1], axis=1)[:, ::-1]
    dl, dr = col - left, right - col
    gap = np.clip(dl + dr - 1, 0, 10 ** 6)
    lim = np.minimum(reach, np.floor(GAP_SHARE * gap))
    rows = np.arange(h)[:, None]
    from_left = (left >= 0) & m[rows, np.clip(left, 0, w - 1)] & (dl <= lim)
    from_right = (right < w) & m[rows, np.clip(right, 0, w - 1)] & (dr <= lim)
    return m | (~X & (from_left | from_right))
''')

# ------------------------------------------------------------------ stitch_colour
rep('''def stitch_colour(comps, later, fab, angle, warnings, name, text_reset=False):
    """Generate stitches for a set of pieces of one colour. `later` = area stitched afterwards:
    solid shapes are grown underneath it so no fabric shows at the joins."""
    r = int(round(fab["overlap"] * PPM))
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    items = []
    for c in comps:
        m, sl, blocks = c["m"], c["sl"], None
        off = (sl[0].start, sl[1].start)
        if c["stroke"]:
            thin = c["med"] < 0.9
            fine = thin and c["length"] < 20                 # short and thin: lettering or small detail
            as_run = c["med"] < (MIN_SATIN if fine else 0.7)    # hairlines are run stitch, not satin
            blocks = stroke_stitches(m, c["dt"], fab, as_run, fine, 0.25 if fine else MIN_OUTLINE / 2, off)
            if blocks and not thin:''', '''def stitch_colour(comps, later, fab, angle, warnings, name, text_reset=False, ctx=None):
    """Generate stitches for a set of pieces of one colour. `later` = area stitched afterwards:
    solid shapes are grown underneath it so no fabric shows at the joins.
    ctx (only when a ground exists): letters = mask of the fills stitched on a ground,
    dark = mask of the ground's own thread, ground_angle."""
    r = int(round(fab["overlap"] * PPM))
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    items = []
    for c in comps:
        m, sl, blocks = c["m"], c["sl"], None
        off = (sl[0].start, sl[1].start)
        if c.get("ground"):                                  # one fill under the whole panel, never a satin
            grown = (cv2.dilate(m.astype(np.uint8), ker) > 0) & (m | later[sl])
            blocks = []
            for poly in mask_to_polys(grown, off):
                if poly.area >= 0.25:
                    blocks.extend(tatami(poly, ctx["ground_angle"], fab))
            blocks = [b for b in blocks if len(b) > 1]
            if blocks:
                items.append(blocks)
            continue
        if c.get("whole"):                                   # a letter on the ground: ONE fill, one direction
            # under-lap only beneath lighter lines stitched later (the keyline), and only to their
            # middle; beneath the ground's own thread nothing is needed, the ground is already there
            d1 = ndi.distance_transform_edt(~m)
            d2 = ndi.distance_transform_edt(m | later[sl])
            grown = (cv2.dilate(m.astype(np.uint8), ker) > 0) & (m | (later[sl] & ~ctx["dark"][sl] & (d1 <= d2 + 0.1 * PPM)))
            if LETTER_ROW_PULL:
                grown = extend_rows(grown, ctx["letters"][sl] & ~m, angle, int(round(fab["pull"] * PPM)))
            blocks = []
            for poly in mask_to_polys(grown, off):
                if poly.area >= 0.25:
                    blocks.extend(tatami(poly, angle, fab, on_top=True))
            blocks = [b for b in blocks if len(b) > 1]
            if blocks:
                items.append(blocks)
            continue
        if c["stroke"]:
            thin = c["med"] < 0.9
            fine = thin and c["length"] < 20                 # short and thin: lettering or small detail
            as_run = c["med"] < (MIN_SATIN if fine else 0.7)    # hairlines are run stitch, not satin
            key = bool(thin and c.get("on_ground"))          # a keyline on a ground: satin or run stretch by stretch
            if key:
                fine = False
            blocks = stroke_stitches(m, c["dt"], fab, as_run, fine, 0.25 if fine else MIN_OUTLINE / 2, off,
                                     mixed=key, avoid=ctx["letters"][sl] if key else None)
            if key:
                thin = False                                 # no run-stitch warning: it is stitched as a keyline
            if blocks and not thin and not key:''')
open(p, "w").write(src)
print("ok", len(src.splitlines()))
