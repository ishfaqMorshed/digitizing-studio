"""Make an engine variant from the baseline by applying named patches.
    variant_engine.py <dest engine dir> patch1 patch2 ..."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
src = (ROOT / "engines/baseline/digitize.py").read_text()
P = {}

# --- no_tails: clean_tails does nothing
P["no_tails"] = [("    lab = clean_tails(lab, len(pal))\n", "    pass  # clean_tails disabled (experiment)\n")]

# --- no_hairdrop: keep every line piece however thin
P["no_hairdrop"] = [('if not (x["stroke"] and x["med"] < (0.5 if x["length"] >= 20 else 0.32)))', 'if True)')]

# --- vtracer option variants
P["polygon"] = [('mode="spline"', 'mode="polygon"')]
P["splice20"] = [('splice_threshold=45', 'splice_threshold=20')]
P["splice10"] = [('splice_threshold=45', 'splice_threshold=10')]

# --- pal20: palette merge distance 30 -> 20 (gold and orange of saints are 30.03 apart)
P["pal20"] = [("def detect_palette(rgb, flat, max_colors=12, merge_dist=30):",
               "def detect_palette(rgb, flat, max_colors=12, merge_dist=20):")]

# --- verify: trace each layer, measure how far the fitted curve strays from the mask, refit tighter when it strays
OLD_TRACE = '''        Image.fromarray(np.where(layer, 0, 255).astype(np.uint8)).save(tmp + ".png")
        vtracer.convert_image_to_svg_py(tmp + ".png", tmp + ".svg", colormode="binary", mode="spline", filter_speckle=4,
                                        corner_threshold=60, length_threshold=4.0, max_iterations=10,
                                        splice_threshold=45, path_precision=3)
        fill = 'fill="#%02x%02x%02x"' % tuple(int(round(v)) for v in pal[k])
        elements += [e.replace('fill="#000000"', fill) for e in re.findall(r"<path[^>]*/>", Path(tmp + ".svg").read_text())]
'''
NEW_TRACE = '''        Image.fromarray(np.where(layer, 0, 255).astype(np.uint8)).save(tmp + ".png")
        best = None
        for opts in (dict(mode="spline", splice_threshold=45), dict(mode="spline", splice_threshold=20),
                     dict(mode="spline", splice_threshold=10), dict(mode="polygon", splice_threshold=45)):
            vtracer.convert_image_to_svg_py(tmp + ".png", tmp + ".svg", colormode="binary", filter_speckle=4,
                                            corner_threshold=60, length_threshold=4.0, max_iterations=10,
                                            path_precision=3, **opts)
            paths = re.findall(r"<path[^>]*/>", Path(tmp + ".svg").read_text())
            dev = trace_deviation(paths, layer)
            if best is None or dev < best[0]:
                best = (dev, paths, opts)
            if dev <= TRACE_TOL:                     # the fitted outline stays within TRACE_TOL source pixels of the mask
                break
        TRACE_LOG.append((tuple(int(round(v)) for v in pal[k]), best[2], round(best[0], 2)))
        fill = 'fill="#%02x%02x%02x"' % tuple(int(round(v)) for v in pal[k])
        elements += [e.replace('fill="#000000"', fill) for e in best[1]]
'''
NEW_HELPER = '''TRACE_LOG = []
TRACE_TOL = 2.0


def trace_deviation(paths, layer):
    """Largest distance (source pixels) by which traced outlines stray from the mask they were traced from."""
    import re
    from svgelements import Path as SvgPath, Move, Line, Close
    out = np.zeros(layer.shape, np.uint8)
    for el in paths:
        d = re.search(r' d="([^"]*)"', el).group(1)
        t = re.search(r'translate\\(([-0-9.]+),([-0-9.]+)\\)', el)
        tx, ty = (float(t.group(1)), float(t.group(2))) if t else (0.0, 0.0)
        rings = []
        for sub in SvgPath(d).as_subpaths():
            pts = []
            for seg in sub:
                if isinstance(seg, Move):
                    continue
                if not pts and seg.start is not None:
                    pts.append((seg.start.x, seg.start.y))
                if isinstance(seg, (Line, Close)):
                    pts.append((seg.end.x, seg.end.y))
                else:
                    pts.extend(map(tuple, seg.npoint(np.linspace(0, 1, 9)[1:])))
            if len(pts) >= 3:
                rings.append(np.round((np.array(pts, float) + [tx, ty] - 0.5) * 16).astype(np.int32))
        if rings:
            one = np.zeros(layer.shape, np.uint8)
            cv2.fillPoly(one, rings, 1, shift=4)      # one element = an outer ring and its holes (even-odd)
            out |= one
    diff = (out > 0) != layer
    if not diff.any():
        return 0.0
    e = np.zeros(layer.shape, bool)
    e[:, 1:] |= layer[:, 1:] != layer[:, :-1]
    e[1:] |= layer[1:] != layer[:-1]
    return float(ndi.distance_transform_edt(~e)[diff].max())


def vectorize(lab, pal, path, width_mm=None, height_mm=None):'''
P["verify"] = [(OLD_TRACE, NEW_TRACE),
               ("def vectorize(lab, pal, path, width_mm=None, height_mm=None):", NEW_HELPER)]

# --- blendtails: clean_tails only removes a tail whose colour could be a mix of its two neighbours
OLD_TAIL = '''            if nb.size and (np.unique(nb, return_counts=True)[1] >= 0.2 * nb.size).sum() >= 2:
                drop[sl] |= piece'''
NEW_TAIL = '''            vals, cnts = np.unique(nb, return_counts=True)
            if nb.size and (cnts >= 0.2 * nb.size).sum() >= 2:
                two = [int(v) for v in vals[np.argsort(-cnts)[:2]]]
                if pal is not None and min(two) >= 0 and not could_be_mix(pal[k], pal[two[0]], pal[two[1]]):
                    continue                        # a real ink between two others (a keyline), not an edge artefact
                drop[sl] |= piece'''
MIX_HELPER = '''def could_be_mix(c, a, b, tol=45.0):
    """True if colour c lies near the straight line between colours a and b: an anti-aliasing or
    compression mix of the two, not an ink of its own."""
    c, a, b = (np.asarray(v, float) for v in (c, a, b))
    ab = b - a
    t = float(np.clip(np.dot(c - a, ab) / max(float(np.dot(ab, ab)), 1e-9), 0.0, 1.0))
    return float(np.linalg.norm(c - (a + t * ab))) < tol


def clean_tails(lab, ncol, pal=None):'''
P["blendtails"] = [("    lab = clean_tails(lab, len(pal))\n", "    lab = clean_tails(lab, len(pal), pal)\n"),
                   ("def clean_tails(lab, ncol):", MIX_HELPER),
                   (OLD_TAIL, NEW_TAIL)]

# --- valley: two strong histogram peaks with an empty valley between them are two inks, however close in RGB
OLD_PAL = """        c = cents[i]
        for p in pal:
            if np.linalg.norm(p[0] - c) < merge_dist:
                p[0] = (p[0] * p[1] + c * cnt[i]) / (p[1] + cnt[i])
                p[1] += cnt[i]
                break
        else:
            pal.append([c, cnt[i]])
"""
NEW_PAL = """        c = cents[i]
        for p in pal:
            if np.linalg.norm(p[0] - c) < merge_dist:
                seed = p[2]
                if np.linalg.norm(seed - c) >= 15:
                    # a second peak with an empty valley between it and the first is another ink, not a shade
                    dens = lambda q: int((np.abs(px - q).max(axis=1) <= 6).sum())
                    if dens((seed + c) / 2) < 0.1 * min(dens(seed), dens(c)):
                        continue
                p[0] = (p[0] * p[1] + c * cnt[i]) / (p[1] + cnt[i])
                p[1] += cnt[i]
                break
        else:
            pal.append([c, cnt[i], c.copy()])
"""
P["valley"] = [(OLD_PAL, NEW_PAL)]

# --- exactfill: read_svg paints a pixel only where the shape covers at least half of it
OLD_FILL = """            cv2.fillPoly(lab, [to_px(r) for r in rings if len(r) >= 3], index(fill), shift=4)
"""
NEW_FILL = """            fill_exact(lab, [to_px(r) for r in rings if len(r) >= 3], index(fill))
"""
FILL_HELPER = """def fill_exact(lab, rings, value, ss=4):
    \"\"\"Paint a shape where it covers at least half of a pixel. cv2.fillPoly on its own also paints every
    pixel the outline touches, which fattens each shape by half a pixel all round.\"\"\"
    if not rings:
        return
    allp = np.vstack(rings) / 16.0
    x0, y0 = (np.floor(allp.min(axis=0)).astype(int) - 1)
    x1, y1 = (np.ceil(allp.max(axis=0)).astype(int) + 2)
    x0, y0, x1, y1 = max(int(x0), 0), max(int(y0), 0), min(int(x1), lab.shape[1]), min(int(y1), lab.shape[0])
    if x1 <= x0 or y1 <= y0:
        return
    m = np.zeros(((y1 - y0) * ss, (x1 - x0) * ss), np.uint8)
    cv2.fillPoly(m, [np.round(((r / 16.0 - [x0, y0] + 0.5) * ss - 0.5) * 16).astype(np.int32) for r in rings], 1, shift=4)
    cov = cv2.resize(m.astype(np.float32), (x1 - x0, y1 - y0), interpolation=cv2.INTER_AREA)
    lab[y0:y1, x0:x1][cov >= 0.5] = value


def read_svg(path, width_mm, height_mm, warnings):"""
P["exactfill"] = [(OLD_FILL, NEW_FILL), ("def read_svg(path, width_mm, height_mm, warnings):", FILL_HELPER)]

# --- upsample: trace every layer from a 3x smooth-upsampled mask (vtracer walks the OUTER corners of the pixel
#     staircase, so its outline sits about 0.3 px outside the true edge; at 3x that is 0.1 source px)
OLD_UP1 = """        Image.fromarray(np.where(layer, 0, 255).astype(np.uint8)).save(tmp + ".png")
        vtracer.convert_image_to_svg_py(tmp + ".png", tmp + ".svg", colormode="binary", mode="spline", filter_speckle=4,
                                        corner_threshold=60, length_threshold=4.0, max_iterations=10,
                                        splice_threshold=45, path_precision=3)
"""
NEW_UP1 = """        big = cv2.resize(layer.astype(np.float32), None, fx=UP, fy=UP, interpolation=cv2.INTER_LINEAR) >= 0.5
        Image.fromarray(np.where(big, 0, 255).astype(np.uint8)).save(tmp + ".png")
        vtracer.convert_image_to_svg_py(tmp + ".png", tmp + ".svg", colormode="binary", mode="spline", filter_speckle=4 * UP,
                                        corner_threshold=60, length_threshold=4.0 * UP, max_iterations=10,
                                        splice_threshold=20, path_precision=3)
"""
OLD_UP2 = """            'width="%.3fmm" height="%.3fmm" viewBox="0 0 %d %d">' % (w * mm, h * mm, w, h))"""
NEW_UP2 = """            'width="%.3fmm" height="%.3fmm" viewBox="0 0 %d %d">' % (w * mm, h * mm, w * UP, h * UP))"""
P["upsample"] = [(OLD_UP1, NEW_UP1), (OLD_UP2, NEW_UP2),
                 ("def vectorize(lab, pal, path, width_mm=None, height_mm=None):", "UP = 3\n\n\ndef vectorize(lab, pal, path, width_mm=None, height_mm=None):")]

# --- fringemix: a core-less colour is merged only when it is a shade of a bigger colour (within 40) or a mix of the
#     two colours it lies between; a thin ink of its own (navy lettering beside black) is kept
OLD_FR = """        others = [j for j in range(len(pal)) if j != k and remap[j] == j and count[j] > count[k]]
        if others:
            j = min(others, key=lambda i: np.linalg.norm(pal[k] - pal[i]))
            if np.linalg.norm(pal[k] - pal[j]) < max_dist:
                remap[k] = j
"""
NEW_FR = """        others = [j for j in range(len(pal)) if j != k and remap[j] == j and count[j] > count[k]]
        if others:
            j = min(others, key=lambda i: np.linalg.norm(pal[k] - pal[i]))
            d = np.linalg.norm(pal[k] - pal[j])
            if d < 40:                                   # a shade of a bigger colour
                remap[k] = j
            elif d < max_dist:
                m = lab == k
                if solid is None:                        # colours that have a solid core somewhere
                    solid = [i for i in range(len(pal)) if count[i] and
                             ndi.binary_erosion(lab == i, iterations=r).sum() > 0.12 * count[i]]
                nb = lab[ndi.binary_dilation(m, iterations=r) & ~m]
                nb = nb[np.isin(nb, solid)]              # look through other fringe bands to the solid colours
                vals, cnts = np.unique(nb, return_counts=True)
                near = [int(v) for v, c in sorted(zip(vals, cnts), key=lambda t: -t[1]) if c >= 0.10 * cnts.sum()][:3]
                if len(near) >= 2 and _mix_dist(pal[k], [pal[i] for i in near]) < 30:
                    remap[k] = j                         # an edge mix of the colours it lies between
"""
MIX2 = """def _mix_dist(c, pts):
    # distance from colour c to the nearest mixture of two or three colours (segment or triangle in RGB)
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


def merge_fringe_colours(lab, pal, max_dist=110):"""
P["fringemix"] = [(OLD_FR, NEW_FR), ("def merge_fringe_colours(lab, pal, max_dist=110):", MIX2),
                  ("    remap = list(range(len(pal)))\n    for k in sorted(range(len(pal)), key=lambda i: count[i]):",
                   "    remap = list(range(len(pal)))\n    solid = None\n    for k in sorted(range(len(pal)), key=lambda i: count[i]):")]

# --- safeblocks: a block that clean_block shrinks to one point must not reach build_pattern (IndexError on b[1])
P["safeblocks"] = [("        sequence.append((pal[ci], name, [clean_block(b) for b in blocks]))",
                    "        blocks = [c for c in (clean_block(b) for b in blocks) if len(c) > 1]\n        if not blocks:\n            continue\n        sequence.append((pal[ci], name, blocks))")]


def build(dest, names):
    s = src
    for n in names:
        for a, b in P[n]:
            assert a in s, (n, a[:60])
            s = s.replace(a, b)
    d = ROOT / dest
    d.mkdir(parents=True, exist_ok=True)
    (d / "digitize.py").write_text(s)


if __name__ == "__main__":
    build(sys.argv[1], sys.argv[2:])
    print("built", sys.argv[1], sys.argv[2:])
