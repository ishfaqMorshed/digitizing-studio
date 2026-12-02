#!/usr/bin/env python3
"""Builds engines/x-fills/digitize.py from engines/baseline/digitize.py by applying the experimental
changes. Every change is behind a flag read from the environment variable XFILLS (comma list), so
one engine file can be benchmarked with each change on its own:
  order  - tatami sections stitched leaves-first, so travel runs go through area not yet filled
  lap    - under-lap of a fill beneath a later line is capped at the middle of that line
  lap2   - (with lap) the cap applies only under lines at least 0.9 mm wide
  nostack- blob satin: pull compensation is not added on a side already grown under a later colour
  blob   - blob satin refused when its longest stitch (with pull) would exceed 7 mm -> tatami
  angle  - tatami angle chosen per shape (fewest sections / least edge parallel to the rows)
  gangle - one tatami angle per pass, chosen by cost (fewest sections, least edge along the rows), 30 deg from the previous pass
  tpull  - tatami top rows extended 0.2 mm at both ends (pull compensation for fills)
  ppull  - blob satin pull compensation scaled to the column width (0.10 mm + 10% of width, capped at the fabric value)
"""
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
src = (ROOT / "engines" / "baseline" / "digitize.py").read_text()


def rep(old, new, count=1):
    global src
    assert src.count(old) == count, (src.count(old), old[:60])
    src = src.replace(old, new)


rep('''sys.setrecursionlimit(10000)
''', '''sys.setrecursionlimit(10000)
import os
X = {v for v in os.environ.get("XFILLS", "").split(",") if v}
''')

# ---------------------------------------------------------------- order: leaves-first sections
rep('''    blocks, cur, pos = [], [], (rot(start) if start else None)
    remaining = list(range(len(sections)))
    while remaining:
''', '''    blocks, cur, pos = [], [], (rot(start) if start else None)
    remaining = list(range(len(sections)))
    plan = plan_sections(sections, pos) if ("order" in X and mark and len(sections) > 1) else None
    if plan is not None:
        for i, top, pint in plan:
            s = sections[i]
            r = s[0] if top else s[-1]
            left = True if pos is None else dist(pos, (r[2], r[1])) <= dist(pos, (r[3], r[1]))
            if pint is not None:                    # finish on the side that opens into the parent
                e = s[-1] if top else s[0]          # the row stitched last
                gap = lambda x: max(pint[0] - x, 0.0, x - pint[1])
                if abs(gap(e[2]) - gap(e[3])) > 0.5:
                    left = gap(e[2]) < gap(e[3])
            pts = unrot(section_points(s, L, top, left))
            if cur:
                link = router.route(cur[-1], pts[0])
                if link is None:
                    blocks.append(cur)
                    cur = []
                else:
                    cur.extend(link[:-1])
            cur.extend(pts)
            router.mark(pts)
            pos = rot(cur[-1])
        remaining = []
    while remaining:
''')
rep('''def fill_points(poly, angle, spacing, L, start, router, mark=False):
''', '''def plan_sections(sections, pos, root=None):
    """Stitch order for the sections of one fill: a depth-first walk of the section graph, each
    section stitched only after everything beyond it (leaves first) and finishing on the side that
    touches its parent. Every travel run then crosses area that is still unstitched, so the rows
    that follow cover it. Returns [(section index, from_top, x-range of the parent's adjoining row)]."""
    n = len(sections)
    adj = [[] for _ in range(n)]                    # (neighbour, True if the neighbour lies above)
    first = {}
    for i, s in enumerate(sections):
        first.setdefault(s[0][0], []).append(i)
    for i, s in enumerate(sections):
        k, _, x0, x1 = s[-1]
        for j in first.get(k + 1, []):
            _, _, a0, a1 = sections[j][0]
            if a0 < x1 and x0 < a1:
                adj[i].append((j, False))           # j is below i
                adj[j].append((i, True))            # i is above j
    def near(i):
        if pos is None:
            return 0.0
        s = sections[i]
        return min(dist(pos, (r[c], r[1])) for r in (s[0], s[-1]) for c in (2, 3))
    if root is None and pos is not None and "far" not in X:
        # try every section as the one stitched last; keep the plan that starts nearest to where we are
        best = None
        for r0 in range(n):
            plan = plan_sections(sections, pos, r0)
            i, top, _ = plan[0]
            row = sections[i][0] if top else sections[i][-1]
            d = min(dist(pos, (row[2], row[1])), dist(pos, (row[3], row[1])))
            if best is None or d < best[0]:
                best = (d, plan)
        return best[1]
    seen, out = set(), []
    todo = sorted(range(n), key=near, reverse="far" in X)
    if root is not None:
        todo = [root] + [i for i in todo if i != root]
    for root in todo:
        if root in seen:
            continue
        # iterative depth-first walk; post-order
        stack = [(root, None, iter(sorted(adj[root], key=lambda e: near(e[0]))))]
        seen.add(root)
        while stack:
            i, above, it = stack[-1]
            for j, j_above in it:
                if j not in seen:
                    seen.add(j)
                    # j's parent is i: i lies above j exactly when j is below i
                    prow = sections[i][0] if j_above else sections[i][-1]     # parent's row next to j
                    stack.append((j, (not j_above, (prow[2], prow[3])), iter(sorted(adj[j], key=lambda e: near(e[0])))))
                    break
            else:
                stack.pop()
                if above is None:
                    top = True if pos is None else (dist(pos, (sections[i][0][2], sections[i][0][1]))
                                                    <= dist(pos, (sections[i][-1][2], sections[i][-1][1])))
                    out.append((i, top, None))
                else:
                    out.append((i, not above[0], above[1]))   # parent above -> start at the bottom, finish at the top
    return out


def fill_points(poly, angle, spacing, L, start, router, mark=False):
''')

# ---------------------------------------------------------------- tpull: row ends extended
rep('''    rp = affinity.rotate(poly, -angle, origin=(0, 0))
    sections = [s for s in build_sections(row_segments(rp, spacing)) if s]
    rot = lambda p:''', '''    rp = affinity.rotate(poly, -angle, origin=(0, 0))
    rows = row_segments(rp, spacing)
    if "tpull" in X and mark:
        c = 0.2
        rows = [(k, y, [(a - c, b + c) for a, b in segs]) for k, y, segs in rows]
    sections = [s for s in build_sections(rows) if s]
    rot = lambda p:''')

# ---------------------------------------------------------------- blob: no stitch over 7 mm; nostack
rep('''def blob_satin(poly, fab):
''', '''def blob_satin(poly, fab, core=None):
''')
rep('''    pull = fab["pull"]
    spans = [(y, s[0][0], s[-1][1]) for _, y, s in rows]
''', '''    pull = fab["pull"]
    spans = [(y, s[0][0], s[-1][1]) for _, y, s in rows]
    if "ppull" in X:                                # pull grows with stitch length: narrow columns need less
        pull = min(pull, 0.10 + 0.10 * float(np.median([x1 - x0 for _, x0, x1 in spans])))
    if "blob" in X and max(x1 - x0 for _, x0, x1 in spans) + 2 * pull > 7.0:
        return None
    pl = pr = None
    if "nostack" in X and core is not None:
        # pull compensation only where the edge is this shape's own edge; where the shape was
        # already grown under a later colour, extend to whichever is further, never both
        rc = affinity.rotate(core, -ang, origin=(0, 0))
        crow = {k: s for k, _, s in row_segments(rc, fab["spacing"] / 2, 0.05) if s}
        pl, pr = [], []
        for k, y, s in rows:
            cs = crow.get(k)
            gl = (cs[0][0] - s[0][0]) if cs else pull
            gr = (s[-1][1] - cs[-1][1]) if cs else pull
            pl.append(max(0.0, pull - max(gl, 0.0)))
            pr.append(max(0.0, pull - max(gr, 0.0)))
''')
rep('''    top = [((x0 - pull) if n % 2 == 0 else (x1 + pull), y) for n, (y, x0, x1) in enumerate(spans[::-1])]
''', '''    if pl is not None:
        top = [((x0 - a) if n % 2 == 0 else (x1 + b), y) for n, ((y, x0, x1), a, b) in enumerate(zip(spans[::-1], pl[::-1], pr[::-1]))]
    else:
        top = [((x0 - pull) if n % 2 == 0 else (x1 + pull), y) for n, (y, x0, x1) in enumerate(spans[::-1])]
''')

# ---------------------------------------------------------------- lap / angle / nostack in stitch_colour
rep('''            grown = (cv2.dilate(m.astype(np.uint8), ker) > 0) & (m | later[sl])
            blocks = []
            for poly in mask_to_polys(grown, off):
                if poly.area < 0.25:
                    continue
                b = blob_satin(poly, fab) if c["area"] < 120 else None
                blocks.extend(b or tatami(poly, angle, fab))
''', '''            grown = (cv2.dilate(m.astype(np.uint8), ker) > 0) & (m | later[sl])
            if "lap" in X:
                # under a later LINE, stop at the middle of the line (plus 0.1 mm): the fill on the
                # other side does the same, so one layer lies under the line instead of two
                d_own = ndi.distance_transform_edt(~m)
                d_far = ndi.distance_transform_edt(m | later[sl])
                if "lap2" in X:                     # ...but only under lines wide enough to be stitched as satin;
                    # a hairline (run stitch) hides nothing, so the fills must still meet underneath it
                    grown &= m | (d_own <= d_far + 0.1 * PPM) | (d_own + d_far < 0.9 * PPM)
                else:
                    grown &= m | (d_own <= d_far + 0.1 * PPM)
            core = mask_to_polys(m, off) if "nostack" in X else None
            blocks = []
            for poly in mask_to_polys(grown, off):
                if poly.area < 0.25:
                    continue
                cp = None
                if core:
                    hit = [q for q in core if q.intersects(poly)]
                    cp = unary_union(hit) if hit else None
                b = blob_satin(poly, fab, cp) if c["area"] < 120 else None
                blocks.extend(b or tatami(poly, best_angle(poly, angle, fab) if ("angle" in X and c["med"] < 90) else angle, fab))
''')
rep('''def stitch_colour(comps, later, fab, angle, warnings, name, text_reset=False):
''', '''def best_angle(poly, angle, fab):
    """Fill angle for one shape: the pass angle unless another one cuts the shape into clearly fewer
    sections and leaves less of its edge running along the stitch rows (where rows end in steps)."""
    def cost(a):
        rp = affinity.rotate(poly, -a, origin=(0, 0))
        nsec = len([s for s in build_sections(row_segments(rp, fab["fill"])) if s])
        par = 0.0
        for ring in [poly.exterior] + list(poly.interiors):
            cc = np.array(ring.coords)
            d = np.diff(cc, axis=0)
            rel = (np.degrees(np.arctan2(d[:, 1], d[:, 0])) - a) % 180
            par += np.hypot(d[:, 0], d[:, 1])[np.minimum(rel, 180 - rel) < 20].sum()
        return nsec + 0.15 * par
    cands = [angle] + [angle + d for d in (30, -30, 60, -60, 90)]
    costs = [cost(a) for a in cands]
    best = int(np.argmin(costs))
    return cands[best] if costs[best] < 0.8 * costs[0] else angle


def stitch_colour(comps, later, fab, angle, warnings, name, text_reset=False):
''')
rep('''                if cur:
                    link = router.route(cur[-1], b[0])
                    if link is None:
                        blocks.append(cur)
                        cur = []
                    else:
                        cur.extend(link[:-1])
                cur.extend(b)
        if cur:
            blocks.append(cur)
    return blocks
''', '''                if cur:
                    if "order" in X:                 # this link is stitched BEFORE the rows of `b`: route it as such
                        keep, router.filled = router.filled, np.zeros_like(router.filled)
                        link = router.route(cur[-1], b[0])
                        router.filled = keep
                    else:
                        link = router.route(cur[-1], b[0])
                    if link is None:
                        blocks.append(cur)
                        cur = []
                    else:
                        cur.extend(link[:-1])
                cur.extend(b)
        if cur:
            blocks.append(cur)
    return blocks
''')
rep('''    r = int(round(fab["overlap"] * PPM))
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    items = []
    for c in comps:
''', '''    r = int(round(fab["overlap"] * PPM))
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    items = []
    if "gangle" in X:
        # one fill angle for the whole pass (lettering must not change direction letter to letter),
        # chosen for fewest sections and least edge running along the rows; at least 30 degrees away
        # from the previous pass so neighbouring colours still catch the light differently
        polys = []
        for c in comps:
            if not c["stroke"] and c["med"] < 90 and c["area"] >= 15:
                off = (c["sl"][0].start, c["sl"][1].start)
                polys += [q for q in mask_to_polys(c["m"], off) if q.area >= 15]
        if polys:
            def cost(a):
                tot = 0.0
                for q in polys:
                    rp = affinity.rotate(q, -a, origin=(0, 0))
                    tot += len([s for s in build_sections(row_segments(rp, fab["fill"])) if s])
                    for ring in [q.exterior] + list(q.interiors):
                        cc = np.array(ring.coords)
                        d = np.diff(cc, axis=0)
                        rel = (np.degrees(np.arctan2(d[:, 1], d[:, 0])) - a) % 180
                        tot += 0.15 * np.hypot(d[:, 0], d[:, 1])[np.minimum(rel, 180 - rel) < 20].sum()
                return tot
            prev = LAST_ANGLE[0]
            sep = lambda a: prev is None or min((a - prev) % 180, (prev - a) % 180) >= 30
            cands = [a for a in range(-75, 91, 15) if sep(a)]
            angle = min(cands, key=cost)
            LAST_ANGLE[0] = angle
    for c in comps:
''')
rep('''X = {v for v in os.environ.get("XFILLS", "").split(",") if v}
''', '''X = {v for v in os.environ.get("XFILLS", "").split(",") if v}
LAST_ANGLE = [None]
''')
rep('''    passes = build_passes(comps)
    # holes stay open''', '''    LAST_ANGLE[0] = None
    passes = build_passes(comps)
    # holes stay open''')
(ROOT / "engines" / "x-fills" / "digitize.py").write_text(src)
print("written", len(src.splitlines()), "lines")
