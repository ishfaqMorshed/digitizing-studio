# Colour-separation robustness (package 1b). These are colour-space thresholds measured on images, not
# stitch parameters; nothing here has been sewn. The files named below are in diag/p1b/ (run_all.sh remakes them).
VALLEY_WINDOW = 6        # +/- per channel when counting flat pixels round a colour (plan value; holds a median 100% of one ink's flat pixels in a PNG and 94% at JPEG 75: ink_spread.txt)
VALLEY_MIN_STEP = 18     # per-channel step two peaks need before the valley is tested: 3 x VALLEY_WINDOW, below it the half-way window comes within 3 of a peak; it also leaves grey pairs under merge_dist (17.3 per channel at most) to the old rule
VALLEY_RATIO = 0.10      # two inks when the half-way count is under this share of the smaller peak (plan value; over 183 decisions two-ink cases measure 0.000-0.075 and the nearest other case 0.24: valley_margins.txt)
FRINGE_CORE_SHARE = 0.12 # baseline value, now named: a colour has a solid core when this share of it survives the erosion
FRINGE_SHADE_DIST = 60   # RGB; a core-less colour this close to a larger colour beside it is its shade or halo (plan had 40; halos measure up to 44.1 at quarter-size JPEG, the nearest ink kept beside a larger colour is 75 away: fringe_margins_stress.txt)
FRINGE_MIX_DIST = 30     # RGB; a core-less colour this close to a blend of its solid neighbours is an edge blend (plan value; colours merged by this rule measure 0.7-8.5, kept inks 34.3 and up: fringe_margins_stress.txt)
FRINGE_RING_SHARE = 0.10 # a colour counts as a neighbour from this share of the ring round the core-less colour (plan value)
FRINGE_SOFT_SHARE = 0.25 # with this much of the ring held by other thin bands the colour is part of a soft edge and the old distance rule applies (kept inks measure 0.00, bands merged by this rule 0.28-0.88: fringe_margins_stress.txt)
FRINGE_MIX_PARENTS = 3   # a blend is looked for among at most this many solid neighbours (segment or triangle in RGB; with two the bull keeps a fourth colour: ablation.txt)


def _peak_count(px, colour):
    """How many flat pixels lie within VALLEY_WINDOW per channel of a colour."""
    return int((np.abs(px - colour).max(axis=1) <= VALLEY_WINDOW).sum())


def _valley_ratio(px, a, b):
    """Flat pixels half-way between two colours as a share of the smaller of the two peaks: about 1 or
    more for one ink spread by noise or a gradient, near 0 for two inks with nothing between them."""
    return _peak_count(px, (a + b) / 2) / max(1, min(_peak_count(px, a), _peak_count(px, b)))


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
            step = min(np.abs(p[2] - c).max(), np.abs(p[0] - c).max())   # from the first bin and from the running mean
            if step > VALLEY_MIN_STEP and _valley_ratio(px, p[2], c) < VALLEY_RATIO:
                family = p[3] if family is None else family
                continue                          # a second peak across an empty valley: another ink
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


def merge_fringe_colours(lab, pal, max_dist=110):
    """A colour that only ever appears as a thin band (no solid core anywhere) and has a larger colour
    within max_dist used to be merged into it, always. It still is, unless the colours beside it show
    that it is an ink of its own: it stands among solid colours and is neither a near shade of a
    neighbour nor an edge blend of the solid colours it lies between. That keeps navy lettering beside
    black, or a gold keyline in a design with orange flames, as its own thread."""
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
        if not others:
            continue
        j = min(others, key=lambda i: dist(k, i))   # where the old rule would send it
        if dist(k, j) >= max_dist:
            continue
        # what lies beside it: the ring round the colour, bands merged so far counting as what they became
        m = lab == k
        body = ndi.binary_opening(m)                # pixel-wide specks of the colour do not vote
        ring = np.asarray(remap)[lab[ndi.binary_dilation(body if body.any() else m, iterations=r) & ~m]]
        ring = ring[ring != k]
        share = np.bincount(ring, minlength=len(pal)) / max(1, ring.size)
        shades = [i for i in others if share[i] >= FRINGE_RING_SHARE and dist(k, i) < FRINGE_SHADE_DIST]
        parents = [i for i in sorted(solid, key=lambda i: -share[i])
                   if share[i] > 0 and share[i] >= FRINGE_RING_SHARE * share[solid].sum()][:FRINGE_MIX_PARENTS]
        if shades:                                  # a near shade of a larger colour beside it
            j = min(shades, key=lambda i: dist(k, i))
        elif share[solid].sum() < 1 - FRINGE_SOFT_SHARE:
            pass                                    # among other thin bands: part of a soft edge, merged as before
        elif len(parents) >= 2 and _mix_dist(pal[k], [pal[i] for i in parents]) < FRINGE_MIX_DIST:
            j = min(parents, key=lambda i: dist(k, i))   # an edge blend of the solid colours it lies between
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
