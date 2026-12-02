#!/usr/bin/env python3
"""Small lettering drawn again from the vector at a finer grid and stitched as a clean double run along each
letter's centre line (serif twigs taken off). Applies to an engine file that already has the four checked fixes.

    .venv/bin/python diag/h2h/lead/make_smalltext.py <source digitize.py> <target digitize.py>

Why: lettering 2-3 mm tall (the frog's ATM ordered at 40 mm) has strokes of 0.2-0.5 mm. On the 16 px/mm working
grid the letters touch (T and M became one shape) and their skeletons are full of serif twigs, so the run stitch
along them drew an open L, a blob and a squiggle. The vector keeps the letters apart; at 64 px/mm their centre
lines are clean.
"""
import sys
from pathlib import Path

src = Path(sys.argv[1]).read_text()


def rep(old, new, count=1):
    global src
    assert src.count(old) == count, (src.count(old), old[:90])
    src = src.replace(old, new)


# ------------------------------------------------------------------ constants
rep('''MIN_SATIN = 0.5     # mm, narrower strokes become run stitches''', '''MIN_SATIN = 0.5     # mm, narrower strokes become run stitches
SMALL_SCALE = 4     # small lettering (fine pieces under LEGIBLE_MM across) is drawn again from the vector at this many times the working resolution
SMALL_RUN = 0.7     # mm, longest stitch along a small letter
SMALL_RUN_MIN = 0.45  # mm, shortest: a letter is sewn in about a sixth of its height per stitch, never shorter than this
SMALL_CORNER = 35.0 # degrees: where a centre line turns more than this over SMALL_CORNER_R, a needle point sits on the corner
SMALL_CORNER_R = 0.15  # mm
SMALL_SERIF = 0.3   # mm: an end twig shorter than this plus half the stroke at its junction is a serif or a corner spur
SMALL_SPECK = 0.04  # mm2, a piece of a small letter smaller than this is a speck of the trace, not stitched
SMALL_SATIN = 0.55  # mm: a small letter whose strokes are at least this wide is sewn as narrow satin along its clean
                    # centre line; thinner strokes (the frog's ATM at 40 mm: 0.38-0.45) as a double run. Measured: FQS
                    # tagline at 75 mm 0.56-0.75 and the frog's ATM at 62 mm 0.59-0.69, both legible as satin
LEGIBLE_MM = 4.0    # mm, the usual smallest letter height that embroidery sews legibly (general practice for 40 wt thread)''')

# ------------------------------------------------------------------ keep the vector for a finer redraw
rep('''    to_px = lambda r: np.round(((r - [x0, y0]) * k + pad * PPM) * 16).astype(np.int32)   # 1/16 px precision
    for fill, rings, stroke, sw in shapes:
        if fill:
            cv2.fillPoly(lab, [to_px(r) for r in rings if len(r) >= 3], index(fill), shift=4)
        if stroke:
            cv2.polylines(lab, [to_px(r) for r in rings], False, index(stroke), thickness=max(1, int(round(sw * k))), shift=4)
    return lab, pal, ((x1 - x0) * mm, (y1 - y0) * mm)''', '''    to_px = lambda r: np.round(((r - [x0, y0]) * k + pad * PPM) * 16).astype(np.int32)   # 1/16 px precision
    kept = []
    for fill, rings, stroke, sw in shapes:
        fi = index(fill) if fill else None
        si = index(stroke) if stroke else None
        if fill:
            cv2.fillPoly(lab, [to_px(r) for r in rings if len(r) >= 3], fi, shift=4)
        if stroke:
            cv2.polylines(lab, [to_px(r) for r in rings], False, si, thickness=max(1, int(round(sw * k))), shift=4)
        kept.append((fi, rings, si, sw))
    VECTOR.clear()
    VECTOR.update(shapes=kept, x0=x0, y0=y0, k=k, pad=pad * PPM, remap=None)
    return lab, pal, ((x1 - x0) * mm, (y1 - y0) * mm)


VECTOR = {}     # the vector stage 2 was read from (read_svg), kept so small lettering can be drawn again finer


def vector_window(sl, scale):
    """Label map of the window sl (slices of the working label map) drawn again from the vector at `scale`
    times the working resolution; hi-res pixel (R, C) lies at working pixel (r0 + R/scale, c0 + C/scale)."""
    if not VECTOR:
        return None
    v, r0, c0 = VECTOR, sl[0].start, sl[1].start
    lab = np.full(((sl[0].stop - r0) * scale, (sl[1].stop - c0) * scale), BG, np.int32)
    to_px = lambda r: np.round((((r - [v["x0"], v["y0"]]) * v["k"] + v["pad"]) - [c0, r0]) * scale * 16).astype(np.int32)
    remap = v["remap"]
    for fi, rings, si, sw in v["shapes"]:
        if fi is not None:
            cv2.fillPoly(lab, [to_px(r) for r in rings if len(r) >= 3], remap[fi] if remap else fi, shift=4)
        if si is not None:
            cv2.polylines(lab, [to_px(r) for r in rings], False, remap[si] if remap else si,
                          thickness=max(1, int(round(sw * v["k"] * scale))), shift=4)
    return lab


def corner_run(a, step):
    """Run stitch along polyline a (mm) with a needle point on every corner, so a 2 mm letter keeps its V's and
    its square corners; each stretch between corners is divided evenly into stitches of about `step`."""
    a = np.asarray(a, float)
    if len(a) < 3:
        return run_points(a, step)
    seg = np.hypot(*np.diff(a, axis=0).T)
    cum = np.concatenate([[0], np.cumsum(seg)])
    turn = np.zeros(len(a))
    for i in range(1, len(a) - 1):
        j0 = int(np.searchsorted(cum, cum[i] - SMALL_CORNER_R))
        j1 = min(len(a) - 1, int(np.searchsorted(cum, cum[i] + SMALL_CORNER_R)))
        u, v = a[i] - a[min(j0, i - 1)], a[max(j1, i + 1)] - a[i]
        nu, nv = np.hypot(*u), np.hypot(*v)
        if nu > 1e-6 and nv > 1e-6:
            turn[i] = math.degrees(math.acos(float(np.clip(np.dot(u, v) / (nu * nv), -1, 1))))
    cuts = [0]
    for i in range(1, len(a) - 1):                  # the sharpest point of each corner (a peak within SMALL_CORNER_R)
        near = (np.abs(cum - cum[i]) <= SMALL_CORNER_R)
        if turn[i] > SMALL_CORNER and turn[i] >= turn[near].max() and cum[i] - cum[cuts[-1]] > 0.3 * step:
            cuts.append(i)
    cuts.append(len(a) - 1)
    out = []
    for i0, i1 in zip(cuts, cuts[1:]):
        part = run_points(a[i0:i1 + 1], step)
        out.extend(part if not out else part[1:])
    return out


def small_letter_runs(c, fab, force=False):
    """Small lettering: each letter drawn again from the vector at SMALL_SCALE (on the working grid small letters
    touch and their skeletons are full of serif twigs), its centre line with the serif twigs taken off, free ends
    carried to the letter's edge. A letter with strokes of SMALL_SATIN or more is sewn as narrow satin along that
    line (a short run out as its underlay, satin back), a thinner one as a double run (out along every branch and
    back) with a needle point on every corner. Returns (blocks, letter heights in mm, satin letters, run letters)."""
    S = SMALL_SCALE
    P = PPM * S
    hi = vector_window(c["sl"], S)
    if hi is None:
        return None
    near = cv2.resize(cv2.dilate(c["m"].astype(np.uint8), np.ones((5, 5), np.uint8)), (hi.shape[1], hi.shape[0]),
                      interpolation=cv2.INTER_NEAREST) > 0
    under = hi[near & (hi != BG) & (cv2.resize(c["m"].astype(np.uint8), (hi.shape[1], hi.shape[0]),
                                               interpolation=cv2.INTER_NEAREST) > 0)]
    if not under.size:
        return None
    m = near & (hi == np.bincount(under).argmax())          # the shape's own colour, as the vector draws it
    r0, c0 = c["sl"][0].start, c["sl"][1].start
    to_mm = lambda pts: np.array([((c0 + q / S) / PPM, (r0 + p / S) / PPM) for p, q in pts])
    pieces, n = ndi.label(m, structure=np.ones((3, 3)))
    letters = []
    for k in range(1, n + 1):
        piece = pieces == k
        if piece.sum() < SMALL_SPECK * P * P:
            continue
        ys, xs = np.nonzero(piece)
        (_, _), (bw, bh), _ = cv2.minAreaRect(np.column_stack([xs, ys]).astype(np.float32))
        letters.append((piece, max(bw, bh) / P))                # a letter's height is its longer side
    heights = [h for _, h in letters]
    if not heights or (not force and float(np.median(heights)) >= LEGIBLE_MM):
        return None                                          # letters big enough for satin keep the satin path
    blocks, n_satin, n_run = [], 0, 0
    for piece, tall in letters:
        step = float(np.clip(tall / 6.0, SMALL_RUN_MIN, SMALL_RUN))
        dt = ndi.distance_transform_edt(piece)
        skel = skeletonize(piece)
        for _ in range(3):                                   # serif twigs and corner spurs off, at most three rounds
            nbrs, branches = _trace(skel)
            if len(branches) <= 1:
                break
            cut = False
            for path in branches:
                for a, b, pp in ((path[0], path[-1], path), (path[-1], path[0], path[::-1])):
                    if len(nbrs[a]) == 1 and len(nbrs[b]) >= 3:
                        length = float(np.hypot(*np.diff(np.array(pp, float), axis=0).T).sum()) / P
                        if length < SMALL_SERIF + dt[b] / P:
                            for q in pp[:-1]:
                                skel[q] = False
                            cut = True
            if not cut:
                break
            skel = skeletonize(skel)
        nbrs, branches = _trace(skel)
        if not branches:
            continue
        on = np.concatenate([np.array(p) for p in branches])
        satin = 2 * float(np.median(dt[on[:, 0], on[:, 1]])) / P >= SMALL_SATIN
        n_satin += satin
        n_run += not satin
        deg = defaultdict(int)
        for path in branches:
            deg[path[0]] += 1
            deg[path[-1]] += 1
        edges = []
        for path in branches:
            a = np.column_stack([to_mm(path), [dt[q] / P for q in path]])      # x, y, half-width in mm
            if len(a) >= 5:                                  # smooth the pixel staircase, keep the ends
                w = max(3, int(0.12 * P) | 1)
                ker = np.ones(w) / w
                sm = np.stack([np.convolve(np.pad(a[:, i], w // 2, mode="edge"), ker, mode="valid") for i in range(3)], axis=1)
                sm[0], sm[-1] = a[0], a[-1]
                a = sm
            for end, node in ((0, path[0]), (-1, path[-1])):  # carry a free end out to the letter's edge
                if deg[node] == 1 and len(a) >= 2:
                    nb = a[1] if end == 0 else a[-2]
                    d = a[end, :2] - nb[:2]
                    L = float(np.hypot(*d))
                    if L > 1e-6:
                        ext = np.append(a[end, :2] + d / L * (0.5 if satin else 0.8) * dt[node] / P, a[end, 2])
                        a = np.vstack([ext[None], a]) if end == 0 else np.vstack([a, ext[None]])
            edges.append((path[0], path[-1], a))
        adj = defaultdict(list)
        for i, (u, v, _) in enumerate(edges):
            adj[u].append(i)
            if v != u:
                adj[v].append(i)
        used = set()

        def dfs(node, out):
            for ei in adj[node]:
                if ei in used:
                    continue
                used.add(ei)
                u, v, a = edges[ei]
                fwd, other = (a, v) if u == node else (a[::-1], u)
                out.extend(corner_run(fwd[:, :2], step))
                dfs(other, out)
                if satin:
                    out.extend(satin_along(fwd[::-1], fab["spacing"], 0.0, min_hw=0.25, bold=fab.get("bold", 0.0)))
                else:
                    out.extend(corner_run(fwd[::-1, :2], step))

        for start in sorted(adj, key=lambda q: deg[q]):      # start each letter at a free end
            if all(e in used for e in adj[start]):
                continue
            out = []
            dfs(start, out)
            if len(out) > 1:
                blocks.append(out)
    return (blocks, heights, n_satin, n_run) if blocks else None''')

# ------------------------------------------------------------------ remap kept in step with the thread list
rep('''        remap = [min(range(len(tc)), key=lambda j: sum((a - b) ** 2 for a, b in zip(tc[j], c))) for c in pal]
        new = np.full_like(lab, BG)''', '''        remap = [min(range(len(tc)), key=lambda j: sum((a - b) ** 2 for a, b in zip(tc[j], c))) for c in pal]
        VECTOR["remap"] = remap
        new = np.full_like(lab, BG)''')

# ------------------------------------------------------------------ use it for small lettering
rep('''            key = bool(thin and c.get("on_ground"))          # a keyline on a ground: satin or run stretch by stretch
            if key:
                fine = False
            blocks = stroke_stitches(m, c["dt"], fab, as_run, fine, 0.25 if fine else MIN_OUTLINE / 2, off,
                                     mixed=key, avoid=ctx["letters"][sl] if key else None)''', '''            key = bool(thin and c.get("on_ground"))          # a keyline on a ground: satin or run stretch by stretch
            if key:
                fine = False
            small = None
            if fine and not text_reset:
                ys, xs = np.nonzero(m)                        # letter-sized: under LEGIBLE_MM across its short side
                (_, _), (bw, bh), _ = cv2.minAreaRect(np.column_stack([xs, ys]).astype(np.float32))
                if as_run or min(bw, bh) / PPM < LEGIBLE_MM:
                    small = small_letter_runs(c, fab, as_run)
            if small:
                blocks, heights, n_satin, n_run = small
                c["small"] = True                             # a thin line covers nothing: no travel may hide in its shape
                tall = float(np.median(heights))
                how = ("narrow satin along each letter's centre line" if n_satin and not n_run else
                       "a fine double run along each letter's centre line" if n_run and not n_satin else
                       "narrow satin or, where the strokes are thinner than %.2f mm, a fine double run" % SMALL_SATIN)
                warnings.add("%s: fine lettering or detail about %.1f mm tall, under the %.0f mm that embroidery sews "
                             "legibly; stitched as %s. Use 60 wt thread and a small needle. For full letters order the "
                             "design about %.1f times larger." % (name, tall, LEGIBLE_MM, how, LEGIBLE_MM / max(tall, 0.1))
                             if tall < LEGIBLE_MM else
                             "%s: fine lettering or detail is stitched as %s; use 60 wt thread and a small needle, and "
                             "check legibility." % (name, how))
            else:
                blocks = stroke_stitches(m, c["dt"], fab, as_run, fine, 0.25 if fine else MIN_OUTLINE / 2, off,
                                         mixed=key, avoid=ctx["letters"][sl] if key else None)''')

rep('''            if fine and not text_reset:
                warnings.add("%s: fine detail or lettering under 0.9 mm wide, stitched in its real shape. Use fine "''',
    '''            if fine and not text_reset and not small:          # (small lettering has its own warning above)
                warnings.add("%s: fine detail or lettering under 0.9 mm wide, stitched in its real shape. Use fine "''')

rep('''        blocks, pos = order_items(items, pos)
        own = pmask[n]''', '''        blocks, pos = order_items(items, pos)
        own = pmask[n]
        thin = [x for x in pcomps if x.get("small")]
        if thin:                                     # small lettering is a line along each letter, not a cover
            own = own & ~paste(lab.shape, thin)''')

Path(sys.argv[2]).write_text(src)
print("written", sys.argv[2])
