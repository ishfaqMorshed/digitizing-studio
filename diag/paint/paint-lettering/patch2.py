"""Second patch: sliver rule in stage 1, merge distance 12, no base flood for complex artwork."""
from pathlib import Path
f = Path(__file__).resolve().parents[3] / "engines" / "paint-lettering" / "digitize.py"
s = f.read_text()

def rep(old, new, count=1):
    global s
    assert s.count(old) >= 1, old[:60]
    s = s.replace(old, new, count)

rep("PAINT_MERGE = 9.0         # Lab distance under which two clusters are one thread (threads closer than about 10 cannot be told apart once stitched)",
    "PAINT_MERGE = 12.0        # Lab distance under which two clusters are one thread (measured here: black and the darkest brown are 11.4 apart and read as one thread; the fur's browns are 14.5 or more apart)")
rep("PAINT_MIN_SHAPE = 1.0     # mm2, a shape smaller than this cannot be stitched as drawn and is merged into its surroundings\n",
    "PAINT_MIN_SHAPE = 1.0     # mm2, a shape smaller than this cannot be stitched as drawn and is merged into its surroundings\n"
    "PAINT_MIN_WIDTH = 0.9     # mm, a shape whose widest point is narrower than this cannot be a satin column (two threads side by side): it is merged, unless it is a line\n"
    "PAINT_LINE_LEN = 8.0      # mm, a narrow shape at least this long is a line (an outline, a whisker) and is kept for line work\n")
rep('''    out[~design] = BG
    return out


def paint_separate(''', '''    out[~design] = BG
    return out


def paint_merge_slivers(lab, cen, ppm):
    """A narrow shape (widest point under PAINT_MIN_WIDTH) that is not a line (shorter than
    PAINT_LINE_LEN) and lies against other colours is a highlight, a hair or a print mark: it goes
    to the neighbouring colour nearest to its own. A narrow mark standing alone on the fabric stays."""
    edge = np.zeros(lab.shape, bool)
    dx, dy = lab[:, 1:] != lab[:, :-1], lab[1:] != lab[:-1]
    edge[:, 1:] |= dx
    edge[:, :-1] |= dx
    edge[1:] |= dy
    edge[:-1] |= dy
    dt = ndi.distance_transform_edt(~edge)
    out = lab.copy()
    for k in range(len(cen)):
        cc, n = ndi.label(lab == k)
        if not n:
            continue
        idx = np.arange(1, n + 1)
        wide = 2.0 * (np.asarray(ndi.maximum(dt, cc, idx)) + 1.0) / ppm          # widest point of each shape, mm
        area = np.bincount(cc.ravel(), minlength=n + 1)[1:] / ppm ** 2
        narrow = np.flatnonzero((wide < PAINT_MIN_WIDTH) & (area / np.maximum(wide, 1e-6) < PAINT_LINE_LEN))
        if not narrow.size:
            continue
        objs = ndi.find_objects(cc)
        for i in narrow:
            sl = tuple(slice(max(0, a.start - 1), a.stop + 1) for a in objs[i])
            m = cc[sl] == i + 1
            ring = ndi.binary_dilation(m, structure=np.ones((3, 3))) & ~m
            nb = lab[sl][ring]
            nb = nb[(nb != BG) & (nb != k)]
            if not nb.size:
                continue
            vals, cnts = np.unique(nb, return_counts=True)
            vals = vals[cnts >= 0.2 * cnts.max()]                                    # a neighbour it really lies against
            j = int(vals[np.argmin(np.linalg.norm(cen[vals] - cen[k], axis=1))])
            out[sl][m] = j
    return out


def paint_separate(''')
rep('''    lab = paint_simplify(lab, len(cen), design, ppm)
''', '''    lab = paint_simplify(lab, len(cen), design, ppm)
    lab = paint_merge_slivers(lab, cen, ppm)
''')
# --- no base flood for complex artwork (cause b)
rep('''        base_c = top if (base_fill and not outline[top] and lum(pal[top]) > 40''',
    '''        base_c = top if (base_fill and not paint and not outline[top] and lum(pal[top]) > 40     # PAINT HOOK 2a: no base layer for complex artwork''')
rep('''            if total[top[0]] >= 0.40 * design.sum() / PPM ** 2 and lum(pal[top[0]]) > 40:
                solids.remove(top)''', '''            if not paint and total[top[0]] >= 0.40 * design.sum() / PPM ** 2 and lum(pal[top[0]]) > 40:    # PAINT HOOK 2b
                solids.remove(top)''')
rep('''    if (base_fill and len(passes) > 1 and not outline[base] and lum(pal[base]) > 40
            and total[base] >= 0.40 * design.sum() / PPM ** 2):''', '''    if (base_fill and not paint and len(passes) > 1 and not outline[base] and lum(pal[base]) > 40    # PAINT HOOK 2c
            and total[base] >= 0.40 * design.sum() / PPM ** 2):''')
f.write_text(s)
print("patched 2")
