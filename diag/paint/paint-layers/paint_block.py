# ================================================================= paint-layers: complex artwork
# Everything from here to "end of paint-layers" is new; the places that call it are marked
# "paint-layers hook" (separate_colours, and three in digitize). Nothing in this block has been
# sewn: every number needs a sew-out. Measurements quoted are from the test set (muuu = the
# painterly test piece at 127 mm).
#
# Recognising complex artwork (from the artwork alone, no option):
PAINT_FLAT_MAX = 0.53      # share of the design's pixels that are flat (3x3 range <= 18): complex artwork lies below (measured: flat logos 0.64-0.92, complex pieces 0.16-0.43)
PAINT_FIT_MAX = 0.745      # share of the design's pixels within 30 RGB units of the flat palette: complex artwork lies below (measured: flat logos 0.83-0.97, complex pieces 0.51-0.66)
PAINT_BAND = 0.05          # dead band under both limits; inside it the decision is flagged 'marginal' on the worksheet
# Stand-in colour simplification (another prototype owns this; kept apart in paint_colours):
PAINT_COLOURS = 12         # most thread colours (a 12-needle machine)
PAINT_COLOUR_SMOOTH = 0.2  # mm, radius of the edge-keeping smoothing (median) before the colours are clustered
PAINT_COLOUR_MERGE = 9.0   # Lab distance under which two clusters are one thread
PAINT_BG_TOL = 18          # 0-255 per channel: on an opaque picture the border colour, within this, is background (the engine's own 'flat' tolerance)
# What can be stitched at all:
PAINT_GRAIN = 0.35         # mm, sigma of the window in which the tone map is taken down to what a needle can draw (a thread is 0.4 mm wide)
PAINT_MIN_AREA = 1.5       # mm2, a smaller piece of tone is not stitched as a shape: it joins its surroundings
PAINT_LINE_MIN = 3.0       # mm, a hairline shorter than this is not stitched
PAINT_SATIN_ON = 0.60      # mm, drawn width at which a stretch of line becomes a satin column; thinner stretches are a run there and back. Tried on muuu: at 0.70 the 0.7 mm outlines of the lettering came out as hairlines (bare 1.7 %); at 0.50 every lock of fur became a column (53,000 stitches, overbuilt 6.4 %)
PAINT_SATIN_OFF = 0.50     # mm, drawn width at which it turns back into a run (hysteresis, like KEY_SATIN_ON / KEY_SATIN_OFF)
PAINT_SATIN_MIN = 1.0      # mm, a satin column is never stitched narrower than this
PAINT_RUN = 1.5            # mm, stitch length of a detail run (short enough to follow a curl of hair)
PAINT_COLUMN_MAX = 3.0     # mm, a band up to this wide is stitched as a column along its length (an outline with its shadow, a lock of fur); wider areas are fills
PAINT_COLUMN_ASPECT = 3.0  # a piece is such a band when it is at least this many times longer than wide
PAINT_EDGE_PULL = 1.0      # a fill reaches this many times the fabric's pull compensation out over the open edge of the design (thread pulls in; the flat engine leaves tatami edges as drawn)
# Texture and tone ramps (what is one material):
PAINT_TEXTURE = 3.0        # mm of tone boundary per mm2 of the drawing as drawn: at or above this the place is texture (fur, foliage), not a flat shape (measured on muuu: fur 10th percentile 3.0, median 6.1; distressed lettering with its outlines median 1.7, 75th percentile 2.7)
PAINT_TEXTURE_R = 1.0      # mm, sigma of the window in which texture is measured
PAINT_RAMP_STEP = 22.0     # Lab distance between two neighbouring shades of one material (a tone ramp: fur, shading); muuu's fur shades are 15-19 apart
PAINT_WOVEN = 0.10         # two shades are woven together when they share this part of the smaller one's outline
PAINT_RAMP_SHARE = 0.60    # a place belongs to a ramp's tone field when the ramp's shades make up this share of the drawing round it (a dark outline beside a letter is not fur)
PAINT_NEAR_TONE = 25.0     # Lab distance up to which two threads are near shades (one can stand for the other in a small spot)
PAINT_SLIVER = 0.5         # mm, a part of a shade thinner than this (a thread and a bit) lying along a near shade outside the tone field is that shade's soft edge
# What is laid under what:
PAINT_BRIDGE = 2.0         # mm, a fill runs on under later colours across gaps up to twice this wide, unless an earlier fill already lies there
PAINT_BASE_OPEN = 1.5      # the ground a base lays under its tone field has this many times the normal row spacing (0.6 mm: threads 0.3 mm apart still close up, with two thirds of the thread). Tried on muuu: at 2.0 fabric shows wherever a hair on the ground is only a run stitch (bare 3.2 %); at 1.0 three layers pile up (overbuilt 7.8 %)
PAINT_SPLIT_MIN = 30.0     # mm2, a shade is threaded twice (flat shapes and lines in one pass, texture shapes in another) only if each part is at least this big
# Joining pieces of one colour instead of trimming:
PAINT_JOIN_REACH = 40.0    # mm, longest joining run (a trim costs about 7 s, 40 mm of run about 2 s)
PAINT_JOIN_ROOM = 6.0      # mm of room round two pieces in which a covered way from one to the other is looked for
PAINT_JOIN_TRY = 6         # nearest pieces tried from the end of a block before a trim is accepted
PAINT_SIDE_REACH = 6.0     # mm, a piece this near to any needle point of a block is stitched as a side trip from there (run out, piece, run back)
PAINT_JOIN_SHOWN = 4.0     # mm, most a joining run may show in a tone field on another shade of its own ramp (one more hair of that fur; at 6.0 only 7 fewer trims on muuu for 190 mm more visible run)
PAINT_JOIN_BARE = 0.4      # mm, most it may show anywhere else (one thread width, as Linker.MAX_SHOWN_MM)
PAINT_TRIM_WORTH = 4.0     # mm2, pieces that could not be joined are worth a trim of their own from this size; smaller ones are left to a near shade under or beside them
PAINT_MIN_BLOCK = 13       # stitches: a lone block with fewer, lying on an earlier fill, is a speck not worth a trim and two tie-offs
PAINT_LOG = None           # set to a list to collect every joining run as (thread rgb, points, mm shown on a flat shape, mm shown in texture) for debug drawings


def paint_lab(pal):
    """CIE Lab (L 0-100) of RGB colours: colour distances are measured in it."""
    a = np.clip(np.asarray(pal, np.float32), 0, 255).astype(np.uint8).reshape(-1, 1, 3)
    lab = cv2.cvtColor(a, cv2.COLOR_RGB2LAB).astype(np.float32).reshape(-1, 3)
    lab[:, 0] *= 100.0 / 255.0
    lab[:, 1:] -= 128.0
    return lab


def paint_detect(seen):
    """Complex artwork (painterly, textured, many shades) is recognised by two measurements of the
    artwork itself, taken by separate_colours: few flat pixels AND a flat palette that explains few
    pixels. Both must hold, so a flat logo that is small, anti-aliased or a JPEG stays a flat logo.
    Returns None for flat artwork, else the measurements (kept for the worksheet)."""
    flat, fit = seen.get("flat_share", 1.0), seen.get("palette_fit", 1.0)
    if not (flat < PAINT_FLAT_MAX and fit < PAINT_FIT_MAX):
        return None
    return dict(flat_share=round(flat, 3), palette_fit=round(fit, 3),
                marginal=bool(flat > PAINT_FLAT_MAX - PAINT_BAND or fit > PAINT_FIT_MAX - PAINT_BAND))


def paint_colours(image, width_mm, height_mm):
    """STAND-IN, not this prototype's subject: the simplest colour simplification that gives the
    stitch plan 8-12 sensible colours. The picture is brought to PPM pixels per mm (so every size
    below is in mm), smoothed a little without blurring edges, clustered in Lab, and every pixel
    takes its nearest cluster. Semi-transparent pixels keep their own colour (they are not mixed
    with white); below half opacity they are background. Returns (label map, palette) like
    separate_colours."""
    a = np.asarray(Image.open(image).convert("RGBA")).astype(np.float32)
    alpha = a[..., 3] / 255.0
    border = np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]])
    if (border[:, 3] >= 128).mean() > 0.6:           # an opaque picture: its border colour is the background
        b = np.median(border[border[:, 3] >= 128][:, :3], axis=0)
        if (np.abs(border[:, :3] - b).max(axis=1) <= PAINT_BG_TOL).mean() > 0.6:
            cc, _ = ndi.label(np.abs(a[..., :3] - b).max(axis=2) <= PAINT_BG_TOL)
            edge = np.unique(np.concatenate([cc[0], cc[-1], cc[:, 0], cc[:, -1]]))
            alpha = np.where(np.isin(cc, edge[edge > 0]), 0.0, alpha)
    ys, xs = np.nonzero(alpha >= 0.5)
    x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    if width_mm and height_mm:
        mm = min(width_mm / (x1 - x0), height_mm / (y1 - y0))
    else:
        mm = width_mm / (x1 - x0) if width_mm else height_mm / (y1 - y0)
    k = mm * PPM                                      # working pixels per source pixel
    W, H = max(1, int(round((x1 - x0) * k))), max(1, int(round((y1 - y0) * k)))
    al = alpha[y0:y1, x0:x1, None]
    prem = np.dstack([a[y0:y1, x0:x1, :3] * al, al])  # premultiplied: clear pixels lend no colour
    small = cv2.resize(prem, (W, H), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
    design = small[..., 3] >= 0.5
    rgb = np.clip(small[..., :3] / np.maximum(small[..., 3:], 1e-3), 0, 255).astype(np.uint8)
    idx = ndi.distance_transform_edt(~design, return_distances=False, return_indices=True)
    r = max(1, int(round(PAINT_COLOUR_SMOOTH * PPM)))
    smooth = cv2.medianBlur(rgb[idx[0], idx[1]], 2 * r + 1)
    px = paint_lab(smooth[design])
    cv2.setRNGSeed(7)                                 # the same picture always gives the same colours
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 40, 0.2)
    sample = px[::max(1, len(px) // 150000)]
    _, _, cen = cv2.kmeans(sample, min(PAINT_COLOURS, len(sample)), None, crit, 3, cv2.KMEANS_PP_CENTERS)
    cen, wgt = [c for c in cen], [1.0] * len(cen)
    while len(cen) > 2:                               # two clusters nearer than PAINT_COLOUR_MERGE are one thread
        D = np.linalg.norm(np.array(cen)[:, None] - np.array(cen)[None], axis=2) + np.eye(len(cen)) * 1e6
        i, j = np.unravel_index(D.argmin(), D.shape)
        if D[i, j] >= PAINT_COLOUR_MERGE:
            break
        cen[i] = (cen[i] * wgt[i] + cen[j] * wgt[j]) / (wgt[i] + wgt[j])
        wgt[i] += wgt[j]
        del cen[j], wgt[j]
    cen = np.array(cen, np.float32)
    lab_px = np.empty(len(px), np.int32)
    for s in range(0, len(px), 200000):
        lab_px[s:s + 200000] = ((px[s:s + 200000, None, :] - cen[None]) ** 2).sum(axis=2).argmin(axis=1)
    used = [i for i in range(len(cen)) if (lab_px == i).any()]
    lut = np.full(len(cen), -1)
    lut[used] = np.arange(len(used))
    lab = np.full(design.shape, BG, np.int32)
    lab[design] = lut[lab_px]
    pal = np.array([rgb[lab == i].mean(axis=0) for i in range(len(used))])      # the thread is the mean of what it stands for
    return lab, pal


def paint_merge_small(lab, n):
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
    if not small.any():
        return lab
    keep = (lab != BG) & ~small
    if not keep.any():
        return lab
    d, idx = ndi.distance_transform_edt(~keep, return_indices=True)
    cc, m = ndi.label(small, structure=np.ones((3, 3)))
    touch = np.zeros(m + 1, bool)
    touch[1:] = ndi.minimum(d, cc, range(1, m + 1)) <= 1.5      # it touches something stitchable
    move = touch[cc]
    out = lab.copy()
    out[move] = lab[idx[0][move], idx[1][move]]
    return out


def paint_texture(drawn):
    """Where the drawing as drawn is TEXTURE (fur, foliage, speckle) and not a flat shape: at least
    PAINT_TEXTURE mm of tone boundary per mm2, measured in a window of PAINT_TEXTURE_R."""
    edge = np.zeros(drawn.shape, np.float32)
    edge[:, 1:] += (drawn[:, 1:] != drawn[:, :-1]) & (drawn[:, 1:] >= 0) & (drawn[:, :-1] >= 0)
    edge[1:] += (drawn[1:] != drawn[:-1]) & (drawn[1:] >= 0) & (drawn[:-1] >= 0)
    dens = cv2.GaussianBlur(edge, (0, 0), PAINT_TEXTURE_R * PPM) * PPM          # mm of boundary per mm2
    return (dens >= PAINT_TEXTURE) & (drawn != BG)


def paint_simplify(lab, pal):
    """The tone map as a needle can draw it; what is finer than a thread (single hairs, print
    texture, dither) is taken away in two ways:
      everywhere: a majority filter of PAINT_GRAIN, which keeps lines and edges where they are and
        invents no colour between two inks;
      in a tone field (paint_field: texture made of the shades of one ramp): every point takes the
        shade nearest to the MEAN of the ramp's shades round it (the same window), so interleaved
        hairs of two shades become the shade one sees from a step back, instead of whichever
        single ink happens to be the most frequent. Shades of different materials are never mixed.
    Then pieces too small to stitch join their surroundings."""
    n, design = len(pal), lab != BG
    best = np.full(lab.shape, -1.0, np.float32)
    out = lab.copy()
    for k in range(n):
        v = cv2.GaussianBlur((lab == k).astype(np.float32), (0, 0), PAINT_GRAIN * PPM)
        win = design & (v > best)
        out[win] = k
        best = np.maximum(best, v)
    tex, plab = paint_texture(lab), paint_lab(pal)
    area = np.bincount(lab[design], minlength=n) / PPM ** 2
    for ramp in paint_ramps(lab, plab, area):
        own = np.isin(lab, ramp)
        where = paint_field(lab, ramp, tex, design)          # the ramp's tone field: only there are its shades blended
        if not where.any():
            continue
        img = np.zeros(lab.shape + (3,), np.float32)
        img[own] = np.asarray(pal, np.float32)[lab[own]]
        mean = cv2.GaussianBlur(img, (0, 0), PAINT_GRAIN * PPM) / np.maximum(
            cv2.GaussianBlur(own.astype(np.float32), (0, 0), PAINT_GRAIN * PPM)[..., None], 1e-3)
        px, shades = paint_lab(mean[where]), plab[ramp]
        near = np.empty(len(px), np.int32)
        for i in range(0, len(px), 200000):
            near[i:i + 200000] = ((px[i:i + 200000, None, :] - shades[None]) ** 2).sum(axis=2).argmin(axis=1)
        out[where] = np.asarray(ramp)[near]
    return paint_merge_small(out, n)


def paint_ramps(lab, plab, area):
    """Tone ramps: shades of one material. Two colours are neighbours on a ramp when they are close
    in Lab (PAINT_RAMP_STEP) AND woven together in the picture (they share PAINT_WOVEN of the smaller
    one's outline); a ramp is a chain of at least three such colours. Returns lists of colour numbers,
    the largest ramp first."""
    n = len(plab)
    B = np.zeros((n, n))
    for p, q in ((lab[:, 1:], lab[:, :-1]), (lab[1:], lab[:-1])):
        ok = (p != q) & (p >= 0) & (q >= 0)
        np.add.at(B, (p[ok], q[ok]), 1)
    B = B + B.T
    tot = np.maximum(B.sum(axis=1), 1)
    dE = np.linalg.norm(plab[:, None] - plab[None], axis=2)
    root = list(range(n))

    def find(i):
        while root[i] != i:
            i = root[i]
        return i
    for i in range(n):
        for j in range(i + 1, n):
            if area[i] > 0 and area[j] > 0 and dE[i, j] <= PAINT_RAMP_STEP and B[i, j] >= PAINT_WOVEN * min(tot[i], tot[j]):
                root[find(j)] = find(i)
    ramps = defaultdict(list)
    for i in range(n):
        if area[i] > 0:
            ramps[find(i)].append(i)
    return sorted((r for r in ramps.values() if len(r) >= 3), key=lambda r: -sum(area[i] for i in r))


def paint_order(lab, plab, area):
    """The colours in their basic order. The middle shade of each tone ramp (the one nearest the
    ramp's mean colour) is its BASE and goes first: it is the shade that has to be covered least.
    The rest follow from light to dark. paint_passes turns this into the stitch order.
    Returns (order, bases, ramps)."""
    ramps = paint_ramps(lab, plab, area)
    bases = []
    for r in ramps:
        mean = sum(plab[i] * area[i] for i in r) / sum(area[i] for i in r)
        bases.append(min(r, key=lambda i: float(np.linalg.norm(plab[i] - mean))))
    rest = sorted((i for i in range(len(plab)) if area[i] > 0 and i not in bases), key=lambda i: -plab[i][0])
    return bases + rest, bases, ramps


def paint_split(m, sl, shape):
    """One connected shape -> the pieces to stitch, for complex artwork. As split_comp, but a band
    need not keep an even width to be stitched along its length: an outline that swells into a
    drop shadow, or a lock of fur, is one column whose edges follow the drawing (split_comp would
    make it a flat fill, whose rows cannot follow a band thinner than their spacing)."""
    c = measure(m)
    if c is None:
        return []
    c["sl"] = sl
    band = lambda x: x["length"] >= PAINT_COLUMN_ASPECT * x["med"] and x["med"] <= PAINT_COLUMN_MAX
    r = int(round(PAINT_COLUMN_MAX / 2 * PPM))
    thick = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))) > 0
    if thick.sum() < 0.08 * m.sum():                 # no real solid part: one piece, column or shape
        c["stroke"] = bool(band(c))
        return [c]
    solid = ndi.binary_dilation(thick, iterations=int(0.5 * PPM)) & m
    rest = m & ~ndi.binary_dilation(thick, iterations=int(0.3 * PPM))
    lbl, _ = ndi.label(rest, structure=np.ones((3, 3)))
    out = []
    for j, s2 in enumerate(ndi.find_objects(lbl), 1):
        piece = lbl[s2] == j
        if piece.sum() >= PAINT_MIN_AREA * PPM ** 2:
            pm, fs = recrop(piece, s2, sl, shape)
            line = measure(pm)
            if line and band(line) and line["length"] >= PAINT_LINE_MIN:
                line["sl"], line["stroke"] = fs, True
                out.append(line)
                continue
        solid[s2] |= piece
    lbl, _ = ndi.label(solid)
    for j, s2 in enumerate(ndi.find_objects(lbl), 1):
        pm, fs = recrop(lbl[s2] == j, s2, sl, shape)
        part = measure(pm)
        if part and part["area"] >= 0.25:
            part["sl"], part["stroke"] = fs, False
            out.append(part)
    return out


def paint_strokes(m, dt, fab, off):
    """Line work of complex artwork, one continuous path per connected line (no jumps): the thread
    runs out along each branch and comes back. A stretch drawn at least PAINT_SATIN_ON wide comes
    back as a satin column of at least PAINT_SATIN_MIN; a thinner stretch is a run there and back
    (two threads: a drawn hairline). Built from the engine's own stroke parts, with these widths."""
    branches = skeleton_branches(m, dt, 0.5 * PPM)
    if not branches:
        return []
    deg = defaultdict(int)
    for u, v, _ in branches:
        deg[u] += 1
        deg[v] += 1
    parts = []                                       # (node a, node b, centreline, is_satin, taper at a, taper at b)
    for ei, (u, v, p) in enumerate(branches):
        a = prep_branch(p, dt, deg[u] == 1, deg[v] == 1, False, m, off)
        w = prep_branch(p, dt, deg[u] == 1, deg[v] == 1, True, m, off)      # the smooth path, its width measured over 0.5 mm
        if len(w) == len(a):
            a[:, 2] = w[:, 2]
        secs, prev = split_sections(a, PAINT_SATIN_ON, PAINT_SATIN_OFF), u
        for k, (i0, i1, sat) in enumerate(secs):
            nxt = v if k == len(secs) - 1 else ("cut", ei, k)
            parts.append((prev, nxt, a[i0:i1 + 1], sat, k > 0 or deg[u] == 1, k < len(secs) - 1 or deg[v] == 1))
            prev = nxt
    adj, d2 = defaultdict(list), defaultdict(int)
    for i, (u, v, *_ ) in enumerate(parts):
        adj[u].append(i)
        d2[u] += 1
        d2[v] += 1
        if v != u:
            adj[v].append(i)
    used, blocks = set(), []

    def dfs(n, visited, out):
        for ei in adj[n]:
            if ei in used:
                continue
            used.add(ei)
            u, v, a, sat, ta, tb = parts[ei]
            if u == n:
                fwd, other = a, v
            else:
                fwd, other, ta, tb = a[::-1], u, tb, ta
            out.extend(run_points(fwd, 2.0 if sat else PAINT_RUN))
            if other not in visited:
                visited.add(other)
                dfs(other, visited, out)
            if sat:
                out.extend(satin_along(fwd[::-1], fab["spacing"], fab["pull"], mask=m, off=off, bold=fab.get("bold", 0.0),
                                       taper=(tb, ta), key_min=PAINT_SATIN_MIN))
            else:
                out.extend(run_points(fwd[::-1], PAINT_RUN))

    for start in sorted(adj, key=lambda n: d2[n]):   # start each line at a free end
        if all(e in used for e in adj[start]):
            continue
        out = []
        dfs(start, {start}, out)
        if len(out) > 1:
            blocks.append(out)
    return blocks


def paint_fill(poly, angle, fab, on_base, spacing=None):
    """A tatami fill. On a base the base is its underlay: top rows only, so three layers never stack.
    spacing: row spacing of an open ground (default: the fabric's fill spacing)."""
    if not on_base and spacing is None:
        return tatami(poly, angle, fab)
    blocks = []
    for p in sorted(polys_of(poly), key=lambda g: -g.area):
        blocks.extend(fill_points(p, angle, spacing or fab["fill"], FILL_STITCH, None, Router(p), True))
    return blocks


def paint_stitch(comps, lap, based, fab, angle, open_edge):
    """Stitches for the pieces of one colour. lap: where a shape may reach under a later colour.
    based: where an earlier fill already lies (a shape there needs no underlay of its own).
    open_edge: the fabric outside the design; a fill reaches PAINT_EDGE_PULL x the pull compensation onto it.
    Returns (items, owners): the blocks of each piece that got stitches, and that piece."""
    r = int(round(fab["overlap"] * PPM))
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    rp = int(round(PAINT_EDGE_PULL * fab["pull"] * PPM))
    kpull = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * rp + 1, 2 * rp + 1))
    items, owners = [], []
    for c in comps:
        m, sl, blocks = c["m"], c["sl"], None
        off = (sl[0].start, sl[1].start)
        if c["stroke"]:
            blocks = paint_strokes(m, c["dt"], fab, off)
            if blocks:                               # where the line swells into a blob, a small fill goes underneath
                blocks = uncovered_patches(m, blocks, fab, off) + blocks
        if not blocks:
            grown = (cv2.dilate(m.astype(np.uint8), ker) > 0) & (m | lap[sl])
            if rp:
                grown |= (cv2.dilate(m.astype(np.uint8), kpull) > 0) & open_edge[sl]
            on_base = bool(based[sl][m].mean() > 0.5)
            blocks = []
            for poly in mask_to_polys(grown, off):
                if poly.area < 0.25:
                    continue
                if c.get("ground"):                  # the open ground of a tone field, rows across those of the shapes on it
                    blocks.extend(paint_fill(poly, angle + 90, fab, True, fab["fill"] * PAINT_BASE_OPEN))
                    continue
                b = blob_satin(poly, fab) if c["area"] < 120 else None
                blocks.extend(b or paint_fill(poly, angle, fab, on_base))
        blocks = [b for b in blocks if len(b) > 1]
        if blocks:
            items.append(blocks)
            owners.append(c)
    return items, owners


def paint_place(drawn, lab):
    """The drawing as it was before simplification, laid over the tone map read back from the
    vector (same scale; matched by their bounding boxes). None if the two do not fit."""
    ys, xs = np.nonzero(lab != BG)
    yd, xd = np.nonzero(drawn != BG)
    if abs((ys.max() - ys.min()) - (yd.max() - yd.min())) > 0.5 * PPM or abs((xs.max() - xs.min()) - (xd.max() - xd.min())) > 0.5 * PPM:
        return None
    oy, ox = int(ys.min() - yd.min()), int(xs.min() - xd.min())
    placed = np.full(lab.shape, BG, np.int32)
    h, w = drawn.shape
    y0, x0, y1, x1 = max(0, oy), max(0, ox), min(lab.shape[0], oy + h), min(lab.shape[1], ox + w)
    placed[y0:y1, x0:x1] = drawn[y0 - oy:y1 - oy, x0 - ox:x1 - ox]
    return placed


class PaintLinker:
    """Joins two pieces of one colour with a running stitch instead of a trim, the way a digitizer
    joins fur strokes. cls says, for every point of the design, what a run of this thread does there:
    1 = it will be covered by a later colour; 2 = it lies in the thread's own fill;
    3 = it shows, but in the tone field of its own ramp, like one more hair of that fur (allowed for PAINT_JOIN_SHOWN);
    0 = it shows on fabric or on a flat shape (allowed for PAINT_JOIN_BARE only)."""
    COST = (1e4, 1.0, 2.0, 8.0)

    def __init__(self, cls, rgb=None):
        self.cls, self.rgb = cls, rgb
        size = (max(1, cls.shape[1] * RPPM // PPM), max(1, cls.shape[0] * RPPM // PPM))
        part = [cv2.resize((cls == k).astype(np.float32), size, interpolation=cv2.INTER_AREA) for k in range(4)]
        cost = sum(self.COST[k] * part[k] for k in (1, 2, 3)) / np.maximum(part[1] + part[2] + part[3], 1e-6)
        self.cost = np.where(part[0] > 0.5, self.COST[0], cost)

    def shown(self, pts):
        """(mm shown on a different colour, mm shown on a neighbouring shade) along straight stitches."""
        fine = resample(np.array(pts, dtype=float), 0.1)
        x = np.clip(np.round(fine[:, 0] * PPM).astype(int), 0, self.cls.shape[1] - 1)
        y = np.clip(np.round(fine[:, 1] * PPM).astype(int), 0, self.cls.shape[0] - 1)
        c = self.cls[y, x]
        return float((c == 0).sum()) * 0.1, float((c == 3).sum()) * 0.1

    def ok(self, pts):
        bare, tone = self.shown(pts)
        return bare <= PAINT_JOIN_BARE and tone <= PAINT_JOIN_SHOWN

    def route(self, a, b):
        d = dist(a, b)
        if d < 0.3:
            return [b]
        if d > PAINT_JOIN_REACH:
            return None
        straight = run_points([a, b], 2.2)
        if self.ok(straight):
            return self.done(a, straight[1:])
        h, w = self.cost.shape
        m = PAINT_JOIN_ROOM
        x0, x1 = int(max(0, (min(a[0], b[0]) - m) * RPPM)), int(min(w, (max(a[0], b[0]) + m) * RPPM + 1))
        y0, y1 = int(max(0, (min(a[1], b[1]) - m) * RPPM)), int(min(h, (max(a[1], b[1]) + m) * RPPM + 1))
        win = self.cost[y0:y1, x0:x1]
        if win.size == 0:
            return None
        cell = lambda q: (int(np.clip(q[1] * RPPM - y0, 0, win.shape[0] - 1)), int(np.clip(q[0] * RPPM - x0, 0, win.shape[1] - 1)))
        path, _ = route_through_array(win, cell(a), cell(b), fully_connected=True, geometric=True)
        path = np.array(path)
        if (win[path[:, 0], path[:, 1]] >= self.COST[0]).sum() > 2:
            return None
        mmp = np.stack([(path[:, 1] + x0 + 0.5) / RPPM, (path[:, 0] + y0 + 0.5) / RPPM], axis=1)
        line = LineString(np.vstack([[a], mmp, [b]])).simplify(0.25)
        if line.length > PAINT_JOIN_REACH:
            return None
        pts = run_points(list(line.coords), 2.2)
        return self.done(a, pts[1:]) if self.ok(pts) else None

    def done(self, a, link):
        if PAINT_LOG is not None:
            PAINT_LOG.append((self.rgb, [a] + list(link)) + self.shown([a] + list(link)))
        return link


def paint_join(items, pos, lk):
    """Order the pieces of one colour and join them with running stitches instead of trims.
    A block grows in two ways until neither works: (1) from its END the nearest pieces are tried
    in turn (PAINT_JOIN_TRY of them) and the first that an acceptable run reaches is stitched next;
    (2) from ANY needle point of the block a piece within PAINT_SIDE_REACH is stitched as a side
    trip - run out, the piece, run back - which is how a digitizer branches off to a fur stroke.
    What is left starts a new block after a trim.
    Returns (blocks, the piece numbers each block is made of, position)."""
    units = [(b, i) for i, it in enumerate(items) for b in it if len(b) > 1]      # one continuous path each
    if not units:
        return [], [], pos
    S = np.array([u[0][0] for u in units], dtype=float)
    left, out, made = list(range(len(units))), [], []
    while left:
        la = np.array(left)
        k = 0 if pos is None else int(np.argmin(np.hypot(S[la, 0] - pos[0], S[la, 1] - pos[1])))
        u = left.pop(k)
        cur, ids, grew = list(units[u][0]), {units[u][1]}, True
        while grew and left:
            grew = False
            while left:                               # (1) carry on from the end
                la = np.array(left)
                d = np.hypot(S[la, 0] - cur[-1][0], S[la, 1] - cur[-1][1])
                hit = None
                for j in np.argsort(d)[:PAINT_JOIN_TRY]:
                    if d[j] > PAINT_JOIN_REACH:
                        break
                    link = lk.route(cur[-1], tuple(S[la[j]]))
                    if link is not None:
                        hit = (int(j), link)
                        break
                if hit is None:
                    break
                u = left.pop(hit[0])
                cur += hit[1][:-1] + list(units[u][0])
                ids.add(units[u][1])
                grew = True
            if left:                                  # (2) side trips from any needle point
                la = np.array(left)
                dq, iq = cKDTree(np.array(cur)).query(S[la])
                trips = []
                for j in np.argsort(dq):
                    if dq[j] > PAINT_SIDE_REACH:
                        break
                    u, q = int(la[j]), cur[int(iq[j])]
                    b = units[u][0]
                    there = lk.route(q, b[0])
                    if there is None:
                        continue
                    back = (there[:-1][::-1] + [q]) if dist(b[0], b[-1]) < 0.5 else lk.route(b[-1], q)
                    if back is not None:
                        trips.append((int(iq[j]), u, there, back))
                for at, u, there, back in sorted(trips, key=lambda t: -t[0]):
                    cur[at + 1:at + 1] = there[:-1] + list(units[u][0]) + back
                    left.remove(u)
                    ids.add(units[u][1])
                    grew = True
        out.append(cur)
        made.append(ids)
        pos = cur[-1]
    return out, made, pos


def paint_field(lab, ramp, texture, design):
    """The tone field of a ramp: where the drawing is texture made of the ramp's shades (they make
    up PAINT_RAMP_SHARE of the drawing round the point). One animal's fur is a field; a dark outline
    round a letter, though it has a shade of the ramp, is not."""
    own = np.isin(lab, ramp)
    share = cv2.GaussianBlur(own.astype(np.float32), (0, 0), PAINT_TEXTURE_R * PPM) / np.maximum(
        cv2.GaussianBlur(design.astype(np.float32), (0, 0), PAINT_TEXTURE_R * PPM), 1e-3)
    return own & texture & (share >= PAINT_RAMP_SHARE)


def paint_strays(lab, plab, design, texture):
    """Outside its tone field a ramp has no shading to show. There,
      (a) a piece of one of its shades under PAINT_TRIM_WORTH takes the colour of the near shade
          (PAINT_NEAR_TONE) it shares most of its rim with: it is that neighbour's halo, not a shape;
      (b) the parts of a shade thinner than PAINT_SLIVER that lie along a near shade with more area
          in the design are that shade's soft edge (the brown rim a black outline gets from
          anti-aliasing) and are given to it, point by point. So an outline is stitched once, at
          its full drawn width, instead of as two hairlines side by side.
    Inside the field (an eye in the fur) nothing is touched. Returns the mm2 changed; `lab` is changed in place."""
    n, before = len(plab), lab.copy()
    area = np.bincount(lab[design], minlength=n) / PPM ** 2
    dE = np.linalg.norm(plab[:, None] - plab[None], axis=2)
    r = max(1, int(round(PAINT_SLIVER / 2 * PPM)))
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    for ramp in paint_ramps(lab, plab, area):
        field = paint_field(lab, ramp, texture, design)
        for c in sorted(ramp, key=lambda i: area[i]):          # the rarest shade first: a rim is rarer than what it rims
            cc, m = ndi.label(lab == c, structure=np.ones((3, 3)))
            for k, sl in enumerate(ndi.find_objects(cc), 1):
                sl = padded(sl, lab.shape, 3)
                piece = cc[sl] == k
                if piece.sum() >= PAINT_TRIM_WORTH * PPM ** 2 or field[sl][piece].mean() > 0.1:
                    continue
                rim = lab[sl][ndi.binary_dilation(piece, iterations=2) & ~piece]
                rim = rim[rim >= 0]
                rim = rim[dE[c, rim] <= PAINT_NEAR_TONE]
                if rim.size:
                    lab[sl][piece] = np.bincount(rim).argmax()
            own = lab == c
            bigger = [j for j in range(n) if j != c and area[j] > area[c] and dE[c, j] <= PAINT_NEAR_TONE]
            thin = own & ~field & ~(cv2.morphologyEx(own.astype(np.uint8), cv2.MORPH_OPEN, ker) > 0)
            if bigger and thin.any():
                d, idx = ndi.distance_transform_edt(~np.isin(lab, bigger), return_indices=True)
                move = thin & (d <= PAINT_SLIVER * PPM)
                lab[move] = lab[idx[0][move], idx[1][move]]
    return float((lab != before).sum()) / PPM ** 2


def paint_passes(lab, plab, area, design, texture):
    """The stitch order, as a list of (colour, mask of its pieces in this pass).
      1. The BASE of each tone ramp (paint_order). It is laid as one fill under the ramp's whole
         tone field (paint_field): per object, never under the whole design.
      2. Everything that is not a shade lying on such a base - flat shapes, line work, colours
         outside a ramp - from light to dark, so a dark thread never lies under a light one and
         the darkest (the drawing's ink: outlines) goes over the shapes it outlines.
      3. The other shades of each ramp where they lie on its base - the shadow and highlight shapes
         of the texture. They cannot show fabric (the base is beneath) and they lap nothing, so
         their order is free, and it is chosen for the joins: a shade whose pieces lie far apart
         goes early, because its joining runs are then covered by the shades that follow; the
         shade that is woven most densely goes last, its pieces are a hair's length apart anyway.
         Coming after step 2, these shapes also cover the joining runs of every earlier colour.
    A shade with pieces of both kinds is threaded twice only if each part is worth it (PAINT_SPLIT_MIN).
    Returns (passes, bases, ramps, fields): fields[i] is the tone field of bases[i]."""
    order, bases, ramps = paint_order(lab, plab, area)
    hop = int(round(PAINT_JOIN_SHOWN / 2 * PPM)) // 4          # measured on a quarter-size copy
    kh = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * hop + 1, 2 * hop + 1))
    passes, textured, rest, fields = [(b, lab == b) for b in bases], [], {}, []
    for ramp, b in zip(ramps, bases):
        ground = paint_field(lab, ramp, texture, design)
        fields.append(ground)
        for c in ramp:
            if c == b:
                continue
            m = lab == c
            on = m & ground & design
            a_on, a_off = on.sum() / PPM ** 2, (m & ~on).sum() / PPM ** 2
            if a_on >= PAINT_SPLIT_MIN and a_off >= PAINT_SPLIT_MIN:
                rest[c] = m & ~on
            elif a_on >= a_off:
                on = m
            else:
                continue                             # all of it stays in the light-to-dark sequence
            apart = ndi.label(cv2.dilate(on[::4, ::4].astype(np.uint8), kh))[1]     # blocks it would need if only short hops were possible
            textured.append((-apart, c, on))
    done = {c for _, c, _ in textured if c not in rest}
    late = [(c, rest.get(c, lab == c)) for c in order if c not in bases and c not in done]
    for c, m in late + [(c, m) for _, c, m in sorted(textured, key=lambda t: t[:2])]:
        if passes[len(bases):] and passes[-1][0] == c:      # the same thread twice in a row is one pass
            passes[-1] = (c, passes[-1][1] | m)
        else:
            passes.append((c, m))
    return passes, bases, ramps, fields


def paint_plan(lab, pal, fab, warnings, notes, seen):
    """THE STITCH PLAN FOR COMPLEX ARTWORK. `lab` is the tone map read back from the vector (changed
    in place: pieces the vector round trip left too small are merged). Returns (sequence, seq_ci)
    exactly as the flat-logo planner builds them."""
    n = len(pal)
    plab = paint_lab(pal)
    lab[:] = paint_merge_small(lab, n)
    design = lab != BG
    area = np.bincount(lab[design], minlength=n) / PPM ** 2
    dE = np.linalg.norm(plab[:, None] - plab[None], axis=2)
    drawn = None if seen.get("drawn") is None else paint_place(seen["drawn"], lab)
    texture = paint_texture(drawn) if drawn is not None else np.zeros(lab.shape, bool)     # no drawing to measure: nothing counts as texture
    strays = paint_strays(lab, plab, design, texture)
    lab[:] = paint_merge_small(lab, n)
    area = np.bincount(lab[design], minlength=n) / PPM ** 2
    passes, bases, ramps, fields = paint_passes(lab, plab, area, design, texture)
    # 1. what lies where. A base lies under its whole tone field. Every pass's fill is its own
    # shapes, plus the gaps between them (up to 2 x PAINT_BRIDGE wide) that later passes will be
    # stitched on - unless an earlier fill already lies there. So outside the tone fields the
    # first colour of a place is that place's base (a letter under its outline, petals under
    # their veins), object by object, and nothing is ever laid under the whole design.
    r = int(round(PAINT_BRIDGE * PPM))
    kb = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    floods, before, after = [], [], []
    under, later = np.zeros(lab.shape, bool), design.copy()
    first = np.full(lab.shape, BG, np.int32)         # the colour of the first fill laid at each point
    for i, (c, m) in enumerate(passes):
        later = later & ~m
        if i < len(bases):
            m = m | fields[i]
        closed = cv2.morphologyEx(np.pad(m.astype(np.uint8), r), cv2.MORPH_CLOSE, kb)[r:-r, r:-r] > 0
        before.append(under)
        after.append(later)
        floods.append(m | (closed & later & ~under))
        first[floods[-1] & ~under] = c
        under = under | floods[-1]
    sequence, seq_ci, pos, log = [], [], None, []
    for rank, (c, _) in enumerate(passes):
        name = colour_name(pal[c])
        angle = FILL_ANGLES[rank % len(FILL_ANGLES)]
        # 2. the pieces of this pass: solid parts are fills, long even stretches are lines.
        # A base is two things: the open ground under its tone field, then its own shapes on it.
        is_base = rank < len(bases) and fields[rank].any()
        grounds, comps = [], []
        cc, m = ndi.label(passes[rank][1] if is_base else floods[rank], structure=np.ones((3, 3)))
        for k, sl in enumerate(ndi.find_objects(cc), 1):
            sl = padded(sl, lab.shape)
            piece = cc[sl] == k
            if piece.sum() < 0.25 * PPM ** 2:
                continue
            for x in paint_split(piece, sl, lab.shape):
                if x["stroke"] and x["med"] < MIN_SATIN and x["length"] < PAINT_LINE_MIN:
                    continue                         # a hair too short to be worth a run
                comps.append(x)
        if is_base:
            cc, m = ndi.label(floods[rank], structure=np.ones((3, 3)))
            for k, sl in enumerate(ndi.find_objects(cc), 1):
                sl = padded(sl, lab.shape)
                piece = cc[sl] == k
                if piece.sum() >= 0.25 * PPM ** 2:
                    grounds.append(dict(m=piece, sl=sl, dt=None, stroke=False, ground=True, area=piece.sum() / PPM ** 2,
                                        med=99.0, p10=99.0, p90=99.0, length=0.0))
        # 3. stitches. A shape reaches under later colours only where no earlier fill lies beneath
        # (there the base already keeps the fabric from showing, and a second lap would pile up),
        # and only to the middle of what lies on it (a fill must not come out on the far side of a thin line).
        h2 = (slice(None, None, 2), slice(None, None, 2))
        d1 = ndi.distance_transform_edt(~floods[rank][h2])
        d2 = ndi.distance_transform_edt((floods[rank] | after[rank])[h2])
        mid = np.repeat(np.repeat(d1 <= d2 + 0.05 * PPM, 2, axis=0), 2, axis=1)[:lab.shape[0], :lab.shape[1]]
        mid = np.pad(mid, ((0, lab.shape[0] - mid.shape[0]), (0, lab.shape[1] - mid.shape[1])))
        lap = after[rank] & ~before[rank] & mid
        items, owners = paint_stitch(comps, lap, floods[rank] if is_base else before[rank], fab, angle, ~design)
        # 4. order and join
        cls = np.zeros(lab.shape, np.uint8)
        for r_, f in zip(ramps, fields):
            if c in r_:
                cls[f] = 3                           # the tone field of the thread's own ramp
        cls[floods[rank]] = 2
        for f in floods[rank + 1:]:
            cls[f] = 1
        lk = PaintLinker(cls, tuple(int(v) for v in pal[c]))
        under_blocks = []
        if grounds:                                  # the ground first, whole; its own shapes follow from where it ends
            g_items, _ = paint_stitch(grounds, lap, before[rank], fab, angle, ~design)
            under_blocks, _, pos = paint_join(g_items, pos, lk)
        blocks, made, end = paint_join(items, pos, lk)
        # 5. is every trim worth it? A block that could not be joined to anything is not stitched in
        # this pass when it is a speck (under PAINT_MIN_BLOCK stitches) or its pieces are under
        # PAINT_TRIM_WORTH all told, and something can stand for it: the earlier fill it lies on
        # (any fill for a speck, a near shade for a small piece), or else a later pass of a near
        # shade that touches it and takes it over (finer detail is merged into its surroundings).
        kept, dropped = [], 0
        for b, ids in zip(blocks, made):
            small = sum(owners[i]["area"] for i in ids) < PAINT_TRIM_WORTH
            speck = len(b) < PAINT_MIN_BLOCK
            if (small or speck) and len(blocks) > 1:
                under_it = np.concatenate([first[owners[i]["sl"]][owners[i]["m"]] for i in ids])
                on_fill = (under_it >= 0) & (under_it != c)
                near = on_fill.copy()
                near[on_fill] = dE[c, under_it[on_fill]] <= PAINT_NEAR_TONE
                if (speck and on_fill.mean() > 0.9) or (small and near.mean() > 0.9):
                    dropped += 1
                    continue
                # not on a fill: hand it to a later pass of a near shade that touches it, which then
                # stitches it as part of its own piece (no trim, no gap)
                heir = None
                for j in range(rank + 1, len(passes)):
                    if dE[c, passes[j][0]] <= PAINT_NEAR_TONE and all(
                            (floods[j][owners[i]["sl"]] & ndi.binary_dilation(owners[i]["m"], iterations=2)).any() for i in ids):
                        heir = j
                        break
                if heir is not None:
                    for i in ids:
                        floods[heir][owners[i]["sl"]] |= owners[i]["m"]
                    dropped += 1
                    continue
            kept.append(b)
        if under_blocks and kept:                    # from the ground straight on to the first shape, if a run can
            link = lk.route(under_blocks[-1][-1], kept[0][0])
            if link is not None:
                kept[0] = under_blocks.pop() + link[:-1] + kept[0]
        blocks = [split_long(b) for b in (clean_block(b) for b in under_blocks + kept) if len(b) > 1]
        if blocks:
            pos = blocks[-1][-1]
        log.append(dict(colour=name, rgb=[int(v) for v in pal[c]], base=bool(rank < len(bases)), pieces=len(items),
                        blocks=len(blocks), left_out=dropped, fill_mm2=round(float(floods[rank].sum()) / PPM ** 2, 1)))
        if DEBUG:
            print("  paint %-10s %-16s %s pieces %4d blocks %4d left out %3d" % (
                name, tuple(int(v) for v in pal[c]), "BASE" if rank < len(bases) else "    ", len(items), len(blocks), dropped), file=sys.stderr)
        if blocks:
            sequence.append((tuple(int(v) for v in pal[c]), name, blocks))
            seq_ci.append(c)
    DECISIONS.clear()
    DECISIONS.append(dict(kind="paint", flat_share=seen["flat_share"], palette_fit=seen["palette_fit"], marginal=seen["marginal"],
                          texture_mm2=round(float((design & texture).sum()) / PPM ** 2, 1), soft_edges_merged_mm2=round(strays, 1)))
    DECISIONS.extend(dict(kind="paint ramp", shades=[colour_name(pal[i]) for i in r_], rgb=[[int(v) for v in pal[i]] for i in r_],
                          base=colour_name(pal[b_])) for r_, b_ in zip(ramps, bases))
    DECISIONS.extend(dict(kind="paint pass", **row) for row in log)
    if DEBUG:
        for r_, b_ in zip(ramps, bases):
            print("  ramp: %s  base %s" % ([tuple(int(v) for v in pal[i]) for i in r_], tuple(int(v) for v in pal[b_])), file=sys.stderr)
    threads = len({s_[0] for s_ in sequence})
    notes.append("Complex artwork (flat pixels %.0f %%, flat palette explains %.0f %%%s): stitched as tonal layers in %d "
                 "thread colours and %d passes. Base shade%s: %s. Not yet sewn." % (
                     100 * seen["flat_share"], 100 * seen["palette_fit"], ", MARGINAL - review" if seen["marginal"] else "",
                     threads, len(sequence), "s" if len(bases) != 1 else "", ", ".join(colour_name(pal[b]) for b in bases) or "none"))
    return sequence, seq_ci


def paint_finish(image, out, vector, is_vector, sequence, seq_ci, pal, lab, target, machine, software, fabric,
                 placement, fab, notes, warnings):
    """The same output step as the end of digitize() (stitch plan, machine files, preview, match
    report, worksheet), for a sequence built by paint_plan."""
    if not sequence:
        raise SystemExit("Nothing in this artwork is large enough to stitch at this size.")
    centre = (lab.shape[1] / PPM / 2, lab.shape[0] / PPM / 2)
    pat = build_pattern(sequence, centre)
    Path(str(out) + "_stitches.json").write_text(json.dumps({
        "centre": [float(centre[0]), float(centre[1])],
        "colours": [{"rgb": [int(v) for v in rgb], "name": name,
                     "blocks": [[[round(float(x), 2), round(float(y), 2)] for x, y in b] for b in blocks]}
                    for rgb, name, blocks in sequence]}))
    fmt = machine_format(machine)
    files = [] if is_vector else [vector.name]
    for f in dict.fromkeys(["dst", fmt]):
        pe.write(pat, str(out) + "." + f)
        files.append(out.name + "." + f)
    render_preview(pat, [s[0] for s in sequence], str(out) + "_preview.png")
    match = match_report(target, sequence, seq_ci, pal, str(out) + "_match.png")
    cmds = [s[2] & pe.COMMAND_MASK for s in pat.stitches]
    ext = pat.bounds()
    per_colour = [dict(order=i + 1, name=name, hex="#%02x%02x%02x" % tuple(rgbc), stitches=sum(len(b) + 6 for b in blocks))
                  for i, (rgbc, name, blocks) in enumerate(sequence)]
    sheet = dict(source=str(image), placement=placement, fabric=fabric, machine=machine, software=software,
                 files=files, width_mm=round((ext[2] - ext[0]) / 10, 1), height_mm=round((ext[3] - ext[1]) / 10, 1),
                 stitches=cmds.count(pe.STITCH), colour_changes=cmds.count(pe.COLOR_CHANGE),
                 trims=cmds.count(pe.TRIM), colours=per_colour, edge_match=match,
                 notes=[x for x in [fab["note"]] + notes if x], warnings=sorted(warnings), decisions=list(DECISIONS))
    Path(str(out) + "_worksheet.json").write_text(json.dumps(sheet, indent=2))
    return sheet
# ================================================================= end of paint-layers
