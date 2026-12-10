#!/usr/bin/env python3
"""No connecting run on top of a finished fill (9 Dec 2026). Applies to an engine that has make_fringe.py.

    .venv/bin/python diag/h2h/lead/make_ontop.py <source digitize.py> <target digitize.py>

Why. A tatami fill is stitched section by section, and the thread travels from the end of one section to the
start of the next inside the shape. plan_sections() orders the sections so that this run crosses area that is
still empty and the rows that follow cover it. That holds inside one tree of sections. A fill often has parts
that no row joins to the rest (a tip beyond a neck too thin for a stitch, a sliver of a rim that runs along the
rows); each is a tree of its own, and they were stitched after the body, reached over rows that were already
there. Such a run lies on top of the fill, across its rows, in full view.
Measured on the installed engine: the duck at 70 mm 79 mm of such thread in 6 places (a line across the yellow
face in the thread preview), at 90 mm 116 mm, the sharp 60 mm copy 337 mm, the bear at 100 mm 59 mm; simple
logos none. With the edge fix (make_fringe.py) the duck's black ground at 70 mm ended with one more, 100 mm long.

What.
  - plan_sections(): the parts of a fill are stitched small ones first, the largest last, each from where the
    one before ended. The runs between them then lie under rows still to come, like every other run of the fill.
    A fill that is one part (most are) is planned exactly as before.
  - Router.route(): a run that would still lie on finished rows for more than ONTOP_MAX (6 mm, the measure the
    Linker uses between objects) is not made: the fill ends its block there (a trim) and starts the next
    section afresh. Short hops from a section to its neighbour (nearly all are under 4 mm) stay.
  - tatami(): the blocks of the top layer are joined as fill_points() left them. Before, tatami() tried every
    such join a second time as if nothing had been stitched yet, which would have put the run straight back.
Underlay is not touched (its runs are covered by the top layer), nor is anything but fills.
The trim alone (first trial) cost the duck 3 to 16 more trims a size; the order is what removes the runs.
How it was checked: DIGITIZING_RULES.md, section 13.
"""
import sys
from pathlib import Path

src = Path(sys.argv[1]).read_text()


def rep(old, new, count=1):
    global src
    assert src.count(old) == count, (src.count(old), old[:90])
    src = src.replace(old, new)


rep('''class Router:
    """Finds a travel path that stays inside a shape, so connecting runs get covered."""
''', '''ONTOP_MAX = 6.0     # mm: a connecting run inside a fill may lie on rows already stitched for at most this length; a longer
                    # one would show across the fill, so the thread is trimmed instead (Linker.MAX_OWN_MM, between objects)


class Router:
    """Finds a travel path that stays inside a shape, so connecting runs get covered."""
''')

rep('''        path = np.array(path)
        if (self.mask[path[:, 0], path[:, 1]] == 0).sum() > 4:
            return None
        mm = np.stack([path[:, 1] / RPPM + self.ox, path[:, 0] / RPPM + self.oy], axis=1)
''', '''        path = np.array(path)
        if (self.mask[path[:, 0], path[:, 1]] == 0).sum() > 4:
            return None
        step = np.r_[0.0, np.hypot(*np.diff(path, axis=0).T)] / RPPM
        if float(step[self.filled[path[:, 0], path[:, 1]] > 0].sum()) > ONTOP_MAX:
            return None                              # it would lie on finished rows, in full view: a trim instead
        mm = np.stack([path[:, 1] / RPPM + self.ox, path[:, 0] / RPPM + self.oy], axis=1)
''')

rep('''    if root is None and pos is not None:
        # try every section as the one stitched last; keep the plan that starts nearest to where we are
        best = None
''', '''    if root is None and pos is not None:
        # parts that no row joins to the rest (a tip beyond a neck too thin for a stitch): the small ones first and
        # the largest last, each from where the one before ended, so the runs between them lie under rows to come
        part, parts = [-1] * n, []
        for s0 in range(n):
            if part[s0] >= 0:
                continue
            part[s0], members, stack = len(parts), [], [s0]
            while stack:
                i = stack.pop()
                members.append(i)
                for j, _ in adj[i]:
                    if part[j] < 0:
                        part[j] = len(parts)
                        stack.append(j)
            parts.append(sorted(members))
        if len(parts) > 1:
            rest = sorted(parts, key=lambda c: sum(r[3] - r[2] for i in c for r in sections[i]))
            main, out, p = rest.pop(), [], pos
            while main is not None:
                if rest:
                    c = min(rest, key=lambda c: min(dist(p, (r[x], r[1])) for i in c for r in (sections[i][0], sections[i][-1]) for x in (2, 3)))
                    rest.remove(c)
                else:
                    c, main = main, None
                out += [(c[i], top, pint) for i, top, pint in plan_sections([sections[i] for i in c], p)]
                i, top, _ = out[-1]
                r = sections[i][-1] if top else sections[i][0]         # the row stitched last
                p = ((r[2] + r[3]) / 2, r[1])
            return out
        # try every section as the one stitched last; keep the plan that starts nearest to where we are
        best = None
''')

rep('''        cur = []
        for n, part in enumerate(seq + [None]):
            if part is None:                                # top layer, started where the underlay ended
                part = fill_points(p, angle, spacing, FILL_STITCH, cur[-1] if cur else None, router, True)
            for b in part:
                if not b:
                    continue
                if cur:                              # this link is stitched BEFORE the rows of `b`: route it as such
                    keep, router.filled = router.filled, np.zeros_like(router.filled)
                    link = router.route(cur[-1], b[0])
                    router.filled = keep
                    if link is None:
''', '''        cur = []
        for n, part in enumerate(seq + [None]):
            top = part is None
            if top:                                         # top layer, started where the underlay ended
                part = fill_points(p, angle, spacing, FILL_STITCH, cur[-1] if cur else None, router, True)
            first = True
            for b in part:
                if not b:
                    continue
                if cur:                              # this link is stitched BEFORE the rows of `b`: route it as such
                    link = None                      # ... but between two blocks of the top layer fill_points() cut the
                    if first or not top:             # thread itself (the way on lies over finished rows): it stays cut
                        keep, router.filled = router.filled, np.zeros_like(router.filled)
                        link = router.route(cur[-1], b[0])
                        router.filled = keep
                    if link is None:
''')

rep('''                    else:
                        cur.extend(link[:-1])
                cur.extend(b)
        if cur:
            blocks.append(cur)
    return blocks
''', '''                    else:
                        cur.extend(link[:-1])
                cur.extend(b)
                first = False
        if cur:
            blocks.append(cur)
    return blocks
''')

Path(sys.argv[2]).write_text(src)
print("written", sys.argv[2])
