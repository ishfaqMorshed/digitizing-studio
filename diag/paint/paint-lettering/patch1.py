"""Insert the paint path (stage 1) into engines/paint-lettering/digitize.py. Run once."""
from pathlib import Path
f = Path(__file__).resolve().parents[3] / "engines" / "paint-lettering" / "digitize.py"
s = f.read_text()
assert "PAINT PATH" not in s
new = r'''
# ================================================================= PAINT PATH (complex artwork)
# Everything between this line and "END OF PAINT PATH" is new and is only reached when
# paint_detect() says the artwork is complex. Flat logos never enter it.
# --- detector (measured on the test set, diag/paint/paint-lettering/measure.py)
PAINT_FLAT = 0.53         # share of the design's pixels that are flat (3x3 range of 18 or less): flat logos 0.64-0.92, complex artwork 0.16-0.43
PAINT_NEAR = 0.745        # share of the design's pixels within 30 RGB units of the flat palette: flat logos 0.83-0.97, complex artwork 0.51-0.66
# --- stage 1 for complex artwork
ALPHA_SOLID = 0.94        # opacity (0-1) from which a pixel shows its own ink; below it the pixel is a soft edge or a halo and takes the colour of the nearest solid pixel
PAINT_EDGE = 0.5          # mm, a soft pixel further than this from any solid pixel is a faint mark of its own and keeps its own colour
PAINT_BG_TOL = 14.0       # RGB distance to the border colour up to which an opaque picture's surround counts as background (JPEG noise on white is under 10)
PAINT_DESPECKLE = 0.30    # mm, window of the median filter that takes print texture (distress specks) out before colours are read
PAINT_CLUSTERS = 12       # colour clusters looked for: one per needle of a 12-needle machine
PAINT_MERGE = 9.0         # Lab distance under which two clusters are one thread (threads closer than about 10 cannot be told apart once stitched)
PAINT_MODE = 0.45         # mm, radius of the majority filter on the colour map: detail finer than one thread width (0.4 mm) inside a colour is merged into it
PAINT_MIN_SHAPE = 1.0     # mm2, a shape smaller than this cannot be stitched as drawn and is merged into its surroundings


def paint_detect(rgb, alpha):
    """True when the artwork is complex (painterly, textured): few of its pixels are flat AND few lie
    near the palette the flat pixels give. Both must hold, so a small, anti-aliased or JPEG copy of a
    flat logo (flat share down to 0.64, near share down to 0.83) stays on the flat path.
    Returns (is_complex, flat share, near share)."""
    lo = ndi.minimum_filter(rgb, size=(3, 3, 1)).astype(np.int16)
    hi = ndi.maximum_filter(rgb, size=(3, 3, 1)).astype(np.int16)
    flat = (hi - lo).max(axis=2) <= 18
    design = alpha >= 0.5
    pal = detect_palette(rgb, flat)
    if not len(pal) or not design.any():
        return False, 1.0, 1.0
    px = rgb[design].astype(np.float32)
    near = np.min(np.stack([np.linalg.norm(px - c.astype(np.float32), axis=1) for c in pal], axis=1), axis=1) < 30
    border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]]).astype(np.float32)
    if alpha.min() >= 0.5:                           # opaque picture: do not count its plain surround as design
        b = np.median(border, axis=0)
        keep = np.linalg.norm(px - b, axis=1) > PAINT_BG_TOL
        fl, nr = flat[design][keep], near[keep]
    else:
        fl, nr = flat[design], near
    if fl.size == 0:
        return False, 1.0, 1.0
    f, n = float(fl.mean()), float(nr.mean())
    return bool(f < PAINT_FLAT and n < PAINT_NEAR), f, n


def paint_background(rgb, alpha):
    """Background of complex artwork: clear pixels, plus (opaque pictures) the surround in the border
    colour, flooded in from the border."""
    bg = alpha < 0.5
    border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]]).astype(np.float32)
    b = np.median(border, axis=0)
    if (np.linalg.norm(border - b, axis=1) <= PAINT_BG_TOL).mean() > 0.6 and not bg[0].all():
        like = np.linalg.norm(rgb.astype(np.float32) - b, axis=2) <= PAINT_BG_TOL
        cc, _ = ndi.label(like)
        edge = np.unique(np.concatenate([cc[0], cc[-1], cc[:, 0], cc[:, -1]]))
        bg |= np.isin(cc, edge[edge > 0])
    return bg


def paint_palette(lab_px):
    """The simplest palette that works for complex artwork (another prototype owns this problem):
    k-means in Lab over the solid pixels, then clusters closer than PAINT_MERGE joined.
    Returns the cluster centres in Lab, largest first."""
    cv2.setRNGSeed(11)
    step = max(1, len(lab_px) // 150000)
    px = np.ascontiguousarray(lab_px[::step], np.float32)
    k = int(min(PAINT_CLUSTERS, max(2, len(px) // 50)))
    _, idx, cen = cv2.kmeans(px, k, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 40, 0.3), 3, cv2.KMEANS_PP_CENTERS)
    cnt = np.bincount(idx.ravel(), minlength=k).astype(float)
    cen, cnt = [c for c in cen.astype(float)], list(cnt)
    while len(cen) > 2:
        best = None
        for i in range(len(cen)):
            for j in range(i + 1, len(cen)):
                d = float(np.linalg.norm(cen[i] - cen[j]))
                if best is None or d < best[0]:
                    best = (d, i, j)
        if best[0] >= PAINT_MERGE:
            break
        _, i, j = best
        cen[i] = (cen[i] * cnt[i] + cen[j] * cnt[j]) / (cnt[i] + cnt[j])
        cnt[i] += cnt[j]
        del cen[j], cnt[j]
    order = np.argsort(-np.array(cnt))
    return np.array([cen[i] for i in order], np.float32)


def paint_lab(rgb):
    lab = cv2.cvtColor(np.clip(rgb, 0, 255).astype(np.uint8), cv2.COLOR_RGB2LAB).astype(np.float32)
    lab[..., 0] *= 100.0 / 255.0
    lab[..., 1:] -= 128.0
    return lab


def paint_simplify(lab, ncol, design, ppm):
    """The colour map of complex artwork brought down to what thread can show. A majority filter of
    radius PAINT_MODE merges detail finer than a thread into the colour around it (a line between
    two different colours, such as an outline, survives it; a hairline inside one colour does not),
    then shapes under PAINT_MIN_SHAPE are given to their surroundings."""
    r = max(1, int(round(PAINT_MODE * ppm)))
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1)).astype(np.float32)
    best, out = np.zeros(lab.shape, np.float32), lab.copy()
    for k in range(ncol):
        v = cv2.filter2D(((lab == k) & design).astype(np.float32), -1, ker, borderType=cv2.BORDER_CONSTANT)
        take = v > best
        out[take], best[take] = k, v[take]
    out[~design] = BG
    small = np.zeros(lab.shape, bool)
    lim = PAINT_MIN_SHAPE * ppm ** 2
    for k in range(ncol):
        cc, n = ndi.label(out == k)
        if n:
            sizes = np.bincount(cc.ravel())
            sizes[0] = lim
            small |= (sizes < lim)[cc]
    if small.any() and (design & ~small).any():
        idx = ndi.distance_transform_edt(small | ~design, return_distances=False, return_indices=True)
        out = np.where(small, out[idx[0], idx[1]], out)
    out[~design] = BG
    return out


def paint_separate(path, width_mm, height_mm):
    """Stage 1 for complex artwork: (label map, palette in RGB), like separate_colours. The map is at
    the working resolution (PPM per mm) or the source resolution, whichever is coarser, so every
    radius below is a real size in mm.
    Differences from the flat path: pixels are read in their own colour (not laid on white), soft
    pixels never get a colour of their own, the palette is clustered over ALL solid pixels, and the
    map is simplified to what thread can show."""
    im = Image.open(path).convert("RGBA")
    if max(im.size) < 1000:                          # same rule as load_image
        f = 1000 / max(im.size)
        im = im.resize((round(im.width * f), round(im.height * f)), Image.LANCZOS)
    a = np.asarray(im).astype(np.float32)
    rgb, alpha = a[..., :3], a[..., 3] / 255.0
    design = ~paint_background(rgb, alpha)
    ys, xs = np.nonzero(design)
    bw, bh = xs.max() - xs.min() + 1, ys.max() - ys.min() + 1
    mm = min(width_mm / bw, height_mm / bh) if (width_mm and height_mm) else (width_mm / bw if width_mm else height_mm / bh)
    s = min(1.0, PPM * mm)                           # never finer than the working resolution
    if s < 1.0:
        W, H = max(1, int(round(rgb.shape[1] * s))), max(1, int(round(rgb.shape[0] * s)))
        prem = cv2.resize(np.dstack([rgb * alpha[..., None], alpha, design.astype(np.float32)]), (W, H), interpolation=cv2.INTER_AREA)
        alpha = prem[..., 3]
        rgb = prem[..., :3] / np.maximum(alpha[..., None], 1e-3)     # un-premultiplied: no colour bleeds in from clear pixels
        design = prem[..., 4] >= 0.5
    ppm = s / mm                                     # pixels per mm of this map
    k = max(3, int(round(PAINT_DESPECKLE * ppm)) | 1)
    calm = cv2.medianBlur(np.clip(rgb, 0, 255).astype(np.uint8), k)
    solid = design & (alpha >= ALPHA_SOLID)
    if solid.sum() < 0.2 * design.sum():             # a picture that is soft all over: every pixel counts
        solid = design
    L = paint_lab(calm)
    cen = paint_palette(L[solid])
    d = np.stack([((L - c) ** 2).sum(axis=2) for c in cen], axis=2)
    lab = d.argmin(axis=2)
    dist_solid, idx = ndi.distance_transform_edt(~solid, return_indices=True)
    soft = design & ~solid & (dist_solid <= PAINT_EDGE * ppm)
    lab = np.where(soft, lab[idx[0], idx[1]], lab)
    lab = paint_simplify(lab, len(cen), design, ppm)
    used = [k for k in range(len(cen)) if (lab == k).any()]
    lut = np.full(len(cen) + 1, BG)
    lut[used] = np.arange(len(used))
    lab = lut[lab]
    c = cen[used].copy()
    c[:, 0] *= 2.55
    c[:, 1:] += 128.0
    pal = cv2.cvtColor(np.clip(c, 0, 255).astype(np.uint8)[None], cv2.COLOR_LAB2RGB)[0].astype(np.float64)
    return lab, pal

# ================================================================= END OF PAINT PATH


def digitize('''
s = s.replace("\n\ndef digitize(", new, 1)
old = '''        rgb, alpha = load_image(image)
        lab0, pal0 = separate_colours(rgb, alpha)
'''
hook = '''        rgb, alpha = load_image(image)
        paint, flat_share, near_share = paint_detect(rgb, alpha)     # PAINT HOOK 1: complex artwork takes its own stage 1
        if paint:
            lab0, pal0 = paint_separate(image, width_mm, height_mm)
            notes.append("Complex artwork (flat pixels %.0f %%, near the flat palette %.0f %%): colours are clustered over the whole "
                         "picture and detail finer than thread is merged." % (100 * flat_share, 100 * near_share))
        else:
            lab0, pal0 = separate_colours(rgb, alpha)
'''
assert old in s
s = s.replace(old, hook, 1)
old2 = '''    # stage 1: image -> vector master (skipped when the client already sent a vector)
    vector = Path(image)
'''
assert old2 in s
s = s.replace(old2, old2 + "    paint = False                                # PAINT HOOK 0: set by stage 1 when the artwork is complex\n", 1)
f.write_text(s)
print("patched")
