# ----------------------------------------------------------------- satin lettering

def _trace(skel):
    """Skeleton image -> (neighbours, branches): pixel paths between end points and junctions."""
    S = set(zip(*np.nonzero(skel)))
    nbrs = {}
    for (r, c) in S:
        out = []
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                q = (r + dr, c + dc)
                if (dr or dc) and q in S:
                    if dr and dc and ((r + dr, c) in S or (r, c + dc) in S):
                        continue
                    out.append(q)
        nbrs[(r, c)] = out
    nodes = {p for p in S if len(nbrs[p]) != 2}
    seen, branches = set(), []

    def walk(a, b):
        path, prev, cur = [a, b], a, b
        seen.add(frozenset((a, b)))
        while cur not in nodes:
            nxt = [q for q in nbrs[cur] if q != prev]
            if not nxt:
                break
            seen.add(frozenset((cur, nxt[0])))
            path.append(nxt[0])
            prev, cur = cur, nxt[0]
        return path

    for n in list(nodes):
        for q in nbrs[n]:
            if frozenset((n, q)) not in seen:
                branches.append(walk(n, q))
    for p in S:
        if len(nbrs[p]) == 2 and all(frozenset((p, q)) not in seen for q in nbrs[p]):
            nodes.add(p)
            branches.append(walk(p, nbrs[p][0]))
    return nbrs, [p for p in branches if len(p) >= 2]


def letter_branches(m, dt):
    """Skeleton of a letter with the twigs that are not columns of their own taken off:
    (a) stubs that never leave their junction;
    (b) serifs: a twig thinner than the stroke it sits on, lying within reach of that stroke's own
        stitches (the corner spurs of a flat end, a slab foot, a beak, a thorn): the stroke flares
        to cover it. A twig as thick as the stroke (the arm of a T) or out of its reach (a long
        spike) stays and becomes a column."""
    skel = skeletonize(m)
    for _ in range(8):
        nbrs, branches = _trace(skel)
        if len(branches) <= 1:
            break
        junc = defaultdict(list)
        for path in branches:
            for pp in ((path, path[::-1]) if path[0] != path[-1] else (path,)):
                if len(nbrs[pp[0]]) >= 3:
                    junc[pp[0]].append(pp)
        drop, seen_n = [], set()
        for n0 in list(junc):
            if n0 in seen_n:
                continue
            cluster, stack, outs = {n0}, [n0], []
            while stack:                              # junction pixels that touch are one junction
                x = stack.pop()
                for pp in junc[x]:
                    if len(pp) <= 3 and len(nbrs[pp[-1]]) >= 3:
                        if pp[-1] not in cluster:
                            cluster.add(pp[-1])
                            stack.append(pp[-1])
                    else:
                        outs.append(pp)
            seen_n |= cluster
            twigs = [pp for pp in outs if len(nbrs[pp[-1]]) == 1]
            others = [pp for pp in outs if len(nbrs[pp[-1]]) != 1]
            if not twigs:
                continue
            wb = max(float(dt[q]) for q in cluster)
            arrive = []
            for st in others:                        # direction in which each stroke arrives, and its half-width
                k1 = min(len(st) - 1, int(dt[st[0]]))
                k2 = min(len(st) - 1, k1 + 2 * PPM)
                u = np.array([st[k1][1] - st[k2][1], st[k1][0] - st[k2][0]], float)
                arrive.append((u / max(np.linalg.norm(u), 1e-9), float(dt[st[k1]]), k2 > k1))
            one_stroke = bool(arrive) and all(a[2] for a in arrive) and (
                len(others) == 1 or (len(others) == 2 and float(np.dot(arrive[0][0], arrive[1][0])) < -0.7))
            for tw in twigs:
                L = len(tw)
                if L < 1.2 * wb + 0.2 * PPM:
                    drop.append(tw)
                elif one_stroke:
                    u, hw = arrive[0][0], min(a[1] for a in arrive)
                    v = np.array([tw[-1][1] - tw[0][1], tw[-1][0] - tw[0][0]], float)
                    fwd = float(v @ u)
                    lat = float(np.linalg.norm(v - fwd * u))
                    thin = float(np.median([dt[q] for q in tw[len(tw) // 3:]])) <= 0.75 * hw
                    at_end = len(others) == 1
                    near = lat <= 1.25 * hw + 0.25 * PPM         # it barely leaves the stroke's own column
                    if (thin or near) and lat <= 1.9 * hw + 0.3 * PPM and (not at_end or -0.5 * hw <= fwd <= 3 * hw + 0.5 * PPM):
                        drop.append(tw)
                elif dt[tw[-1]] < 0.4 * wb and L < 1.6 * wb + 0.3 * PPM:
                    drop.append(tw)                  # a corner spur where strokes meet
        if not drop:
            break
        for tw in drop:
            for q in tw[1:]:
                skel[q] = False
    # a stroke end that still runs out into one corner of its serif (its twin spur went first):
    # cut it back to where the stroke has its full width; the column is run on straight from there
    nbrs, branches = _trace(skel)
    cut = False
    for path in branches:
        for pp in (path, path[::-1]):
            if len(nbrs[pp[0]]) != 1 or len(pp) < 8:
                continue
            d = np.array([dt[q] for q in pp])
            body = float(np.median(d[len(d) // 4:]))
            if d[0] > 0.45 * body:                   # the tip lies in the middle of the stroke: a true end
                continue
            k = 0
            while k < len(pp) - 1 and d[k] < 0.9 * body:
                k += 1
            if 0 < k < min(len(pp) - 4, 3 * body + 0.5 * PPM):
                for q in pp[:k]:
                    skel[q] = False
                cut = True
    return _trace(skel)[1] if cut else branches


def extend_tip(a, m, off, at_start):
    """Run a centreline (x, y, half-width) straight on to the edge of the shape."""
    b = a if at_start else a[::-1]
    cum = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(b[:, :2], axis=0).T))])
    j = min(len(b) - 1, int(np.searchsorted(cum, max(1.5, float(b[0, 2])))))
    v = b[0, :2] - b[j, :2]
    n = float(np.linalg.norm(v))
    if n < 1e-6:
        return a
    e = float(ray_edge(m, b[None, 0, :2], (v / n)[None], np.array([5 * b[0, 2] + 1.0]), off)[0])
    if not np.isfinite(e):
        e = 0.75 * float(b[0, 2]) + 0.1              # no edge straight ahead (the stroke turns): half a width on
    if e < 0.15:
        return a
    ext = np.array([[*(b[0, :2] + v / n * max(e - 0.1, 0.0)), b[0, 2]]])
    return np.vstack([ext, a]) if at_start else np.vstack([a, ext])


def letter_chains(m, dt, off):
    """A letter as satin columns. The skeleton is cut into chains: strokes that run straight on
    through a junction stay ONE chain, a stroke that only meets the junction ends there. A chain is
    cut at a sharp corner: the upright stroke (else the level one, else the longer) runs on to the
    tip of the corner and counts as running 'through' it, the other ends there. Returns (chains, at):
    chains = [dict(a=centreline (x, y, half-width) in mm, stops=[(index, node, kind)], closed, free)],
    at = node -> [(chain, index, kind)], kind 'through' or 'end'."""
    branches = letter_branches(m, dt)
    if not branches:
        return [], {}
    deg = defaultdict(int)
    for p in branches:
        deg[p[0]] += 1
        deg[p[-1]] += 1
    par = {}

    def find(x):
        while par.get(x, x) != x:
            x = par[x]
        return x

    kept = []
    for p in branches:                               # junctions joined by a twig that never leaves them are one junction
        u, v = p[0], p[-1]
        if u != v and deg[u] >= 3 and deg[v] >= 3 and len(p) < max(1.3 * max(dt[u], dt[v]), 3):
            par[find(u)] = find(v)
        else:
            kept.append(p)
    ends = defaultdict(list)                         # node -> [(branch, side)]
    for b, p in enumerate(kept):
        ends[find(p[0])].append((b, 0))
        ends[find(p[-1])].append((b, 1))

    def leave(b, side):                              # unit direction in which a branch leaves its junction
        pp = kept[b] if side == 0 else kept[b][::-1]
        k1 = min(len(pp) - 1, int(dt[pp[0]]))
        k2 = min(len(pp) - 1, k1 + int(1.5 * PPM))
        if k2 == k1:
            k1 = 0
        v = np.array([pp[k2][1] - pp[k1][1], pp[k2][0] - pp[k1][0]], float)
        return v / max(np.linalg.norm(v), 1e-9)

    link = {}
    for node, es in ends.items():
        if len(es) == 2 and es[0][0] != es[1][0]:
            link[es[0]], link[es[1]] = es[1], es[0]
        if len(es) < 3:
            continue
        d = [leave(b, s) for b, s in es]
        cand = sorted(((-float(np.dot(d[i], d[j])), i, j) for i in range(len(es)) for j in range(i + 1, len(es))), reverse=True)
        for score, i, j in cand:
            if score < LETTER_TURN:
                break
            if es[i] in link or es[j] in link or es[i][0] == es[j][0]:
                continue
            link[es[i]], link[es[j]] = es[j], es[i]

    used, raw = set(), []

    def follow(b, s):
        seq = []
        while b not in used:
            used.add(b)
            seq.append((b, s))
            nxt = link.get((b, 1 - s))
            if nxt is None:
                return seq, False
            b, s = nxt
        return seq, True

    for b in range(len(kept)):
        for s in (0, 1):
            if b not in used and (b, s) not in link:
                raw.append(follow(b, s))
    for b in range(len(kept)):
        if b not in used:
            raw.append(follow(b, 0))

    pieces, corners = [], defaultdict(list)          # pieces: [pixel path, marks, closed]; corners: node -> [(piece, at start?)]
    for seq, cyc in raw:
        path, marks = [], []
        for b, s in seq:
            pp = kept[b] if s == 0 else kept[b][::-1]
            if not path:
                path = list(pp)
                continue
            a0, b0 = path[-1], pp[0]
            g = max(abs(b0[0] - a0[0]), abs(b0[1] - a0[1]))
            for t in range(1, g):                    # merged junction: bridge the gap in a straight line
                path.append((int(round(a0[0] + (b0[0] - a0[0]) * t / g)), int(round(a0[1] + (b0[1] - a0[1]) * t / g))))
            marks.append((len(path) - (0 if g else 1), find(pp[0]), "through"))
            path.extend(pp if g else pp[1:])
        n0, n1 = find(path[0]), find(path[-1])
        if cyc:                                      # a ring of strokes: close it on its first junction
            if path[-1] != path[0]:
                path.append(path[0])
            marks.insert(0, (0, n0, "through"))
            closed = True
        else:
            closed = path[0] == path[-1] and len(ends[n0]) == 2
            if not closed:
                if len(ends[n0]) > 1:
                    marks.insert(0, (0, n0, "end"))
                if len(ends[n1]) > 1:
                    marks.append((len(path) - 1, n1, "end"))
        # sharp corners
        n = len(path)
        P = np.array(path, float)
        ang = np.zeros(n)
        for i in range(n):
            w = int(max(0.5 * dt[path[i]], 0.5 * PPM))
            if closed:
                ia, ib = (i - w) % (n - 1), (i + w) % (n - 1)
            elif i < 2 * w or i > n - 1 - 2 * w:
                continue
            else:
                ia, ib = i - w, i + w
            v1, v2 = P[i] - P[ia], P[ib] - P[i]
            d = np.linalg.norm(v1) * np.linalg.norm(v2)
            if d > 1e-9:
                ang[i] = math.degrees(math.acos(float(np.clip(np.dot(v1, v2) / d, -1, 1))))
        cuts = []
        for i in np.argsort(-ang):
            if ang[i] < LETTER_CORNER:
                break
            w = int(max(1.5 * dt[path[i]], 1.0 * PPM))
            if any(abs(i - j) < w for j in cuts) or any(abs(i - k) < w for k, _, _ in marks):
                continue
            cuts.append(int(i))
        cuts.sort()
        if not cuts:
            pieces.append([path, marks, closed])
            continue
        sid = len(pieces)
        if closed:                                   # open the ring at its first corner
            j = cuts[0]
            path = path[j:-1] + path[:j + 1]
            marks = sorted(((k - j) % (n - 1), nd, kd) for k, nd, kd in marks)
            bounds = [0] + [c - j for c in cuts[1:]] + [len(path) - 1]
            ids = [("corner", sid, 0)] + [("corner", sid, c) for c in bounds[1:-1]] + [("corner", sid, 0)]
        else:
            bounds = [0] + cuts + [n - 1]
            ids = [None] + [("corner", sid, c) for c in cuts] + [None]
        for k in range(len(bounds) - 1):
            lo, hi = bounds[k], bounds[k + 1]
            # the centre line rounds the corner: take the bend off both strokes, they are run on straight
            cb_lo = int(min(dt[path[lo]], 0.3 * (hi - lo))) if ids[k] else 0
            cb_hi = int(min(dt[path[hi]], 0.3 * (hi - lo))) if ids[k + 1] else 0
            sub = path[lo + cb_lo:hi - cb_hi + 1]
            mk = [(i - lo - cb_lo, nd, kd) for i, nd, kd in marks
                  if lo + cb_lo <= i <= hi - cb_hi and (lo < i < hi or (i == lo and not ids[k]) or (i == hi and not ids[k + 1]))]
            if ids[k]:
                mk.insert(0, (0, ids[k], "corner"))
                corners[ids[k]].append((len(pieces), True))
            if ids[k + 1]:
                mk.append((len(sub) - 1, ids[k + 1], "corner"))
                corners[ids[k + 1]].append((len(pieces), False))
            pieces.append([sub, mk, False])

    for node, pe_ in corners.items():                # who runs on to the tip of each corner
        def rank(item):
            pi, at_start = item
            pth = pieces[pi][0]
            k = min(len(pth) - 1, 3 * PPM)
            a, b = (pth[0], pth[k]) if at_start else (pth[-1], pth[-1 - k])
            v = np.array([a[1] - b[1], a[0] - b[0]], float)
            v /= max(np.linalg.norm(v), 1e-9)
            return (2 if abs(v[1]) >= 0.92 else 1 if abs(v[0]) >= 0.92 else 0, len(pth))
        best = max(pe_, key=rank)
        for item in pe_:
            pi, at_start = item
            i = 0 if at_start else len(pieces[pi][0]) - 1
            pieces[pi][1] = [(j, nd, ("through" if item == best else "end") if (nd == node and j == i and kd == "corner") else kd)
                             for j, nd, kd in pieces[pi][1]]

    chains, at = [], defaultdict(list)
    for path, marks, closed in pieces:
        if len(path) < 3:
            continue
        first = [(nd, kd) for i, nd, kd in marks if i == 0]
        last = [(nd, kd) for i, nd, kd in marks if i == len(path) - 1]
        is_corner = lambda nd: isinstance(nd, tuple) and len(nd) == 3 and nd[0] == "corner"
        free = (not closed and not first, not closed and not last)
        ext_a = not closed and (free[0] or any(is_corner(nd) for nd, kd in first))
        ext_b = not closed and (free[1] or any(is_corner(nd) for nd, kd in last))
        a = prep_branch(path, dt, False, False, False, m, off)
        shift, grew = 0, [False, False]
        if ext_a:
            b = extend_tip(a, m, off, True)
            shift, a = len(b) - len(a), b
            grew[0] = shift > 0
        if ext_b:
            b = extend_tip(a, m, off, False)
            grew[1], a = len(b) > len(a), b
        ci = len(chains)
        stops = [(i + shift, nd, kd) for i, nd, kd in marks]
        for i, nd, kd in stops:
            at[nd].append((ci, i, kd))
        chains.append(dict(a=a, stops=stops, closed=closed, free=free, ext=tuple(grew)))
    return chains, at


def column_edges(a, mask, off, step=0.03):
    """Edges of a satin column along centreline a (x, y, half-width), read off the shape itself.
    Row by row along the centreline the stitch is the chord of `mask` on the line across the
    column. Where the centre lies in the shape: from the centre out to the first edge on each
    side. Where it does not (beyond a slanted end, or under a column that lies on top): the chord
    that carries on from the row before, so the column follows the shape into its corners. A side
    with no edge within reach (a junction) is bridged from the rows either side of it.
    Returns (r, nrm, left, right) for the stretch that has stitches, or None."""
    r = resample(a, step)
    n = len(r)
    if n < 6:
        return None
    k = max(1, int(round(1.0 / step)))
    i = np.arange(n)
    t = r[np.minimum(i + k, n - 1), :2] - r[np.maximum(i - k, 0), :2]
    t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
    nrm = np.stack([-t[:, 1], t[:, 0]], axis=1)
    tmax = np.clip(LETTER_REACH[0] * r[:, 2] + LETTER_REACH[1], 1.0, MAX_SATIN / 2 + 0.5)
    S = int(math.ceil(float(tmax.max()) * PPM * 2)) + 1
    ts = np.arange(-S, S + 1) * 0.5 / PPM
    x = np.round((r[:, None, 0] + nrm[:, None, 0] * ts) * PPM).astype(int) - off[1]
    y = np.round((r[:, None, 1] + nrm[:, None, 1] * ts) * PPM).astype(int) - off[0]
    h, w = mask.shape
    inb = (x >= 0) & (x < w) & (y >= 0) & (y < h)
    ins = np.zeros(x.shape, bool)
    ins[inb] = mask[y[inb], x[inb]]
    lim = np.minimum(S, np.floor(tmax * PPM * 2).astype(int))      # reach, in samples either side of the centre
    centre = ins[:, S]
    outp, outm = ~ins[:, S + 1:], ~ins[:, :S][:, ::-1]
    fp = np.where(outp.any(axis=1), np.argmax(outp, axis=1), S)    # samples from the centre to the first gap, + side
    fm = np.where(outm.any(axis=1), np.argmax(outm, axis=1), S)
    lo, hi = S - fm, S + fp                                        # chord as sample indices (inclusive)
    row_ok = centre.copy()

    def follow(i, j):                                # row i has its centre off the shape: carry row j's chord on
        row = ins[i].copy()
        row[:S - lim[i]] = False
        row[S + lim[i] + 1:] = False
        a0, b0 = max(lo[j] - 2, 0), min(hi[j] + 2, 2 * S)
        idx = np.flatnonzero(row[a0:b0 + 1]) + a0
        if idx.size == 0:
            return False
        p = int(idx[np.argmin(np.abs(idx - S))])
        gaps = np.flatnonzero(~row)
        below, above = gaps[gaps < p], gaps[gaps > p]
        l2 = int(below[-1]) + 1 if below.size else 0
        h2 = int(above[0]) - 1 if above.size else 2 * S
        if h2 - l2 < 0.3 * PPM * 2:
            return False
        lo[i], hi[i] = l2, h2
        return True

    for i in range(1, n):
        if not row_ok[i] and row_ok[i - 1]:
            row_ok[i] = follow(i, i - 1)
    for i in range(n - 2, -1, -1):
        if not row_ok[i] and row_ok[i + 1]:
            row_ok[i] = follow(i, i + 1)
    if not row_ok.any():
        return None
    first, last = int(np.argmax(row_ok)), n - 1 - int(np.argmax(row_ok[::-1]))
    if last - first < 6:
        return None
    left = (hi - S + 0.5) * 0.5 / PPM                 # signed: a chord wholly on one side has one of them negative
    right = (S - lo + 0.5) * 0.5 / PPM
    okl = row_ok & (hi - S < lim)                      # an edge was really found (the chord stops short of the reach)
    okr = row_ok & (S - lo < lim)
    w = int(0.5 / step) | 1
    smooth = lambda v: np.convolve(np.pad(v, w // 2, mode="edge"), np.ones(w) / w, mode="valid") if len(v) >= w else v
    sl = slice(first, last + 1)
    out = []
    for val, good in ((left, okl), (right, okr)):
        v, g, ii = val[sl], good[sl], np.arange(last - first + 1)
        out.append(smooth(np.interp(ii, ii[g], v[g]) if g.any() else np.clip(r[sl, 2], 0.3, None)))
    return r[sl], nrm[sl], out[0], out[1]


def zigzag(L, R, spacing):
    """Needle points of a satin column between two edge lines. Stitches are spaced along the longer
    edge, so the outside of a curve stays covered; on the inside, where needle points would pile up
    on one spot, stitches are shortened in turn to different lengths."""
    n = len(L)
    accL = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(L, axis=0).T))])
    accR = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(R, axis=0).T))])
    step, sel, i = spacing / 2, [0], 0
    while i < n - 1:
        d = np.maximum(accL[i + 1:] - accL[i], accR[i + 1:] - accR[i])
        j = int(np.searchsorted(d, step))
        if j >= len(d):
            break
        i += j + 1
        sel.append(i)
    if sel[-1] != n - 1:
        sel.append(n - 1)
    pts = []
    for k, i in enumerate(sel):
        edge, acc = (L, accL) if k % 2 == 0 else (R, accR)
        q = edge[i]
        if k >= 2:
            crowd = (acc[i] - acc[sel[k - 2]]) / spacing
            f = (1.0, 0.55, 0.8, 0.65)[(k // 2) % 4] if crowd < 0.2 else (1.0, 0.6)[(k // 2) % 2] if crowd < 0.45 else 1.0
            if f < 1.0:
                mid = (L[i] + R[i]) / 2
                q = mid + (q - mid) * f
        pts.append((float(q[0]), float(q[1])))
    return pts


def letter_satin(m, fab, off, spacing):
    """A letter stitched as a digitizer would: satin columns that turn with the strokes, in one
    continuous path where the letter allows it. Each column is run out with its underlay and
    stitched on the way back. Where columns meet, one lies on top, unbroken (the one that runs
    through the junction, or to the tip of a corner); the other is stitched first, only where the
    top one will not be, plus LETTER_LAP underneath it. Returns None when the columns do not cover
    the letter (the caller then stitches it as a flat fill)."""
    holes, nh = ndi.label(ndi.binary_fill_holes(m) & ~m)
    if nh:                                           # pinholes would put loops in the centre line
        small = np.flatnonzero(np.bincount(holes.ravel())[1:] < 0.5 * PPM ** 2) + 1
        m = m | np.isin(holes, small)
    dt = ndi.distance_transform_edt(m)
    chains, at = letter_chains(m, dt, off)
    if not chains:
        return None
    pull, bold = fab["pull"], fab.get("bold", 0.0)
    done, tops = [False] * len(chains), []
    length = [float(np.hypot(*np.diff(C["a"][:, :2], axis=0).T).sum()) for C in chains]
    shift = np.array([off[1], off[0]])
    lap = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * int(round(LETTER_LAP * PPM)) + 1,) * 2)
    foot = {}

    def beyond(seg, at_first):
        """The centreline carried on past the edge of the shape, so a slanted end is stitched to its corner."""
        b = seg if at_first else seg[::-1]
        v = b[0, :2] - b[1, :2]
        d = float(np.linalg.norm(v))
        if d < 1e-6:
            return seg
        ext = np.array([[*(b[0, :2] + v / d * (float(b[0, 2]) + 0.3)), b[0, 2]]])
        return np.vstack([ext, seg]) if at_first else np.vstack([seg, ext])

    def whole(ci):                                   # a chain's centreline with both run-on ends carried past the edge
        a, ext = chains[ci]["a"], chains[ci]["ext"]
        if ext[0]:
            a = beyond(a, True)
        if ext[1]:
            a = beyond(a, False)
        return a

    def blocked(ci):
        """Where chain ci's column lies when stitched on top, less LETTER_LAP round its rim."""
        if ci not in foot:
            F = np.zeros(m.shape, np.uint8)
            E = column_edges(whole(ci), m, off)
            if E is not None:
                r, nrm, left, right = E
                L = (r[:, :2] + nrm * left[:, None]) * PPM - shift
                R = (r[:, :2] - nrm * right[:, None]) * PPM - shift
                rows = np.round(np.stack([L, R], axis=1)).astype(np.int32)
                cv2.polylines(F, list(rows[::2]), False, 1, thickness=3)
            foot[ci] = cv2.erode(F, lap) > 0
        return foot[ci]

    def underlay(seg):
        if len(seg) < 2:
            return []
        if 2 * float(np.median(seg[:, 2])) > 1.6:
            return run_points(seg, 2.0)[:1] + satin_along(seg, 3.0, 0, 0.6)     # zigzag
        return run_points(seg, 2.0)

    def span(ci, i0, i1, out, parent=None):
        """Stitch chain ci from index i0, where the needle is, to i1 and back again."""
        C = chains[ci]
        a, n = C["a"], len(C["a"])
        step = 1 if i1 >= i0 else -1
        sl = lambda p, q: a[p:q + 1] if q >= p else a[q:p + 1][::-1]
        stops = sorted((s for s in C["stops"] if min(i0, i1) <= s[0] <= max(i0, i1) and (parent is None or s[0] != i0)),
                       key=lambda s: step * s[0])
        prev = i0
        for idx, node, kind in stops:
            out.extend(underlay(sl(prev, idx)))
            prev = idx
            for cj, j, kj in list(at[node]):
                if cj == ci or done[cj]:
                    continue
                n2 = len(chains[cj]["a"])
                if kj == "through":
                    if kind == "through":            # two columns cross: the other one is joined under this one
                        done[cj] = True
                        if chains[cj]["closed"]:
                            b = chains[cj]["a"]
                            chains[cj]["a"] = np.vstack([b[j:], b[1:j + 1]])
                            chains[cj]["stops"] = [((i - j) % (n2 - 1), nd, kd) for i, nd, kd in chains[cj]["stops"]]
                            for nd in at:
                                at[nd] = [(c, (i - j) % (n2 - 1) if c == cj else i, kd) for c, i, kd in at[nd]]
                            span(cj, 0, n2 - 1, out, parent=ci)
                        else:
                            span(cj, j, 0, out, parent=ci)
                            span(cj, j, n2 - 1, out, parent=ci)
                    # kind == "end": we only meet that column. It is left for later and goes on top.
                else:
                    done[cj] = True
                    span(cj, j, n2 - 1 if j < n2 / 2 else 0, out, parent=ci)
        out.extend(underlay(sl(prev, i1)))
        # the satin, from the far end back to the near one; an end that was run on is stitched to its tip
        near = i0
        if C["ext"][0] and i0 == 1 and step > 0:
            near = 0
        if C["ext"][1] and i0 == n - 2 and step < 0:
            near = n - 1
        back = sl(i1, near)
        if (i1 == 0 and C["ext"][0]) or (i1 == n - 1 and C["ext"][1]):
            back = beyond(back, True)
        if (near == 0 and C["ext"][0]) or (near == n - 1 and C["ext"][1]):
            back = beyond(back, False)
        over = set() if parent is None else {parent}
        for idx, node, kind in C["stops"]:
            if kind == "end" and min(near, i1) <= idx <= max(near, i1):
                over |= {cj for cj, _, kj in at[node] if cj != ci and kj == "through"}
        mk = m
        if over:
            blk = np.zeros(m.shape, bool)
            for cj in over:
                blk |= blocked(cj)
            mk = m & ~blk
        E = column_edges(back, mk, off)
        if E is not None:
            r, nrm, left, right = E
            width = left + right
            keep = np.flatnonzero(width >= 0.3)
            if keep.size > 6:
                s2 = slice(int(keep[0]), int(keep[-1]) + 1)
                comp = pull_comp(np.maximum(width[s2], 0.0), pull, bold)
                L = r[s2, :2] + nrm[s2] * (left[s2] + comp)[:, None]
                R = r[s2, :2] - nrm[s2] * (right[s2] + comp)[:, None]
                top = zigzag(L, R, spacing)
                if len(top) > 1:
                    tops.append(top)
                    out.extend(top)
        out.append((float(a[i0, 0]), float(a[i0, 1])))

    def rank(ci):
        """Which column to start with: one that lies on top everywhere (it never has to reach under
        another), and of those the one with most of the letter hanging off it."""
        C = chains[ci]
        under = any(kd == "end" and any(c != ci and k2 == "through" for c, _, k2 in at[nd]) for _, nd, kd in C["stops"])
        carries = sum(length[c] for _, nd, kd in C["stops"] if kd == "through" for c, _, k2 in at[nd] if c != ci and k2 == "end")
        return (not under, carries, sum(1 for s in C["stops"] if s[2] == "through"), any(C["free"]), length[ci])

    blocks = []
    for ci in sorted(range(len(chains)), key=rank, reverse=True):
        if done[ci]:
            continue
        done[ci] = True
        n, out = len(chains[ci]["a"]), []
        if chains[ci]["free"][1] and not chains[ci]["free"][0]:
            span(ci, n - 1, 0, out)
        else:
            span(ci, 0, n - 1, out)
        if len(out) > 1:
            blocks.append(out)
    if LETTER_LOG is not None:
        LETTER_LOG.append(dict(off=off, chains=chains, at=dict(at), blocks=blocks, tops=tops))
    if not tops:
        return None
    cov = np.zeros(m.shape, np.uint8)
    for b in tops:
        if len(b) > 1:
            cv2.polylines(cov, [np.round(np.array(b) * PPM - shift).astype(np.int32)], False, 1, thickness=int(0.5 * PPM))
    miss = ndi.binary_opening(m & (cov == 0), iterations=int(0.25 * PPM)).sum() / max(1, m.sum())
    spill = ((cov > 0) & ~ndi.binary_dilation(m, iterations=int(0.6 * PPM))).sum() / max(1, m.sum())
    if LETTER_LOG is not None:
        LETTER_LOG[-1].update(miss=float(miss), spill=float(spill))
    if miss > LETTER_MISS or spill > LETTER_SPILL:
        return None
    return uncovered_patches(m, tops, fab, off) + blocks

