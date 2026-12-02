# Complex artwork (painterly, textured, soft-edged) is flattened into the regions a digitizer would
# draw BEFORE it is given thread colours: regions first, colours second. Flat logos never come here
# (paint_measure decides from the artwork alone). All sizes are millimetres at the ordered size.
PAINT_FLAT_MAX = 0.53      # artwork is complex when less than this share of the design is flat (3x3 range of 18 or less; flat logos measure 0.64-0.92, also at half size or as JPEG 75; paintings 0.16-0.43) ...
PAINT_NEAR_MAX = 0.74      # ... AND less than this share lies within 30 RGB units of the palette of its flat pixels (flat logos 0.83-0.97, paintings 0.51-0.66)
PAINT_PPM = 8              # pixels per mm at which a painting is flattened (0.125 mm; a thread is 0.4 mm wide)
PAINT_GRAIN = 0.6          # mm, window of the median filter that flattens texture: hair strands, print speckle and grain narrower than about half of it (one thread width) disappear, edges of larger shapes stay where they are
PAINT_TONE_DE = 7.0        # Lab distance: the flattened picture is cut into regions of one tone, no pixel further than this from the tone of its region
PAINT_TONES = 48           # most tones the picture is cut into before regions are formed (a limit on work, not on threads)
PAINT_EDGE = 0.30          # mm, smoothness of region boundaries (Gaussian sigma of the vote between neighbouring regions); a tongue of a region narrower than about 0.4 mm goes to its neighbour
PAINT_TRIM = 0.20          # share of a region's pixels left out at the dark end and at the light end when its colour is measured (sparse speckle and fine lines do not tint a fill; dense texture still does)
PAINT_MARK = 60.0          # RGB distance from a region's central colour beyond which a pixel is a mark on the region (speckle, fine line) or a strand of its texture
PAINT_MARK_SHARE = 0.30    # marks on less than this share of a region are sparse and left out of its colour; on more they are texture and the region takes the plain mean of all its pixels
PAINT_MAX_THREADS = 12     # thread colours at most (needles on the machine)
PAINT_THREAD_DE = 13.0     # Lab distance: another thread is added while some colour of the regions is further than this from every thread chosen so far
PAINT_MIN_THREAD = 10.0    # mm2, a colour gets a thread of its own only if at least this much of the design has about that colour
PAINT_STRONG_DE = 30.0     # Lab distance between a region and the region round it from which it counts as a detail that stands out (leaf, tongue, eye) and not as a shade of its surroundings
PAINT_MIN_SHADE = 6.0      # mm2, a region that is only a shade of its surroundings is merged into them when smaller than this (not worth a trim; 4.0 gave 93 more trims on the 127 mm test piece for 0.17 less colour error)
PAINT_MIN_ACCENT = 1.5     # mm2, a region that stands out is merged into its surroundings only when smaller than this (about 1.2 x 1.2 mm: a handful of stitches and a trim; cannot be stitched as drawn)
PAINT_LINE_MIN = 0.75      # mm, a fine line (a part of a region narrower than this) that is to stay a line is drawn this wide: stage 2 stitches lines from 0.7 mm as satin and thinner ones as one run stitch, which leaves the fill showing on both sides of it
PAINT_LINE_DL = 15.0       # L units by which a region must be lighter than a fine line for the line to be widened into it (dark line work goes on top; light slivers in darker regions do not grow)
PAINT_LINE_DROP = 0.4      # mm, a sliver still narrower than this (one thread width) is given to what surrounds it: stage 2 would drop it and leave the place bare
PAINT_TRAVEL_DE = 22.0     # Lab distance between two threads under which a travel run of one is lost in a region of the other (stage 2: such a region may be crossed instead of trimming)
PAINT_BG_TOL = 40.0        # RGB distance from the border colour within which a pixel of an image without transparency is backdrop (when connected to the border)
PAINT_LOG = None           # set to a dict to collect intermediate pictures of the last flatten_painting() call (debug)


def paint_measure(rgb, alpha):
    """Is this complex artwork? Two measurements of the image exactly as the flat-logo path sees it
    (composited on white): the share of the design that is flat (the 3x3 test of separate_colours)
    and the share within 30 RGB units of the palette detect_palette finds in the flat pixels. A flat
    logo scores high on both, also when it is small, anti-aliased or a JPEG; a painting scores low
    on both. BOTH must be low for the artwork to be treated as complex."""
    k = np.ones((3, 3), np.uint8)
    flat = (cv2.dilate(rgb, k).astype(np.int16) - cv2.erode(rgb, k).astype(np.int16)).max(axis=2) <= 18
    s = max(1, int(round(max(rgb.shape[:2]) / 1200)))        # the shares are read on every s-th pixel
    bg = alpha[::s, ::s] < 0.5
    pal = detect_palette(rgb, flat) if flat.any() else []
    near = np.zeros(bg.shape, bool)
    if len(pal):
        sub = rgb[::s, ::s].astype(np.float32)
        d = np.stack([np.linalg.norm(sub - c.astype(np.float32), axis=2) for c in pal], axis=2)
        lab, near = d.argmin(axis=2), d.min(axis=2) < 30
        border = np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])
        vals, counts = np.unique(border, return_counts=True)
        if counts.max() > 0.6 * border.size:                 # a plain backdrop, as separate_colours finds it
            cc = cv2.connectedComponents((lab == vals[counts.argmax()]).astype(np.uint8), connectivity=4)[1]
            edge = np.unique(np.concatenate([cc[0], cc[-1], cc[:, 0], cc[:, -1]]))
            bg |= np.isin(cc, edge[edge > 0])
    n = max(1, int((~bg).sum()))
    out = dict(flat=float((flat[::s, ::s] & ~bg).sum()) / n, near=float((near & ~bg).sum()) / n)
    out["complex"] = bool(out["flat"] < PAINT_FLAT_MAX and out["near"] < PAINT_NEAR_MAX)
    return out


def paint_lab(rgb):
    """RGB 0-255 (any shape ending in 3) -> CIE Lab, L 0-100."""
    a = np.asarray(rgb, np.float32).reshape(-1, 1, 3) / 255.0
    return cv2.cvtColor(np.clip(a, 0, 1), cv2.COLOR_RGB2LAB).reshape(np.shape(rgb))


def paint_rgb(lab):
    a = np.asarray(lab, np.float32).reshape(-1, 1, 3)
    return np.clip(cv2.cvtColor(a, cv2.COLOR_LAB2RGB) * 255.0, 0, 255).reshape(np.shape(lab))


def paint_source(path):
    """The artwork as drawn: straight colour and alpha (0-1). Semi-transparent pixels keep their own
    colour instead of being mixed with white (load_image composites on white, which turns soft edges
    and halos into white thread). The plain backdrop of an image without transparency - the border
    colour, where it is connected to the border - gets alpha 0."""
    a = np.asarray(Image.open(path).convert("RGBA")).astype(np.float32)
    rgb, alpha = a[..., :3], a[..., 3] / 255.0
    edge = lambda x: np.concatenate([x[0], x[-1], x[:, 0], x[:, -1]])
    if (edge(alpha) >= 0.5).mean() > 0.6:
        border = edge(rgb)
        bc = np.median(border, axis=0)
        if (np.linalg.norm(border - bc, axis=1) < PAINT_BG_TOL).mean() > 0.6:
            near = ((np.linalg.norm(rgb - bc, axis=2) < PAINT_BG_TOL) & (alpha >= 0.5)).astype(np.uint8)
            cc = cv2.connectedComponents(near, connectivity=4)[1]
            lut = np.zeros(int(cc.max()) + 1, bool)
            lut[np.unique(edge(cc))] = True
            lut[0] = False
            alpha = np.where(lut[cc], 0.0, alpha).astype(np.float32)
    return rgb, alpha


def paint_cover(cols, weight, radius, cap, min_weight):
    """Choose colours that cover a set of weighted Lab colours: start from the heaviest, then keep
    adding the colour furthest from all chosen ones until none is further than `radius` (or `cap`
    is reached), then settle each chosen colour on the weighted mean of the colours it serves.
    Only a colour with at least `min_weight` of its own kind around it (within radius / 2) can be
    chosen, so a small strong colour is kept and a stray one is not. Returns (centres, index per
    input colour)."""
    cols, weight = np.asarray(cols, np.float64), np.asarray(weight, np.float64)
    step, shape = 3.0, (40, 100, 100)                                # bins of 3 Lab units
    q = np.clip(np.round(cols / step).astype(np.int64) + np.array([2, 50, 50]), 0, np.array(shape) - 1)
    uniq, inv = np.unique(np.ravel_multi_index(tuple(q.T), shape), return_inverse=True)
    w = np.bincount(inv, weights=weight)
    c = np.stack([np.bincount(inv, weights=weight * cols[:, i]) for i in range(3)], axis=1) / np.maximum(w, 1e-12)[:, None]
    hist = np.zeros(shape)
    hist.ravel()[uniq] = w
    r = radius / 2.0 / step
    g = np.arange(-int(math.ceil(r)), int(math.ceil(r)) + 1)
    ball = (g[:, None, None] ** 2 + g[None, :, None] ** 2 + g[None, None, :] ** 2) <= r * r + 1e-9
    support = ndi.convolve(hist, ball.astype(np.float64), mode="constant").ravel()[uniq]   # how much of the design has about this colour
    ok = support >= min(min_weight, support.max())
    chosen = [int(np.argmax(np.where(ok, support, -1.0)))]
    d = np.linalg.norm(c - c[chosen[0]], axis=1)
    while len(chosen) < cap:
        dd = np.where(ok, d, 0.0)
        far = np.nonzero(dd >= dd.max() - 1e-9)[0]
        i = int(far[np.argmax(support[far])])
        if dd[i] < radius:
            break
        chosen.append(i)
        d = np.minimum(d, np.linalg.norm(c - c[i], axis=1))
    cen = c[chosen].copy()
    for _ in range(10):
        near = np.linalg.norm(c[:, None, :] - cen[None, :, :], axis=2).argmin(axis=1)
        for k in range(len(cen)):
            m = near == k
            if w[m].sum() > 0:
                cen[k] = (c[m] * w[m][:, None]).sum(axis=0) / w[m].sum()
    near = np.linalg.norm(c[:, None, :] - cen[None, :, :], axis=2).argmin(axis=1)
    return cen, near[inv]


def paint_vote(lab, mask, sigma, size=None):
    """Smooth the boundaries between regions: each label is blurred into a vote (Gaussian, sigma in
    pixels of the result) and every pixel takes the label with the most votes. With `size` (h, w) the
    map is enlarged at the same time. The silhouette is not voted on: `mask` (at the size of the
    result) is kept as drawn, so free-standing fine lines survive."""
    idx = ndi.distance_transform_edt(lab == BG, return_distances=False, return_indices=True)
    full = lab[idx[0], idx[1]]                       # labels carried outwards: the rim is decided by the design alone
    h, w = lab.shape if size is None else size
    best, out = np.full((h, w), -1.0, np.float32), np.full((h, w), BG, np.int32)
    for k in np.unique(full):
        v = (full == k).astype(np.float32)
        if size is not None:
            v = cv2.resize(v, (w, h), interpolation=cv2.INTER_LINEAR)
        if sigma > 0:
            v = cv2.GaussianBlur(v, (0, 0), sigma)
        better = v > best
        out[better] = k
        best[better] = v[better]
    out[~mask] = BG
    return out


def paint_absorb(lab, cols, ppm, min_shade, min_accent, rounds=4, drop_free=False):
    """Merge regions that are too small to be worth stitching into the neighbouring region nearest to
    them in colour, smallest first (a short piece of an outline joins the rest of the outline, not the
    fill beside it). A region under `min_accent` mm2 always goes; one under `min_shade` mm2 goes when
    it is only a shade of that neighbour (Lab distance under PAINT_STRONG_DE) and stays when it stands
    out from all its neighbours. Free-standing pieces (fabric all round) are left as they are, or with
    drop_free removed when under `min_accent` mm2: too small to stitch and nothing to merge them into.
    cols: Lab colour per label. Works in place and returns the map."""
    from skimage.measure import label as cc_label
    px, cross = float(ppm * ppm), ndi.generate_binary_structure(2, 1)
    for _ in range(rounds):
        comp = cc_label(lab, background=BG, connectivity=1)
        area = np.bincount(comp.ravel())
        small = np.nonzero(area < min_shade * px)[0]
        small = small[small > 0]
        if not small.size:
            break
        objs, changed = ndi.find_objects(comp), 0
        for i in small[np.argsort(area[small], kind="stable")]:
            sl = tuple(slice(max(0, s.start - 1), min(n, s.stop + 1)) for s, n in zip(objs[i - 1], lab.shape))
            m = comp[sl] == i
            view = lab[sl]
            k = int(view[m][0])
            nb = view[ndi.binary_dilation(m, cross) & ~m]
            if drop_free and not (nb != BG).any():               # fabric all round
                edge = any(s.start == 0 or s.stop == n for s, n in zip(objs[i - 1], lab.shape))
                if area[i] < min_accent * px and not edge:       # (a piece on the rim of the canvas fixes the size of the design: kept)
                    view[m] = BG
                    changed += 1
                continue
            nb = nb[(nb != BG) & (nb != k)]
            if not nb.size:
                continue
            cand = np.unique(nb)
            j = int(cand[np.argmin(np.linalg.norm(cols[cand] - cols[k], axis=1))])
            if area[i] < min_accent * px or np.linalg.norm(cols[k] - cols[j]) < PAINT_STRONG_DE:
                view[m] = j
                changed += 1
        if not changed:
            break
    return lab


def paint_region_colours(col, reg, n):
    """The colour of every region (labels 1..n in `reg`), measured in the unfiltered artwork.
    First its central colour: the mean of its pixels without the darkest and the lightest PAINT_TRIM
    share. Pixels further than PAINT_MARK from that are marks on the region. If they cover less than
    PAINT_MARK_SHARE of it they are sparse (print speckle, a fine line, a glint) and the region keeps
    its central colour, so they do not tint the fill. If they cover more they are texture (fur,
    hatching) and the region takes the plain mean: the tone the eye sees at arm's length."""
    m = reg > 0
    r, c = reg[m], col[m]
    order = np.lexsort((0.299 * c[:, 0] + 0.587 * c[:, 1] + 0.114 * c[:, 2], r))
    r, c = r[order], c[order]
    cnt = np.bincount(r, minlength=n + 1)
    pos = np.arange(len(r)) - (np.cumsum(cnt) - cnt)[r]            # rank of the pixel inside its region, dark to light
    lo = np.floor(PAINT_TRIM * cnt).astype(np.int64)
    keep = (pos >= lo[r]) & (pos < (cnt - lo)[r])
    mean = lambda sel: np.stack([np.bincount(r[sel], weights=c[sel, i], minlength=n + 1) for i in range(3)], axis=1) \
        / np.maximum(np.bincount(r[sel], minlength=n + 1), 1)[:, None]
    central, plain = mean(keep), mean(np.ones(len(r), bool))
    marks = np.bincount(r, weights=np.linalg.norm(c - central[r], axis=1) > PAINT_MARK, minlength=n + 1) / np.maximum(cnt, 1)
    return np.where((marks < PAINT_MARK_SHARE)[:, None], central, plain)[1:]


def paint_lines(lab, threads):
    """Fine lines, redrawn so that they can be stitched (label map at PPM, changed in place).
    A part of a region narrower than PAINT_LINE_MIN and at least PAINT_MIN_ACCENT mm2 in area is a
    line. At the rim of the design it grows outwards onto the fabric (an outline round a letter, a
    free-standing motion line), inside the design it grows evenly into regions that are at least
    PAINT_LINE_DL lighter (an eye, the line between two petals); darkest thread first, so the darker
    of two lines is the one drawn. Whatever is still narrower than PAINT_LINE_DROP afterwards (a light
    sliver in a darker region, a hair tip) is merged into what surrounds it."""
    disc = lambda px: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (max(3, int(px) | 1),) * 2)
    L = threads[:, 0]
    g = max(1, int(round(PAINT_LINE_MIN * PPM / 4.0)))             # growth per side inside the design
    near_bg = cv2.dilate((lab == BG).astype(np.uint8), disc(2 * PAINT_LINE_MIN * PPM)) > 0     # within PAINT_LINE_MIN of the fabric
    for k in np.argsort(L):
        m = (lab == k).astype(np.uint8)
        if not m.any():
            continue
        thin = ((m > 0) & (cv2.morphologyEx(m, cv2.MORPH_OPEN, disc(PAINT_LINE_MIN * PPM)) == 0)).astype(np.uint8)
        n, cc, stats, _ = cv2.connectedComponentsWithStats(thin, connectivity=8)
        keep = np.zeros(n, bool)
        keep[1:] = stats[1:, cv2.CC_STAT_AREA] >= PAINT_MIN_ACCENT * PPM * PPM          # a line, not the crumb at a corner
        thin = keep[cc]
        if not thin.any():
            continue
        bg = lab == BG
        lighter = ~bg & (L[np.maximum(lab, 0)] >= L[k] + PAINT_LINE_DL)
        out = (cv2.dilate((thin & near_bg).astype(np.uint8), disc(4 * g + 1)) > 0) & bg
        inn = (cv2.dilate((thin & ~near_bg).astype(np.uint8), disc(2 * g + 1)) > 0) & lighter
        lab[out | inn] = k
    sliver = np.zeros(lab.shape, bool)
    for k in range(len(threads)):
        m = (lab == k).astype(np.uint8)
        if m.any():
            sliver |= (m > 0) & (cv2.morphologyEx(m, cv2.MORPH_OPEN, disc(PAINT_LINE_DROP * PPM)) == 0)
    if sliver.any() and not sliver.all():
        idx = ndi.distance_transform_edt(sliver, return_distances=False, return_indices=True)
        lab[...] = lab[idx[0], idx[1]]
    return lab


def flatten_painting(path, width_mm, height_mm, info=None):
    """Stage 1 for complex artwork: image -> (label map at PPM pixels per mm, thread colours as RGB),
    ready for vectorize().
      1. the artwork as drawn (straight colour, real transparency), scaled to PAINT_PPM pixels per mm
         of the ORDERED size, so every step below works in millimetres;
      2. flatten: a median filter of PAINT_GRAIN mm removes texture finer than a thread can show
         and keeps the edges of everything larger;
      3. regions: the flattened picture is cut into regions of one tone (PAINT_TONE_DE), their
         boundaries are smoothed (PAINT_EDGE) and specks are merged into their surroundings;
      4. colours: every region is measured in the UNFILTERED artwork (its mean colour is what the eye
         sees at arm's length) and the regions - not the pixels - are given at most
         PAINT_MAX_THREADS thread colours (paint_cover keeps small strong colours);
      5. neighbouring regions of one thread become one shape; shapes too small to be worth a trim
         are merged into their surroundings (PAINT_MIN_SHADE, PAINT_MIN_ACCENT)."""
    rgb, alpha = paint_source(path)
    ys, xs = np.nonzero(alpha >= 0.5)
    if not ys.size:
        raise SystemExit("The image is empty.")
    x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    bw, bh = x1 - x0, y1 - y0
    if width_mm and height_mm:
        mm = min(width_mm / bw, height_mm / bh)              # mm per source pixel, as vectorize() and read_svg() size it
    else:
        mm = width_mm / bw if width_mm else height_mm / bh
    rgb, alpha = rgb[y0:y1, x0:x1], alpha[y0:y1, x0:x1]
    prem = np.dstack([rgb * alpha[..., None], alpha])        # premultiplied: no colour bleeds out of clear pixels

    def canvas(ppm):
        W, H = max(2, int(round(bw * mm * ppm))), max(2, int(round(bh * mm * ppm)))
        small = cv2.resize(prem, (W, H), interpolation=cv2.INTER_AREA if W < bw else cv2.INTER_LINEAR)
        return small[..., :3] / np.maximum(small[..., 3:], 1e-3), small[..., 3] >= 0.5

    P = PAINT_PPM
    col, mask = canvas(P)
    idx = ndi.distance_transform_edt(~mask, return_distances=False, return_indices=True)
    col = np.clip(col[idx[0], idx[1]], 0, 255)               # outside the design: the nearest colour of the design
    # 2. flatten
    flat = cv2.medianBlur(col.astype(np.uint8), max(3, int(round(PAINT_GRAIN * P)) | 1))
    # 3. regions of one tone
    flab = paint_lab(flat)
    px = flab[mask]
    tones, of_px = paint_cover(px, np.full(len(px), 1.0 / (P * P)), PAINT_TONE_DE, PAINT_TONES, 1.0)
    fine = np.full(mask.shape, BG, np.int32)
    fine[mask] = of_px
    fine = paint_vote(fine, mask, PAINT_EDGE * P)
    fine = paint_absorb(fine, tones, P, PAINT_MIN_ACCENT, PAINT_MIN_ACCENT)
    # 4. colours for the regions, measured in the unfiltered artwork
    from skimage.measure import label as cc_label
    reg = cc_label(fine, background=BG, connectivity=1)
    n = int(reg.max())
    area = np.bincount(reg.ravel(), minlength=n + 1)[1:] / float(P * P)
    mean = paint_region_colours(col, reg, n)
    threads, of_reg = paint_cover(paint_lab(mean), area, PAINT_THREAD_DE, PAINT_MAX_THREADS, PAINT_MIN_THREAD)
    lab = np.where(reg > 0, of_reg[np.maximum(reg, 1) - 1], BG).astype(np.int32)
    # 5. shapes worth stitching
    lab = paint_absorb(lab, threads, P, PAINT_MIN_SHADE, PAINT_MIN_ACCENT)
    col16, mask16 = canvas(PPM)
    out = paint_vote(lab, mask16, 0.1 * PPM, mask16.shape)   # to the working resolution; 0.1 mm rounds the pixel steps
    box = [f(v) for v in np.nonzero(out != BG) for f in (np.min, np.max)]
    out = paint_lines(out, threads)
    out = paint_absorb(out, threads, PPM, PAINT_MIN_ACCENT, PAINT_MIN_ACCENT, rounds=2, drop_free=True)
    info_box = [f(v) for v in np.nonzero(out != BG) for f in (np.min, np.max)]
    if PAINT_LOG is not None:
        PAINT_LOG.update(box_before=box, box_after=info_box)
    used = [k for k in range(len(threads)) if (out == k).any()]
    lut = np.full(len(threads) + 1, BG, np.int32)
    lut[used] = np.arange(len(used))
    out = lut[out]                                           # BG (-1) reads the last entry, which is BG
    pal = np.round(paint_rgb(threads[used])).astype(np.float64)
    if info is not None:
        info.update(threads=len(used), regions=n, tones=len(tones), mm_per_px=float(mm),
                    shapes=int(cc_label(out, background=BG, connectivity=1).max()))
    if PAINT_LOG is not None:
        PAINT_LOG.update(col=col, mask=mask, flat=flat, fine=fine, tones=tones, lab8=lab, threads=threads, out=out, pal=pal)
    return out, pal
