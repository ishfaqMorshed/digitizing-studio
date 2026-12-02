# Colour-separation robustness (package 1b, fix round 1). These are colour-space thresholds measured on images, not
# stitch parameters; nothing here has been sewn. The files named below are in diag/fix-palette/ (run_all.sh remakes them).
VALLEY_WINDOW = 6        # RGB; half-length and radius of each counting window on the line between two colours (plan value; holds a median 100% of one ink's flat pixels in a PNG and 94% at JPEG 75: diag/p1b/ink_spread.txt)
VALLEY_MIN_STEP = 24     # RGB distance two peaks need before the valley is tested: 4 x VALLEY_WINDOW, below it the half-way window overlaps the peak windows (@STEP@: valley_margins.txt)
VALLEY_DARK = 40         # no valley split when every channel of both colours is under this: two blacks are one thread (@DARK@: valley_margins.txt)
VALLEY_RATIO = 0.10      # two inks when the half-way count is under this share of the smaller peak (plan value; @RATIO@: valley_margins.txt)
FRINGE_CORE_SHARE = 0.12 # baseline value, now named: a colour has a solid core when this share of it survives the erosion
FRINGE_SHADE_DIST = 60   # RGB; a core-less colour this close to a larger colour beside it is its shade or halo (plan had 40; @SHADE@: fringe_margins.txt, shade40.txt)
FRINGE_MIX_DIST = 30     # RGB; a core-less colour this close to a blend of its neighbours is an edge blend (plan value; @MIX@: fringe_margins.txt)
FRINGE_RING_SHARE = 0.10 # a colour counts as a neighbour from this share of the ring round the core-less colour (plan value)
FRINGE_MIX_PARENTS = 3   # a blend is looked for among at most this many neighbours (segment or triangle in RGB; with two the bull keeps a fourth colour: diag/p1b/ablation.txt)
FRINGE_SPECK_OPEN = 1    # passes of 3 x 3 opening before the ring is taken: specks of the colour under 3 px wide do not vote (JPEG block noise is a pixel or two wide at any image size; 152 stray pixels had put orange at 14% of a thin gold's ring: diag/p1b/ablation.txt)


def _flat_histogram(px):
    """How many flat pixels have each exact colour, as a 256 x 256 x 256 table. Built once per image, at the
    first valley test, so that a test costs three small sums and not three passes over every flat pixel."""
    return np.bincount((px[:, 0] << 16) | (px[:, 1] << 8) | px[:, 2], minlength=1 << 24).reshape(256, 256, 256)


def _valley_ratio(hist, a, b):
    """Flat pixels half-way between two colours as a share of the smaller of the two peaks: about 1 or
    more for one ink spread by noise or a gradient, near 0 for two inks with nothing between them.
    The three counts are taken on the line from a to b, within VALLEY_WINDOW along it and around it, so a
    difference spread over the channels is measured like one that sits in a single channel."""
    d = float(np.linalg.norm(b - a))
    u = (b - a) / d
    pad = int(np.ceil(VALLEY_WINDOW * 2 ** 0.5))
    lo = np.clip(np.floor(np.minimum(a, b)) - pad, 0, 255).astype(int)
    hi = np.clip(np.ceil(np.maximum(a, b)) + pad, 0, 255).astype(int) + 1
    x, y, z = (np.arange(lo[i], hi[i]).reshape([-1 if j == i else 1 for j in range(3)]) - a[i] for i in range(3))
    along = x * u[0] + y * u[1] + z * u[2]          # 0 at a, d at b
    near = x * x + y * y + z * z - along * along <= VALLEY_WINDOW ** 2
    box = hist[lo[0]:hi[0], lo[1]:hi[1], lo[2]:hi[2]]
    n = [int(box[near & (np.abs(along - t) <= VALLEY_WINDOW)].sum()) for t in (0.0, d / 2, d)]
    return n[1] / max(1, min(n[0], n[2]))


def detect_palette(rgb, flat, max_colors=12, merge_dist=30):
    """Histogram peaks of the flat pixels, merged when closer than merge_dist. Valley test: a bin that
    is a clear step away from an entry and has nothing half-way to it is a second ink (saints gold and
    orange are 30 RGB apart), so it starts an entry of its own instead of being averaged in."""
    px = rgb[flat].astype(np.int64)
    key = (px[:, 0] >> 4) * 256 + (px[:, 1] >> 4) * 16 + (px[:, 2] >> 4)
    uniq, inv, cnt = np.unique(key, return_inverse=True, return_counts=True)
    sums = np.stack([np.bincount(inv, weights=px[:, i]) for i in range(3)], axis=1)
    cents = sums / cnt[:, None]
    min_count = max(40, int(1e-4 * rgb.shape[0] * rgb.shape[1]))
    pal = []                                      # [centroid, count, seed centroid, family]
    hist = []                                     # the exact-colour table, built at the first valley test
    for i in np.argsort(-cnt):
        if cnt[i] < min_count:
            break
        c = cents[i]
        # entries in reach, in the old first-come order; inks split from one another (a family) stand
        # together, nearest first, so a stray bin of gold is offered to gold before orange
        near = sorted((p for p in pal if np.linalg.norm(p[0] - c) < merge_dist),
                      key=lambda p: (p[3], np.linalg.norm(p[0] - c)))
        family = None
        for p in near:
            step = min(np.linalg.norm(p[2] - c), np.linalg.norm(p[0] - c))   # from the first bin and from the running mean
            if step > VALLEY_MIN_STEP and max(p[2].max(), c.max()) >= VALLEY_DARK:
                if not hist:
                    hist.append(_flat_histogram(px))
                if _valley_ratio(hist[0], p[2], c) < VALLEY_RATIO:
                    family = p[3] if family is None else family
                    continue                      # a second peak across an empty valley: another ink
            p[0] = (p[0] * p[1] + c * cnt[i]) / (p[1] + cnt[i])
            p[1] += cnt[i]
            break
        else:
            pal.append([c, cnt[i], c.copy(), len(pal) if family is None else family])
    pal.sort(key=lambda p: -p[1])
    return np.array([p[0] for p in pal[:max_colors]])


def _mix_dist(c, pts):
    """Distance from colour c to the nearest blend of two or three colours (segment or triangle in RGB)."""
    c = np.asarray(c, float)
    pts = [np.asarray(p, float) for p in pts]

    def seg(a, b):
        ab = b - a
        t = float(np.clip(np.dot(c - a, ab) / max(float(np.dot(ab, ab)), 1e-9), 0.0, 1.0))
        return float(np.linalg.norm(c - (a + t * ab)))

    best = min(seg(a, b) for i, a in enumerate(pts) for b in pts[i + 1:])
    if len(pts) == 3:
        a, b, d = pts
        n = np.cross(b - a, d - a)
        if np.linalg.norm(n) > 1e-6:
            n = n / np.linalg.norm(n)
            q = c - np.dot(c - a, n) * n
            w = np.linalg.lstsq(np.stack([b - a, d - a], axis=1), q - a, rcond=None)[0]
            if w[0] >= 0 and w[1] >= 0 and w[0] + w[1] <= 1:
                best = min(best, abs(float(np.dot(c - a, n))))
    return best


def _diluted(c, ink, field):
    """Is colour c a thin feature of `ink` that never reached full colour: on the blend from the ink to the
    solid colour the feature lies on, within FRINGE_MIX_DIST of it, and that far or more from both ends?"""
    c, a, b = (np.asarray(v, float) for v in (c, ink, field))
    ab = b - a
    n = float(np.linalg.norm(ab))
    if n <= 2 * FRINGE_MIX_DIST:
        return False
    t = float(np.dot(c - a, ab)) / n                # how far along the blend, in RGB units from the ink
    return FRINGE_MIX_DIST < t < n - FRINGE_MIX_DIST and float(np.linalg.norm(c - a - t * ab / n)) < FRINGE_MIX_DIST


def merge_fringe_colours(lab, pal, max_dist=110):
    """A colour that only ever appears as a thin band (no solid core anywhere) and has a larger colour
    within max_dist used to be merged into it, always. It is now merged only when the colours beside it
    explain it as an artefact: a near shade of a larger neighbour, a blend of the colours it lies
    between, or a thin line of a larger colour softened into the solid colour it lies on. Otherwise it
    is an ink of its own: navy lettering beside black, a gold keyline in a design with orange flames,
    lettering with an outline (two thin inks side by side)."""
    r = max(2, int(round(0.008 * max(lab.shape))))
    count = [(lab == k).sum() for k in range(len(pal))]
    core = [bool(count[k]) and ndi.binary_erosion(lab == k, iterations=r).sum() > FRINGE_CORE_SHARE * count[k]
            for k in range(len(pal))]
    dist = lambda a, b: float(np.linalg.norm(pal[a] - pal[b]))
    solid = [i for i in range(len(pal)) if core[i]]
    remap = list(range(len(pal)))
    for k in sorted(range(len(pal)), key=lambda i: count[i]):
        if count[k] == 0 or core[k]:
            continue
        others = [j for j in range(len(pal)) if j != k and remap[j] == j and count[j] > count[k]]
        reach = [i for i in others if dist(k, i) < max_dist]   # where the old rule could send it
        if not reach:
            continue
        # what lies beside it: the ring round the colour, bands merged so far counting as what they became
        m = lab == k
        body = ndi.binary_opening(m, iterations=FRINGE_SPECK_OPEN)   # specks of the colour do not vote
        ring = np.asarray(remap)[lab[ndi.binary_dilation(body if body.any() else m, iterations=r) & ~m]]
        ring = ring[ring != k]
        share = np.bincount(ring, minlength=len(pal)) / max(1, ring.size)
        beside = [int(i) for i in np.argsort(-share) if share[i] >= FRINGE_RING_SHARE]   # largest share first
        shades = [i for i in beside if i in others and dist(k, i) < FRINGE_SHADE_DIST]
        parents = [i for i in sorted(solid, key=lambda i: -share[i])
                   if share[i] > 0 and share[i] >= FRINGE_RING_SHARE * share[solid].sum()][:FRINGE_MIX_PARENTS]
        top = beside[:FRINGE_MIX_PARENTS]
        bands = [i for i in top if i in others]
        thinned = [i for i in reach if any(_diluted(pal[k], pal[i], pal[f]) for f in parents if f != i)]
        if shades:                                  # a near shade of a larger colour beside it
            j = min(shades, key=lambda i: dist(k, i))
        elif len(parents) >= 2 and _mix_dist(pal[k], [pal[i] for i in parents]) < FRINGE_MIX_DIST:
            j = min(parents, key=lambda i: dist(k, i))   # an edge blend of the solid colours it lies between
        elif bands and len(top) >= 2 and _mix_dist(pal[k], [pal[i] for i in top]) < FRINGE_MIX_DIST:
            j = min(bands, key=lambda i: dist(k, i))     # a band inside a soft edge: a blend of the bands either side
        elif thinned:                               # a thin line of a larger colour, softened by what it lies on
            j = min(thinned, key=lambda i: dist(k, i))
        else:
            continue                                # an ink of its own
        remap = [j if x == k else x for x in remap] # k and whatever was merged into k now count as j
    for k in range(len(pal)):                       # a shade merged into a shade that was itself merged
        while remap[remap[k]] != remap[k]:
            remap[k] = remap[remap[k]]
    keep = [k for k in range(len(pal)) if remap[k] == k and count[k] > 0]
    index = {k: i for i, k in enumerate(keep)}
    lut = np.array([index[remap[k]] if remap[k] in index else 0 for k in range(len(pal))])
    return lut[lab], pal[keep]
