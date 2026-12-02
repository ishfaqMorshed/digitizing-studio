#!/usr/bin/env python3
"""Build diag/h2h/bseq/digitize_x.py: a scratch COPY of Studio's digitize.py with four switchable changes taken from
Digitizer's rules, to test what they do to trims. The engine itself is not touched. Switches (environment variable
BSEQ, letters in any order; empty = the engine unchanged):

  T  tour    every separate piece of a shape (and of the base layer) is its own unit for the nearest-neighbour
             order, instead of being sewn in the order the outline tracer happens to find them
  J  join    a move of 2.0 mm or less between two blocks is sewn as an ordinary stitch (Digitizer's TRIM_OVER)
  S  specks  shapes under 0.8 mm2 are not stitched (Digitizer's MIN_AREA_MM2; Studio's floor is 0.25 mm2)
  A  absorb  busy artwork (300 or more islands under 2 mm2): each island is merged into the colour round it
             before stitching (Digitizer's prep.absorb_islands)
  O  2-opt   after the nearest-neighbour order, undo crossings (2-opt on the units; a unit keeps its direction)
"""
from pathlib import Path

HERE = Path(__file__).resolve().parent
src = (HERE.parents[2] / "digitize.py").read_text()


def rep(old, new, count=1):
    global src
    assert src.count(old) == count, (src.count(old), old[:60])
    src = src.replace(old, new)


rep('DECISIONS = []            # decision log of the last digitize() call (also written to the worksheet)',
    'DECISIONS = []            # decision log of the last digitize() call (also written to the worksheet)\n'
    'import os as _os\nBSEQ = _os.environ.get("BSEQ", "")          # scratch switches, see diag/h2h/bseq/make_digitize_x.py\n'
    'MIN_SHAPE = 0.8 if "S" in BSEQ else 0.25\n')

# S: the speck floor (three places use the literal 0.25 mm2 as the smallest shape)
rep("        area = m.sum() / PPM ** 2\n        if area < 0.25:\n            continue\n",
    "        area = m.sum() / PPM ** 2\n        if area < MIN_SHAPE:\n            continue\n")
rep('        if part and part["area"] >= 0.25:\n', '        if part and part["area"] >= MIN_SHAPE:\n')

# T: one unit per separate piece
rep("""            for poly in mask_to_polys(grown, off):
                if poly.area < 0.25:
                    continue
                b = blob_satin(poly, fab) if c["area"] < 120 else None
                blocks.extend(b or tatami(poly, angle, fab))
        blocks = [b for b in blocks if len(b) > 1]
        if blocks:
            items.append(blocks)
    return items
""", """            parts = []
            for poly in mask_to_polys(grown, off):
                if poly.area < 0.25:
                    continue
                b = blob_satin(poly, fab) if c["area"] < 120 else None
                got = [x for x in (b or tatami(poly, angle, fab)) if len(x) > 1]
                blocks.extend(got)
                if got:
                    parts.append(got)
            if "T" in BSEQ and len(parts) > 1:
                items.extend(parts)
                continue
        blocks = [b for b in blocks if len(b) > 1]
        if blocks:
            items.append(blocks)
    return items
""")

# J: plain join up to 2 mm
rep("""    def route(self, a, b):
        if dist(a, b) < 0.3:
            return [b]
        h, w = self.cost.shape""", """    def route(self, a, b):
        if dist(a, b) < 0.3 or ("J" in BSEQ and dist(a, b) <= 2.0):
            return [b]
        h, w = self.cost.shape""")

# O: 2-opt after nearest neighbour
rep('''def order_items(items, pos):
    """Nearest-neighbour ordering of shapes within one colour."""
    out, left = [], list(items)
    while left:
        i = min(range(len(left)), key=lambda j: dist(pos, left[j][0][0]) if pos else 0)
        blocks = left.pop(i)
        out.extend(blocks)
        pos = blocks[-1][-1]
    return out, pos
''', '''def order_items(items, pos):
    """Nearest-neighbour ordering of shapes within one colour."""
    out, left, seq = [], list(items), []
    start = pos
    while left:
        i = min(range(len(left)), key=lambda j: dist(pos, left[j][0][0]) if pos else 0)
        blocks = left.pop(i)
        seq.append(blocks)
        pos = blocks[-1][-1]
    if "O" in BSEQ and 3 <= len(seq) <= 400:
        # or-opt: move one unit to a better place (units keep their direction, so plain 2-opt reversal does not apply)
        ent = lambda u: u[0][0]
        ext = lambda u: u[-1][-1]
        gap = lambda a, b: 0.0 if (a is None or b is None) else dist(a, b)
        improved, sweeps = True, 0
        while improved and sweeps < 8:
            improved, sweeps = False, sweeps + 1
            for i in range(len(seq)):
                u = seq[i]
                pe_ = ext(seq[i - 1]) if i > 0 else start
                nx = ent(seq[i + 1]) if i + 1 < len(seq) else None
                gain = gap(pe_, ent(u)) + gap(ext(u), nx) - gap(pe_, nx)
                rest = seq[:i] + seq[i + 1:]
                best, where = 1e-6, None
                for k in range(len(rest) + 1):
                    a = ext(rest[k - 1]) if k > 0 else start
                    b = ent(rest[k]) if k < len(rest) else None
                    cost = gap(a, ent(u)) + gap(ext(u), b) - gap(a, b)
                    if gain - cost > best:
                        best, where = gain - cost, k
                if where is not None and where != i:
                    rest.insert(where, u)
                    seq = rest
                    improved = True
    for blocks in seq:
        out.extend(blocks)
    pos = seq[-1][-1][-1] if seq else pos
    return out, pos
''')

# A: absorb islands on busy artwork, right after clean_tails
rep("    lab = clean_tails(lab, len(pal), pal)\n",
    "    lab = clean_tails(lab, len(pal), pal)\n"
    "    if 'A' in BSEQ:\n"
    "        lab, n_abs = absorb_islands_x(lab, len(pal))\n"
    "        if n_abs:\n"
    "            notes.append('Busy artwork: %d flecks under 2 mm2 were merged into the colour round them.' % n_abs)\n")
rep("def luminance(c):\n", '''def absorb_islands_x(lab, ncol, min_mm2=2.0, busy_at=300):
    """Digitizer's prep.absorb_islands, on Studio's label map: when the artwork has 300 or more islands under
    2 mm2, each is merged into the colour that surrounds it. Islands of bare fabric are left alone."""
    min_px = int(min_mm2 * PPM * PPM)
    small = []
    for c in range(ncol):
        k, comp, stats, _ = cv2.connectedComponentsWithStats((lab == c).astype(np.uint8), connectivity=4)
        for j in range(1, k):
            if stats[j, cv2.CC_STAT_AREA] < min_px:
                small.append((c, j, stats[j], comp))
    if len(small) < busy_at:
        return lab, 0
    out = lab.copy()
    H, W = lab.shape
    merged = 0
    for c, j, (x, y, w, h, area), comp in sorted(small, key=lambda s: s[2][cv2.CC_STAT_AREA]):
        x0, y0, x1, y1 = max(0, x - 2), max(0, y - 2), min(W, x + w + 2), min(H, y + h + 2)
        mask = comp[y0:y1, x0:x1] == j
        ring = cv2.dilate(mask.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool) & ~mask
        around = out[y0:y1, x0:x1][ring]
        around = around[(around >= 0) & (around != c)]
        if around.size:
            out[y0:y1, x0:x1][mask] = np.bincount(around).argmax()
            merged += 1
    return out, merged


def luminance(c):
''')

(HERE / "digitize_x.py").write_text(src)
print("wrote", HERE / "digitize_x.py", len(src.splitlines()), "lines")
