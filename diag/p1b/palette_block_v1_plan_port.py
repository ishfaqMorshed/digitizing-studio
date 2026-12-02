# Colour-separation robustness (package 1b). Nothing here has been sewn: the numbers are colour-space
# thresholds measured on images (diag/p1b/), not stitch parameters.
VALLEY_MIN_DIST = 15    # RGB; a bin nearer than this to an entry's first (seed) bin is the same ink: 16-wide bins put one flat colour's two halves up to this far apart
VALLEY_WINDOW = 6       # +/- per channel when counting pixels round a colour; plan value, about the spread of one ink at JPEG quality 75 (diag/p1b/synth_report.txt)
VALLEY_RATIO = 0.10     # two peaks are two inks when the count half-way between them is under this share of the smaller peak (plan value; margins in diag/p1b/valley_margins.txt)
FRINGE_SHADE_DIST = 40  # RGB; a core-less colour this close to a larger one is its shade (plan value; bull's soft shades are 31-37 from their parent)
FRINGE_MIX_DIST = 30    # RGB; a core-less colour this close to a blend of its solid neighbours is an edge mix (plan value; same size as the palette merge distance)
FRINGE_MIX_SHARE = 0.10 # a solid neighbour counts as a blend parent from this share of the ring round the colour (plan value)
FRINGE_MIX_PARENTS = 3  # a blend is looked for among at most this many parents (segment or triangle in RGB)


def _peak_count(px, colour):
    """How many flat pixels lie within VALLEY_WINDOW per channel of a colour."""
    return int((np.abs(px - colour).max(axis=1) <= VALLEY_WINDOW).sum())


def _valley_ratio(px, a, b):
    """Pixel count half-way between two colours as a share of the smaller of the two peaks.
    Near 1 for one ink spread by noise, near 0 for two inks with nothing between them."""
    return _peak_count(px, (a + b) / 2) / max(1, min(_peak_count(px, a), _peak_count(px, b)))


def detect_palette(rgb, flat, max_colors=12, merge_dist=30):
    px = rgb[flat].astype(np.int64)
    key = (px[:, 0] >> 4) * 256 + (px[:, 1] >> 4) * 16 + (px[:, 2] >> 4)
    uniq, inv, cnt = np.unique(key, return_inverse=True, return_counts=True)
    sums = np.stack([np.bincount(inv, weights=px[:, i]) for i in range(3)], axis=1)
    cents = sums / cnt[:, None]
    min_count = max(40, int(1e-4 * rgb.shape[0] * rgb.shape[1]))
    pal = []                                      # [centroid, count, seed centroid]
    for i in np.argsort(-cnt):
        if cnt[i] < min_count:
            break
        c = cents[i]
        for p in pal:
            if np.linalg.norm(p[0] - c) < merge_dist:
                # a second peak with an empty valley between it and the first is another ink, not a shade
                if np.linalg.norm(p[2] - c) >= VALLEY_MIN_DIST and _valley_ratio(px, p[2], c) < VALLEY_RATIO:
                    continue
                p[0] = (p[0] * p[1] + c * cnt[i]) / (p[1] + cnt[i])
                p[1] += cnt[i]
                break
        else:
            pal.append([c, cnt[i], c.copy()])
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
    """A colour that only ever appears as a thin band (no solid core anywhere) is merged when it is a
    shade of a larger colour or an edge blend of the solid colours it lies between. Any other thin
    colour (navy lettering beside black, a gold keyline) is an ink of its own and is kept."""
    r = max(2, int(round(0.008 * max(lab.shape))))
    count = [(lab == k).sum() for k in range(len(pal))]
    remap = list(range(len(pal)))
    solid = None
    for k in sorted(range(len(pal)), key=lambda i: count[i]):
        if count[k] == 0 or ndi.binary_erosion(lab == k, iterations=r).sum() > 0.12 * count[k]:
            continue
        others = [j for j in range(len(pal)) if j != k and remap[j] == j and count[j] > count[k]]
        if others:
            j = min(others, key=lambda i: np.linalg.norm(pal[k] - pal[i]))
            d = np.linalg.norm(pal[k] - pal[j])
            if d < FRINGE_SHADE_DIST:
                remap[k] = j
            elif d < max_dist:
                m = lab == k
                if solid is None:                   # colours that have a solid core somewhere
                    solid = [i for i in range(len(pal)) if count[i] and
                             ndi.binary_erosion(lab == i, iterations=r).sum() > 0.12 * count[i]]
                nb = lab[ndi.binary_dilation(m, iterations=r) & ~m]
                nb = nb[np.isin(nb, solid)]         # look through other fringe bands to the solid colours
                vals, cnts = np.unique(nb, return_counts=True)
                near = [int(v) for v, n in sorted(zip(vals, cnts), key=lambda t: -t[1])
                        if n >= FRINGE_MIX_SHARE * cnts.sum()][:FRINGE_MIX_PARENTS]
                if len(near) >= 2 and _mix_dist(pal[k], [pal[i] for i in near]) < FRINGE_MIX_DIST:
                    remap[k] = j
    for k in range(len(pal)):                       # a shade merged into a shade that was itself merged
        while remap[remap[k]] != remap[k]:
            remap[k] = remap[remap[k]]
    keep = [k for k in range(len(pal)) if remap[k] == k and count[k] > 0]
    index = {k: i for i, k in enumerate(keep)}
    lut = np.array([index[remap[k]] if remap[k] in index else 0 for k in range(len(pal))])
    return lut[lab], pal[keep]
