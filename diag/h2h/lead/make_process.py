#!/usr/bin/env python3
"""The design-making process, recorded: every element (one shape of one thread) with its exact outline traced from the
vector, its stitches tagged outline run / underlay / top / travel, and how accurately its stitched edge follows that
outline. Written to <out>_elements.json for the app's process view; the stitch plan and machine files are not touched
by the recording. Also: outline first for more element types (small fills, satin columns from 2 mm, small satin shapes).

    .venv/bin/python diag/h2h/lead/make_process.py <source digitize.py> <target digitize.py>
"""
import sys
from pathlib import Path

src = Path(sys.argv[1]).read_text()


def rep(old, new, count=1):
    global src
    assert src.count(old) == count, (src.count(old), old[:90])
    src = src.replace(old, new)


# ------------------------------------------------------------------ outline first for more element types
rep('''EDGE_RUN_MIN = 6.0      # mm2: every fill this big or bigger starts with a run just inside its outline and round its holes''',
    '''EDGE_RUN_MIN = 2.0      # mm2: every fill this big or bigger starts with a run just inside its outline and round its holes''')
rep('''EDGE_WALK_MIN = 3.0     # mm: a satin column this wide or wider gets an edge walk along both sides before its zig-zag''',
    '''EDGE_WALK_MIN = 2.0     # mm: a satin column this wide or wider gets an edge walk along both sides before its zig-zag
                        # (narrower columns have no room for two runs: they start with a run along their centre)''')
rep('''EDGE_WALK_INSET = 0.4   # mm inside each edge of the column''', '''EDGE_WALK_INSET = 0.4   # mm inside each edge of the column
OUTLINE_SCALE = 4       # an element's outline is traced from the vector drawn at this many times the working grid (1/64 mm)
OUTLINE_TOL = 0.3       # mm: an outline is accurate where the stitched edge lies within this of it (the match report's tolerance)
OUTLINE_STEP = 0.1      # mm between the points an outline is checked at
SATIN_KINDS = ("satin column", "letter", "keyline")   # elements whose top stitches are satin (pull-compensated)
SATIN_SEW_MIN = 0.6     # mm: shorter stitches in a satin element are turns and moves, not stitches across the column
STAGES = ("outline", "underlay", "top", "travel")      # what each needle point of an element is for
PENDING, TAGS, ELEMENTS, EL_OPEN = {}, {}, [], [None, 0, None]   # the process record of the current digitize() call''')

# ------------------------------------------------------------------ recording helpers
rep('''def tatami(poly, angle, fab, on_top=False):''', '''def _key(p):
    return (round(float(p[0]), 5), round(float(p[1]), 5))


def stage_mark(pts, stage):
    """Record that these needle points are an outline run (0) or underlay (1); whatever else an element sews is its top."""
    for p in pts:
        PENDING[_key(p)] = stage
    return pts


def el_open(c, name, start):
    """An element (one shape, as stitch_colour stitches it) begins; its blocks are items[start:] when it closes."""
    kind = ("keyline" if c.get("band") else "ground fill" if c.get("ground") else "letter" if c.get("whole")
            else "satin column" if c.get("stroke") else "fill")
    ELEMENTS.append(dict(m=c.get("m"), sl=c.get("sl"), name=name, kind=kind))
    PENDING.clear()
    EL_OPEN[:] = [len(ELEMENTS) - 1, start, c]


def el_close(items):
    k, start, c = EL_OPEN
    if k is None:
        return
    if c.get("small"):
        ELEMENTS[k]["kind"] = "small lettering"
    for blocks in items[start:]:
        for b in blocks:
            st = [PENDING.pop(_key(p), None) for p in b]
            nxt = None                               # an unmarked point before a marked one is a link into that run:
            for i in range(len(b) - 1, -1, -1):      # top stitching always comes after an element's runs
                if st[i] is None:
                    st[i] = nxt if nxt is not None else 2
                else:
                    nxt = st[i]
            for p, x in zip(b, st):
                TAGS[_key(p)] = (k, x)
    EL_OPEN[:] = [None, 0, None]


def tag_blocks(cleaned):
    """Final blocks of one colour (split_long applied, exactly as before) with their process tags: per block a
    run-length list [[first point, element, stage], ...]. Points no element sewed are travel between them."""
    blocks, tags = [], []
    for c in cleaned:
        t = [TAGS.get(_key(p)) for p in c]
        known = [i for i, x in enumerate(t) if x is not None]
        for i, x in enumerate(t):
            if x is None:
                prev = max((j for j in known if j < i), default=None)
                nxt = min((j for j in known if j > i), default=None)
                src = prev if prev is not None else nxt
                t[i] = (t[src][0] if src is not None else -1, 3)
        s = split_long(c)
        full, j = [], 0
        for p in s:                                  # split_long keeps the original points and inserts new ones
            if j < len(c) and p is c[j]:
                full.append(t[j])
                j += 1
            else:
                full.append(t[min(j, len(t) - 1)])   # an inserted point belongs to the stitch it divides
        rle = []
        for i, x in enumerate(full):
            if not rle or (rle[-1][1], rle[-1][2]) != x:
                rle.append([i, int(x[0]), int(x[1])])
        blocks.append(s)
        tags.append(rle)
    return blocks, tags


def tatami(poly, angle, fab, on_top=False):''')

# ------------------------------------------------------------------ stage marks in the generators
rep('''                for ring in [q.exterior] + [r for r in q.interiors if Polygon(r).area > 1.0]:
                    seq.append([run_points(list(ring.coords), 2.0)])''',
    '''                for ring in [q.exterior] + [r for r in q.interiors if Polygon(r).area > 1.0]:
                    seq.append([stage_mark(run_points(list(ring.coords), 2.0), 0)])''')
rep('''                    seq.append([run_points(list(ring.coords), EDGE_RUN_STITCH)])''',
    '''                    seq.append([stage_mark(run_points(list(ring.coords), EDGE_RUN_STITCH), 0)])''')
rep('''                seq.append(fill_points(q, angle + 45, UNDERLAY_SPACING, UNDERLAY_STITCH, None, router))''',
    '''                seq.append([stage_mark(b, 1) for b in fill_points(q, angle + 45, UNDERLAY_SPACING, UNDERLAY_STITCH, None, router)])''')
rep('''    def out_pass(a):
        if as_run or fine:
            return run_points(a, 1.0)
        if 2 * float(np.median(a[:, 2])) >= EDGE_WALK_MIN:                   # edge walk, then zig-zag
            return edge_walk(a) + satin_along(a, 3.0, 0, 0.6)
        if 2 * float(np.median(a[:, 2])) > 1.6:
            return run_points(a, 2.0)[:1] + satin_along(a, 3.0, 0, 0.6)     # zigzag underlay
        return run_points(a, 2.0)                                           # centre-run underlay''',
    '''    def out_pass(a):
        if as_run or fine:
            return stage_mark(run_points(a, 1.0), 1)
        if 2 * float(np.median(a[:, 2])) >= EDGE_WALK_MIN:                   # edge walk, then zig-zag
            return stage_mark(edge_walk(a), 0) + stage_mark(satin_along(a, 3.0, 0, 0.6), 1)
        if 2 * float(np.median(a[:, 2])) > 1.6:
            return stage_mark(run_points(a, 2.0)[:1] + satin_along(a, 3.0, 0, 0.6), 1)     # zigzag underlay
        return stage_mark(run_points(a, 2.0), 1)                                           # centre-run underlay''')
rep('''        if 2 * float(np.median(seg[:, 2])) >= EDGE_WALK_MIN:                 # edge walk, then zig-zag
            return edge_walk(seg) + satin_along(seg, 3.0, 0, 0.6)
        if 2 * float(np.median(seg[:, 2])) > 1.6:
            return run_points(seg, 2.0)[:1] + satin_along(seg, 3.0, 0, 0.6)     # zigzag
        return run_points(seg, 2.0)''',
    '''        if 2 * float(np.median(seg[:, 2])) >= EDGE_WALK_MIN:                 # edge walk, then zig-zag
            return stage_mark(edge_walk(seg), 0) + stage_mark(satin_along(seg, 3.0, 0, 0.6), 1)
        if 2 * float(np.median(seg[:, 2])) > 1.6:
            return stage_mark(run_points(seg, 2.0)[:1] + satin_along(seg, 3.0, 0, 0.6), 1)     # zigzag
        return stage_mark(run_points(seg, 2.0), 1)''')
rep('''                out.extend(corner_run(fwd[:, :2], step))
                dfs(other, out)''', '''                out.extend(stage_mark(corner_run(fwd[:, :2], step), 1))
                dfs(other, out)''')
rep('''    pts = under + top
    return [[tuple(p) for p in affinity.rotate(LineString(pts), ang, origin=(0, 0)).coords]]''',
    '''    pts = under + top
    out = [tuple(p) for p in affinity.rotate(LineString(pts), ang, origin=(0, 0)).coords]
    stage_mark(out[:len(under)], 1)
    edge = []
    if min(e1, e2) >= EDGE_WALK_MIN:                 # outline first: a run just inside the shape's edge
        inner = polys_of(poly.buffer(-EDGE_WALK_INSET))
        if inner:
            edge = stage_mark(run_points(list(max(inner, key=lambda g: g.area).exterior.coords), EDGE_RUN_STITCH), 0)
    return [edge + out]''')

# ------------------------------------------------------------------ elements open and close in stitch_colour
rep('''    items, small_seen = [], []
    for c in comps:''', '''    items, small_seen = [], []
    for c in comps:
        el_close(items)
        el_open(c, name, len(items))''')
rep('''    if small_seen:                                   # one warning for all the small lettering of this colour''',
    '''    el_close(items)
    if small_seen:                                   # one warning for all the small lettering of this colour''')

# ------------------------------------------------------------------ the vector, with each shape's box (fast windows)
rep('''        kept.append((fi, rings, si, sw))
    VECTOR.clear()
    VECTOR.update(shapes=kept, x0=x0, y0=y0, k=k, pad=pad * PPM, remap=None)''',
    '''        kept.append((fi, rings, si, sw))
    boxes = []                                      # each shape's box on the working grid, its stroke included
    for fi, rings, si, sw in kept:
        q = np.vstack(rings)
        g = sw * k / 2 + 2
        boxes.append(((q[:, 0].min() - x0) * k + pad * PPM - g, (q[:, 1].min() - y0) * k + pad * PPM - g,
                      (q[:, 0].max() - x0) * k + pad * PPM + g, (q[:, 1].max() - y0) * k + pad * PPM + g))
    VECTOR.clear()
    VECTOR.update(shapes=kept, boxes=boxes, x0=x0, y0=y0, k=k, pad=pad * PPM, remap=None)''')
rep('''    remap = v["remap"]
    for fi, rings, si, sw in v["shapes"]:
        if fi is not None:''', '''    remap = v["remap"]
    r1, c1 = sl[0].stop, sl[1].stop
    for (fi, rings, si, sw), (bx0, by0, bx1, by1) in zip(v["shapes"], v.get("boxes") or [(-1e9, -1e9, 1e9, 1e9)] * len(v["shapes"])):
        if bx1 < c0 - 1 or bx0 > c1 + 1 or by1 < r0 - 1 or by0 > r1 + 1:
            continue                                 # this shape paints nothing in the window
        if fi is not None:''')

# ------------------------------------------------------------------ record per digitize() call
rep('''    warnings, notes = set(), []''', '''    warnings, notes = set(), []
    PENDING.clear(); TAGS.clear(); ELEMENTS.clear(); EL_OPEN[:] = [None, 0, None]''')
rep('''    sequence, seq_ci, pos = [], [], None''', '''    sequence, seq_ci, pos, seq_tags = [], [], None, []''')
rep('''        items = stitch_colour(pcomps, later, fab, angle, warnings, name, bool(text), ctx)
        blocks, pos = order_items(items, pos)''', '''        e0 = len(ELEMENTS)
        items = stitch_colour(pcomps, later, fab, angle, warnings, name, bool(text), ctx)
        blocks, pos = order_items(items, pos)''')
rep('''        blocks = [split_long(c) for c in (clean_block(b) for b in blocks) if len(c) > 1]   # no one-point blocks, no stitch over SPLIT_LEN
        if not blocks:
            continue
        sequence.append((pal[ci], name, blocks))
        seq_ci.append(thr(ci))''', '''        blocks, tags = tag_blocks([c for c in (clean_block(b) for b in blocks) if len(c) > 1])   # no one-point blocks, no stitch over SPLIT_LEN
        if not blocks:
            continue
        for rec in ELEMENTS[e0:]:
            rec.update(seq=len(sequence), label=ci, thread=thr(ci))
        sequence.append((pal[ci], name, blocks))
        seq_ci.append(thr(ci))
        seq_tags.append(tags)''')

# ------------------------------------------------------------------ the report, after the match report
rep('''    match = match_report(target, sequence, seq_ci, pal, str(out) + "_match.png")
''', '''    match = match_report(target, sequence, seq_ci, pal, str(out) + "_match.png")
    elements, outline_acc = element_report(target, sequence, seq_ci, seq_tags, pal, thr, fab)
    Path(str(out) + "_elements.json").write_text(json.dumps(dict(centre=[float(centre[0]), float(centre[1])],
                                                                 elements=elements, tags=seq_tags, stages=list(STAGES))))
''')
rep('''                 trims=cmds.count(pe.TRIM), colours=per_colour, edge_match=match,''',
    '''                 trims=cmds.count(pe.TRIM), colours=per_colour, edge_match=match, outline_accuracy=outline_acc,''')
rep('''def machine_format(machine):''', '''def element_outline(rec, target):
    """An element's outline: the part of the artwork in its thread colour that the element covers, traced from the
    vector at OUTLINE_SCALE times the working grid (1/64 mm). Where the shape meets another colour or the fabric this
    is the artwork's own edge; where it meets a sibling piece of its own colour, the seam between them. A key line or a
    fill that reaches under a neighbour sewn later is judged by its visible artwork only, not by the hidden overlap.
    Rings in mm, outer rings and holes."""
    m, sl = rec.get("m"), rec.get("sl")
    if m is None or sl is None or not m.any():
        return [], None
    L = rec.get("thread", rec.get("label"))          # a ground's label is not in the artwork: its thread colour is
    art = (target[sl] == L) & m
    if art.sum() < 4:
        return [], None
    S = OUTLINE_SCALE
    hi = vector_window(sl, S)
    if hi is None:
        return [], None
    up = cv2.resize(art.astype(np.uint8), (hi.shape[1], hi.shape[0]), interpolation=cv2.INTER_NEAREST)
    near = cv2.dilate(up, np.ones((2 * S + 1, 2 * S + 1), np.uint8)) > 0
    mk = (hi == L) & near
    if mk.sum() < 0.5 * up.sum():                    # the vector has another colour here: keep the artwork map's shape
        mk = up > 0
    r0, c0 = sl[0].start, sl[1].start
    cnts, _ = cv2.findContours(mk.astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    rings = []
    for cnt in cnts:
        if len(cnt) < 6:
            continue
        a = cv2.approxPolyDP(cnt, 1.0, True).reshape(-1, 2).astype(float)
        if len(a) >= 3:
            rings.append([((c0 + x / S) / PPM, (r0 + y / S) / PPM) for x, y in a])
    return rings, (mk, r0, c0)


def sewn_width(L, fab):
    """How much of a satin stitch of length L (mm) the fabric takes back on each side: the pull compensation
    satin_along added to it (pull_comp inverted), which the fabric pulls in again when it is sewn."""
    cap, bold = fab["pull"], fab.get("bold", 0.0)
    w = (L - 2 * bold) / (1 + 2 * PULL_FRAC)
    if PULL_FRAC * w > cap:
        w = L - 2 * (cap + bold)
    return float(np.clip((L - w) / 2, 0.0, 0.45 * L))


def element_report(target, sequence, order, seq_tags, pal, thr, fab):
    """Each element in sewing order: its outline and how accurately the stitched edge follows it. A point of the
    outline is judged where the outline is a visible edge (the colour beyond it is another thread or the fabric):
    accurate when the edge of the element's thread in the simulated stitch-out lies within OUTLINE_TOL. The
    simulation is match_report's, except that satin stitches are drawn as sewn: shorter by the pull compensation
    they were given, which the fabric takes back (as drawn, every satin edge would look that much too wide)."""
    top = np.full(target.shape, BG, np.int32)
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * int(0.2 * PPM) + 1,) * 2)
    for ci, (_, _, blocks), tags in zip(order, sequence, seq_tags):
        layer = np.zeros(target.shape, np.uint8)
        for b, rle in zip(blocks, tags):
            b = np.asarray(b, float)
            pulled = np.zeros(len(b), bool)              # top stitches of satin elements
            for j, (i0, k, st) in enumerate(rle):
                i1 = rle[j + 1][0] if j + 1 < len(rle) else len(b)
                if st == 2 and k >= 0 and ELEMENTS[k]["kind"] in SATIN_KINDS:
                    pulled[i0:i1] = True
            if not pulled.any():
                cv2.polylines(layer, [np.round(b * PPM).astype(np.int32)], False, 1, thickness=2)
                continue
            segs = []
            for i in range(len(b) - 1):
                p, q = b[i], b[i + 1]
                L = float(np.hypot(*(q - p)))
                if pulled[i + 1] and L > SATIN_SEW_MIN:
                    c = sewn_width(L, fab) * (q - p) / L
                    p, q = p + c, q - c
                segs.append(np.round(np.array([p, q]) * PPM).astype(np.int32))
            cv2.polylines(layer, segs, False, 1, thickness=2)
        top[cv2.morphologyEx(layer, cv2.MORPH_CLOSE, ker) > 0] = int(ci)
    edge_dist = {}

    def dist_to_edge(t):
        if t not in edge_dist:
            R = (top == t).astype(np.uint8)
            B = R.astype(bool) & ~(cv2.erode(R, np.ones((3, 3), np.uint8)) > 0)
            edge_dist[t] = ndi.distance_transform_edt(~B) / PPM if B.any() else np.full(top.shape, 99.0)
        return edge_dist[t]
    first, seen = [], set()                          # elements in the order their stitches start
    for tags in seq_tags:
        for rle in tags:
            for _, k, st in rle:
                if k >= 0 and k not in seen and st != 3:
                    first.append(k)
                    seen.add(k)
    H, W = target.shape
    out, n_all, n_ok = [], 0, 0
    for new, k in enumerate(first):
        rec = ELEMENTS[k]
        rings, hi = element_outline(rec, target)
        t = rec.get("thread", rec.get("label"))
        ok_n = vis_n = 0
        misses = []
        if rings and hi is not None:
            mk, r0, c0 = hi
            S = OUTLINE_SCALE
            D = dist_to_edge(t)
            for ring in rings:
                q = np.array(ring + ring[:1], float)
                seg = np.hypot(*np.diff(q, axis=0).T)
                L = float(seg.sum())
                if L < 3 * OUTLINE_STEP:
                    continue
                cum = np.concatenate([[0], np.cumsum(seg)])
                s = np.arange(0, L, OUTLINE_STEP)
                p = np.stack([np.interp(s, cum, q[:, 0]), np.interp(s, cum, q[:, 1])], axis=1)
                tg = np.roll(p, -1, axis=0) - np.roll(p, 1, axis=0)
                tg /= np.maximum(np.linalg.norm(tg, axis=1, keepdims=True), 1e-9)
                nrm = np.stack([tg[:, 1], -tg[:, 0]], axis=1)
                probe = p + nrm * 0.15                   # outward is where the element's own mask is not
                px = np.clip(np.round((probe[:, 0] * PPM - c0) * S).astype(int), 0, mk.shape[1] - 1)
                py = np.clip(np.round((probe[:, 1] * PPM - r0) * S).astype(int), 0, mk.shape[0] - 1)
                nrm[mk[py, px]] *= -1
                po = p + nrm * 0.15
                ox = np.clip(np.round(po[:, 0] * PPM).astype(int), 0, W - 1)
                oy = np.clip(np.round(po[:, 1] * PPM).astype(int), 0, H - 1)
                beyond = target[oy, ox]
                visible = np.array([b == BG or thr(int(b)) != t for b in beyond])
                cx = np.clip(np.round(p[:, 0] * PPM).astype(int), 0, W - 1)
                cy = np.clip(np.round(p[:, 1] * PPM).astype(int), 0, H - 1)
                good = D[cy, cx] <= OUTLINE_TOL
                vis_n += int(visible.sum())
                ok_n += int((visible & good).sum())
                bad = visible & ~good
                run = []
                for i in range(len(p)):                  # missed stretches as polylines, for the review view
                    if bad[i]:
                        run.append([round(float(p[i, 0]), 2), round(float(p[i, 1]), 2)])
                    elif run:
                        misses.append(run)
                        run = []
                if run:
                    misses.append(run)
        n_all += vis_n
        n_ok += ok_n
        out.append(dict(id=new + 1, seq=rec.get("seq"), name=rec["name"], kind=rec["kind"],
                        hex="#%02x%02x%02x" % tuple(int(v) for v in pal[rec["label"]]) if rec.get("label") is not None else None,
                        outline=[[[round(x, 3), round(y, 3)] for x, y in r] for r in rings],
                        accuracy=round(100.0 * ok_n / vis_n, 1) if vis_n else None, edge_mm=round(vis_n * OUTLINE_STEP, 1),
                        misses=misses[:200]))
        rec["new"] = new
    remap = {k: ELEMENTS[k]["new"] for k in first}
    for tags in seq_tags:                            # tags carry the elements' sewing-order numbers (0-based)
        for rle in tags:
            for r in rle:
                r[1] = remap.get(r[1], -1)
    judged = [e for e in out if e["accuracy"] is not None]
    acc = dict(tolerance_mm=OUTLINE_TOL, elements=len(out),
               accurate_pct=round(100.0 * n_ok / n_all, 2) if n_all else 100.0,
               elements_at_100=sum(1 for e in judged if e["accuracy"] >= 100.0),
               elements_judged=len(judged),
               worst=[dict(id=e["id"], name=e["name"], kind=e["kind"], accuracy=e["accuracy"])
                      for e in sorted(judged, key=lambda e: e["accuracy"])[:5] if e["accuracy"] < 100.0])
    return out, acc


def machine_format(machine):''')

# ------------------------------------------------------------------ holes: judged by the piece in them, not its colour
# A fill ran under every hole whose COLOUR had any later pass. On the wolf, navy has a later pass (the WOLVES outline),
# so the black fill ran under all the navy fur, which had been stitched earlier: the fur was buried under black.
rep('''        if fillable is not None and np.bincount(inside[inside >= 0]).argmax() not in fillable:
            continue''', '''        if isinstance(fillable, np.ndarray):          # the pieces stitched later: is THIS hole's detail among them?
            if fillable[sl][h].mean() < 0.5:
                continue
            h_fill = h & fillable[sl]                 # and run under those parts only: a piece in the same hole that
        elif fillable is not None and np.bincount(inside[inside >= 0]).argmax() not in fillable:   # is stitched earlier
            continue                                                                         # stays uncovered
        else:
            h_fill = h''')
rep('''        if h.sum() / PPM ** 2 < 4 or 2 * ndi.distance_transform_edt(np.pad(h, 1)).max() / PPM < 2.6:
            out[sl] |= h''', '''        if h.sum() / PPM ** 2 < 4 or 2 * ndi.distance_transform_edt(np.pad(h, 1)).max() / PPM < 2.6:
            out[sl] |= h_fill''')
rep('''            m = fill_thin_holes(m, lab[sl], fillable)''', '''            m = fill_thin_holes(m, lab[sl], fillable[sl] if isinstance(fillable, np.ndarray) else fillable)''')
rep('''    first = {}
    for n, (ci, _) in enumerate(passes):
        first.setdefault(ci, n)
    comps = analyse_all(lambda ci: {cj for cj, _ in passes[first.get(ci, len(passes)) + 1:]})
    comps = {ci: c for ci, c in comps.items() if ci in outline}
    passes = build_passes(comps)''', '''    # The order is rebuilt after the holes are filled, and it can differ from the order the decision was made on (the
    # wolf: black ran under navy fur that the rebuilt order stitches BEFORE the black, burying it). So: decide, rebuild,
    # and if a fill now runs under a piece stitched before it, decide again on the rebuilt order (at most 3 rounds).
    for _round in range(3):
        first = {}
        for n, (ci, _) in enumerate(passes):
            first.setdefault(ci, n)
        prev = passes
        comps = analyse_all(lambda ci: paste(lab.shape, [x for _, c in prev[first.get(ci, len(prev)) + 1:] for x in c]))
        comps = {ci: c for ci, c in comps.items() if ci in outline}
        passes = build_passes(comps)
        buried = 0
        for n, (ci, c) in enumerate(passes):
            before = paste(lab.shape, [x for _, cc in passes[:n] for x in cc])
            for x in c:
                over = x["m"] & (lab[x["sl"]] != ci) & (lab[x["sl"]] != BG) & before[x["sl"]]
                buried += int(over.sum())
        if buried <= 0.5 * PPM ** 2:                 # under half a mm2 of earlier stitching lies under a later fill
            break''')

Path(sys.argv[2]).write_text(src)
print("written", sys.argv[2])
