"""Build engines/x-sequencing/digitize.py from the baseline. Every change is switchable through the
SEQ_OPTS environment variable so each rule can be measured on its own; SEQ_OPTS=base reproduces the baseline."""
from pathlib import Path
src = Path("engines/baseline/digitize.py").read_text()
def rep(a, b, count=1):
    global src
    assert src.count(a) == count, (a[:60], src.count(a))
    src = src.replace(a, b)

rep("DEBUG = False\n", '''DEBUG = False

import os
SEQ = dict(cc_trim=False,   # A: explicit trim right before a colour change (baseline: True)
           snap=1.2,        # B: mm a block end may lie outside the hidden zone and still be linked (baseline: 0)
           max_mm=45.0,     # C: longest hidden travel run in mm (baseline: 15)
           todo=True,       # D: this pass's own shapes that are not stitched yet hide a travel run (baseline: False)
           order=5,         # E: look at the K nearest shapes and take one that can be reached hidden (baseline: 1)
           fold=True,       # F: wide strokes and a few stray lines of a fill colour stay in its solid pass
           strict=False,    # only shapes that really cover a run (fills, satin) count as cover
           centre=True,     # travel runs through the middle of the routing cell (baseline: its corner)
           verify=0.3,      # mm of a travel run allowed outside cover, checked on the real stitches (baseline: 0 = no check)
           late_dark=False) # EXPERIMENT: the darkest fill waits for its own outline pass (one pass of that thread, after the keylines)
BASE = dict(cc_trim=True, snap=0.0, max_mm=15.0, todo=False, order=1, fold=False, strict=False, centre=False, verify=0.0, late_dark=False)
SEGLOG = []
TRIMLOG = []


def seq_opts():
    o = dict(SEQ)
    for kv in filter(None, os.environ.get("SEQ_OPTS", "").split(",")):
        if kv == "base":
            o = dict(BASE)
            continue
        k, v = kv.split("=")
        o[k] = (v not in ("0", "False", "false")) if isinstance(SEQ[k], bool) else type(SEQ[k])(float(v))
    return o
''')

# ---------------------------------------------------------------- Linker + sequencing
start = src.index("class Linker:")
end = src.index("def write_svg(")
new_linker = '''def hides_travel(c):
    """Will the stitches of this piece cover a run laid underneath it? Fills and satin do; a run-stitched
    hairline and fine lettering do not."""
    if not c["stroke"]:
        return True
    thin = c["med"] < 0.9
    fine = thin and c["length"] < 20
    return not fine and not (c["med"] < (MIN_SATIN if fine else 0.7))


class Linker:
    """Joins shapes of one colour with a travel run instead of a trim, when the run can hide
    under something stitched later (an outline or a darker shape, or a shape of this pass that is
    still to be stitched)."""
    MAX_OWN_MM = 6.0

    def __init__(self, shape, cover, comps, o):
        self.o = o
        self.size = (shape[1] * RPPM // PPM, shape[0] * RPPM // PPM)
        small = lambda a: cv2.resize(a.astype(np.float32), self.size, interpolation=cv2.INTER_AREA) > 0.5
        cov = small(cover)
        own_full, idx = np.zeros(shape, bool), np.full(shape, -1, np.int32)
        for i, c in enumerate(comps):
            own_full[c["sl"]] |= c["m"]
            idx[c["sl"]][c["m"]] = i
        own = small(own_full) & ~cov
        self.own = ndi.binary_dilation(own, iterations=1) & ~cov      # never bridge a gap between shapes
        self.cov = cov
        self.ok_full = cover | own_full
        self.why = ""
        idx_s = cv2.resize(idx.astype(np.float32), self.size, interpolation=cv2.INTER_NEAREST).astype(np.int32)
        if (idx_s >= 0).any():
            near = ndi.distance_transform_edt(idx_s < 0, return_distances=False, return_indices=True)
            idx_s = idx_s[near[0], near[1]]
        self.idx = np.where(self.own, idx_s, len(comps))
        self.hides = np.array([hides_travel(c) for c in comps] + [False], bool)
        self.done = np.zeros(len(comps) + 1, bool)
        self._cost = None

    def mark(self, i):
        self.done[i] = True
        self._cost = None

    def cost(self):
        if self._cost is None:
            todo = (self.own & self.hides[self.idx] & ~self.done[self.idx]) if self.o["todo"] else np.zeros_like(self.own)
            hid = self.cov | todo
            d = ndi.distance_transform_edt(hid)
            self.vis = self.own & ~todo
            self._cost = np.where(hid, 1.0 + 4.0 / (d + 0.5), np.where(self.vis, 8.0, 1e4))
        return self._cost

    def snap(self, c):
        cost = self.cost()
        if cost[c] < 1e4 or self.o["snap"] <= 0:
            return c
        r = int(math.ceil(self.o["snap"] * RPPM))
        r0, c0 = max(0, c[0] - r), max(0, c[1] - r)
        ys, xs = np.nonzero(cost[r0:c[0] + r + 1, c0:c[1] + r + 1] < 1e4)
        if not len(ys):
            return c
        d2 = (ys + r0 - c[0]) ** 2 + (xs + c0 - c[1]) ** 2
        k = int(d2.argmin())
        return (int(ys[k] + r0), int(xs[k] + c0)) if d2[k] <= r * r else c

    def exposed(self, pts):
        """mm of a run (real needle points) lying outside everything that hides it; the first and last
        millimetre are the needle leaving and entering the shapes themselves and are not counted."""
        a = np.array(pts, float)
        cum = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(a, axis=0).T))])
        if cum[-1] <= 2.0:
            return 0.0
        s = np.arange(1.0, cum[-1] - 1.0, 0.1)
        x, y = np.interp(s, cum, a[:, 0]), np.interp(s, cum, a[:, 1])
        h, w = self.ok_full.shape
        ok = self.ok_full[np.clip(np.round(y * PPM).astype(int), 0, h - 1), np.clip(np.round(x * PPM).astype(int), 0, w - 1)]
        return 0.1 * float((~ok).sum())

    def route(self, a, b):
        d0 = dist(a, b)
        self.why = ""
        if d0 < 0.3:
            return [b]
        fast = self.o["snap"] > 0                   # the experimental path: skip hopeless searches, search a window
        if fast and d0 > self.o["max_mm"]:
            self.why = "further apart than the longest run allowed"
            return None
        cost = self.cost()
        h, w = cost.shape
        cell = lambda q: (int(np.clip(q[1] * RPPM, 0, h - 1)), int(np.clip(q[0] * RPPM, 0, w - 1)))
        ca, cb = self.snap(cell(a)), self.snap(cell(b))
        r0 = c0 = 0
        sub, vis = cost, self.vis
        if fast:
            m = int((math.sqrt(max(self.o["max_mm"] ** 2 - d0 ** 2, 0.0)) / 2 + 1.5) * RPPM)
            r0, r1 = max(0, min(ca[0], cb[0]) - m), min(h, max(ca[0], cb[0]) + m + 1)
            c0, c1 = max(0, min(ca[1], cb[1]) - m), min(w, max(ca[1], cb[1]) + m + 1)
            sub, vis = cost[r0:r1, c0:c1], self.vis[r0:r1, c0:c1]
        path, _ = route_through_array(sub, (ca[0] - r0, ca[1] - c0), (cb[0] - r0, cb[1] - c0), fully_connected=True, geometric=True)
        path = np.array(path)
        c = sub[path[:, 0], path[:, 1]]
        if (c >= 1e4).any():
            self.why = "no hidden path (crosses another colour or fabric)"
            return None
        if vis[path[:, 0], path[:, 1]].sum() > self.MAX_OWN_MM * RPPM:
            self.why = "more than %.0f mm on top of stitches already laid" % self.MAX_OWN_MM
            return None
        mm = (path[:, ::-1] + [c0, r0] + (0.5 if self.o["centre"] else 0.0)) / RPPM
        line = LineString(np.vstack([[a], mm, [b]])).simplify(0.25)
        if line.length > self.o["max_mm"]:
            self.why = "hidden path longer than the longest run allowed"
            return None
        if self.o["verify"] <= 0:
            return run_points(list(line.coords), 2.2)[1:]
        for step in (2.2, 1.2):                     # shorter stitches follow a bend more closely
            pts = run_points(list(line.coords), step)[1:]
            if self.exposed([a] + pts) <= self.o["verify"]:
                return pts
        self.why = "the run would show beside its cover"
        return None


def sequence_pass(items, pos, shape, comps, cover, o):
    """Order the shapes of one colour and join them. Nearest shape first; with o["order"] > 1 a shape
    among the K nearest that can be reached by a hidden run is preferred to a nearer one that needs a trim.
    items: list of (blocks, index of the piece in comps)."""
    lk = Linker(shape, cover, comps, o)
    left, out, segs = list(range(len(items))), [], []
    K = max(1, int(o["order"]))
    plen = lambda pts: sum(dist(p, q) for p, q in zip(pts, pts[1:]))
    while left:
        cand = sorted(left, key=lambda j: dist(pos, items[j][0][0][0]) if pos else 0)[:K]
        best = None
        if out and K > 1:
            for j in cand:
                link = lk.route(out[-1][-1], items[j][0][0][0])
                if link is not None:
                    L = plen([out[-1][-1]] + link)
                    if best is None or L < best[0]:
                        best = (L, j, link)
        j = best[1] if best else cand[0]
        left.remove(j)
        for bi, b in enumerate(items[j][0]):
            link = None
            if out:
                link = best[2] if (best and bi == 0) else lk.route(out[-1][-1], b[0])
            if link is None:
                if out:
                    TRIMLOG.append((dist(out[-1][-1], b[0]), lk.why or "not tried"))
                out.append(list(b))
                segs.append([("s", list(b))])
            else:
                segs[-1] += [("l", [out[-1][-1]] + list(link)), ("s", list(b))]
                out[-1] = out[-1] + link[:-1] + list(b)
        lk.mark(items[j][1])
        pos = out[-1][-1]
    return out, pos, segs


''' if False else None
src = src[:start] + '''def hides_travel(c):
    """Will the stitches of this piece cover a run laid underneath it? Fills and satin do; a run-stitched
    hairline and fine lettering do not."""
    if not c["stroke"]:
        return True
    thin = c["med"] < 0.9
    fine = thin and c["length"] < 20
    return not fine and not (c["med"] < (MIN_SATIN if fine else 0.7))


class Linker:
    """Joins shapes of one colour with a travel run instead of a trim, when the run can hide
    under something stitched later (an outline or a darker shape, or a shape of this pass that is
    still to be stitched)."""
    MAX_OWN_MM = 6.0

    def __init__(self, shape, cover, comps, o):
        self.o = o
        self.size = (shape[1] * RPPM // PPM, shape[0] * RPPM // PPM)
        small = lambda a: cv2.resize(a.astype(np.float32), self.size, interpolation=cv2.INTER_AREA) > 0.5
        cov = small(cover)
        own_full, idx = np.zeros(shape, bool), np.full(shape, -1, np.int32)
        for i, c in enumerate(comps):
            own_full[c["sl"]] |= c["m"]
            idx[c["sl"]][c["m"]] = i
        own = small(own_full) & ~cov
        self.own = ndi.binary_dilation(own, iterations=1) & ~cov      # never bridge a gap between shapes
        self.cov = cov
        self.ok_full = cover | own_full
        self.why = ""
        idx_s = cv2.resize(idx.astype(np.float32), self.size, interpolation=cv2.INTER_NEAREST).astype(np.int32)
        if (idx_s >= 0).any():
            near = ndi.distance_transform_edt(idx_s < 0, return_distances=False, return_indices=True)
            idx_s = idx_s[near[0], near[1]]
        self.idx = np.where(self.own, idx_s, len(comps))
        self.hides = np.array([hides_travel(c) for c in comps] + [False], bool)
        self.done = np.zeros(len(comps) + 1, bool)
        self._cost = None

    def mark(self, i):
        self.done[i] = True
        self._cost = None

    def cost(self):
        if self._cost is None:
            todo = (self.own & self.hides[self.idx] & ~self.done[self.idx]) if self.o["todo"] else np.zeros_like(self.own)
            hid = self.cov | todo
            d = ndi.distance_transform_edt(hid)
            self.vis = self.own & ~todo
            self._cost = np.where(hid, 1.0 + 4.0 / (d + 0.5), np.where(self.vis, 8.0, 1e4))
        return self._cost

    def snap(self, c):
        cost = self.cost()
        if cost[c] < 1e4 or self.o["snap"] <= 0:
            return c
        r = int(math.ceil(self.o["snap"] * RPPM))
        r0, c0 = max(0, c[0] - r), max(0, c[1] - r)
        ys, xs = np.nonzero(cost[r0:c[0] + r + 1, c0:c[1] + r + 1] < 1e4)
        if not len(ys):
            return c
        d2 = (ys + r0 - c[0]) ** 2 + (xs + c0 - c[1]) ** 2
        k = int(d2.argmin())
        return (int(ys[k] + r0), int(xs[k] + c0)) if d2[k] <= r * r else c

    def exposed(self, pts):
        """mm of a run (real needle points) lying outside everything that hides it; the first and last
        millimetre are the needle leaving and entering the shapes themselves and are not counted."""
        a = np.array(pts, float)
        cum = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(a, axis=0).T))])
        if cum[-1] <= 2.0:
            return 0.0
        s = np.arange(1.0, cum[-1] - 1.0, 0.1)
        x, y = np.interp(s, cum, a[:, 0]), np.interp(s, cum, a[:, 1])
        h, w = self.ok_full.shape
        ok = self.ok_full[np.clip(np.round(y * PPM).astype(int), 0, h - 1), np.clip(np.round(x * PPM).astype(int), 0, w - 1)]
        return 0.1 * float((~ok).sum())

    def route(self, a, b):
        d0 = dist(a, b)
        self.why = ""
        if d0 < 0.3:
            return [b]
        fast = self.o["snap"] > 0                   # the experimental path: skip hopeless searches, search a window
        if fast and d0 > self.o["max_mm"]:
            self.why = "further apart than the longest run allowed"
            return None
        cost = self.cost()
        h, w = cost.shape
        cell = lambda q: (int(np.clip(q[1] * RPPM, 0, h - 1)), int(np.clip(q[0] * RPPM, 0, w - 1)))
        ca, cb = self.snap(cell(a)), self.snap(cell(b))
        r0 = c0 = 0
        sub, vis = cost, self.vis
        if fast:
            m = int((math.sqrt(max(self.o["max_mm"] ** 2 - d0 ** 2, 0.0)) / 2 + 1.5) * RPPM)
            r0, r1 = max(0, min(ca[0], cb[0]) - m), min(h, max(ca[0], cb[0]) + m + 1)
            c0, c1 = max(0, min(ca[1], cb[1]) - m), min(w, max(ca[1], cb[1]) + m + 1)
            sub, vis = cost[r0:r1, c0:c1], self.vis[r0:r1, c0:c1]
        path, _ = route_through_array(sub, (ca[0] - r0, ca[1] - c0), (cb[0] - r0, cb[1] - c0), fully_connected=True, geometric=True)
        path = np.array(path)
        c = sub[path[:, 0], path[:, 1]]
        if (c >= 1e4).any():
            self.why = "no hidden path (crosses another colour or fabric)"
            return None
        if vis[path[:, 0], path[:, 1]].sum() > self.MAX_OWN_MM * RPPM:
            self.why = "more than %.0f mm on top of stitches already laid" % self.MAX_OWN_MM
            return None
        mm = (path[:, ::-1] + [c0, r0] + (0.5 if self.o["centre"] else 0.0)) / RPPM
        line = LineString(np.vstack([[a], mm, [b]])).simplify(0.25)
        if line.length > self.o["max_mm"]:
            self.why = "hidden path longer than the longest run allowed"
            return None
        if self.o["verify"] <= 0:
            return run_points(list(line.coords), 2.2)[1:]
        for step in (2.2, 1.2):                     # shorter stitches follow a bend more closely
            pts = run_points(list(line.coords), step)[1:]
            if self.exposed([a] + pts) <= self.o["verify"]:
                return pts
        self.why = "the run would show beside its cover"
        return None


def sequence_pass(items, pos, shape, comps, cover, o):
    """Order the shapes of one colour and join them. Nearest shape first; with o["order"] > 1 a shape
    among the K nearest that can be reached by a hidden run is preferred to a nearer one that needs a trim.
    items: list of (blocks, index of the piece in comps)."""
    lk = Linker(shape, cover, comps, o)
    left, out, segs = list(range(len(items))), [], []
    K = max(1, int(o["order"]))
    plen = lambda pts: sum(dist(p, q) for p, q in zip(pts, pts[1:]))
    while left:
        cand = sorted(left, key=lambda j: dist(pos, items[j][0][0][0]) if pos else 0)[:K]
        best = None
        if out and K > 1:
            for j in cand:
                link = lk.route(out[-1][-1], items[j][0][0][0])
                if link is not None:
                    L = plen([out[-1][-1]] + link)
                    if best is None or L < best[0]:
                        best = (L, j, link)
        j = best[1] if best else cand[0]
        left.remove(j)
        for bi, b in enumerate(items[j][0]):
            link = None
            if out:
                link = best[2] if (best and bi == 0) else lk.route(out[-1][-1], b[0])
            if link is None:
                if out:
                    TRIMLOG.append((dist(out[-1][-1], b[0]), lk.why or "not tried"))
                out.append(list(b))
                segs.append([("s", list(b))])
            else:
                segs[-1] += [("l", [out[-1][-1]] + list(link)), ("s", list(b))]
                out[-1] = out[-1] + link[:-1] + list(b)
        lk.mark(items[j][1])
        pos = out[-1][-1]
    return out, pos, segs


''' + src[end:]

# order_items is no longer used but left in place.
# stitch_colour: remember which piece each item came from
rep("""    items = []
    for c in comps:
        m, sl, blocks = c["m"], c["sl"], None""", """    items = []
    for ci_, c in enumerate(comps):
        m, sl, blocks = c["m"], c["sl"], None""")
rep("""        blocks = [b for b in blocks if len(b) > 1]
        if blocks:
            items.append(blocks)
    return items""", """        blocks = [b for b in blocks if len(b) > 1]
        if blocks:
            items.append((blocks, ci_))
    return items""")

# build_pattern: the colour change itself cuts the thread
rep("""def build_pattern(sequence, centre):""", """def build_pattern(sequence, centre, cc_trim=True):""")
rep("""            for x, y in pts:
                pat.stitch_abs((x - cx) * 10, (y - cy) * 10)
            pat.trim()""", """            for x, y in pts:
                pat.stitch_abs((x - cx) * 10, (y - cy) * 10)
            if cc_trim or b is not blocks[-1] or n == len(sequence) - 1:
                pat.trim()""")

# build_passes: which strokes of a fill colour really are keylines
rep("""            else:                                    # a fill colour: only long lines (keylines) go on later
                big = shapes + [x for x in strokes if x["length"] < 20 and not x["outer"]]
                own = [x for x in strokes if x["length"] >= 20 and not x["outer"]]""",
"""            else:                                    # a fill colour: only long lines (keylines) go on later
                own = [x for x in strokes if x["length"] >= 20 and not x["outer"]]
                if OPTS["fold"]:
                    # a wide even stroke (a letter O, a band) is a satin object, not a keyline; and a few
                    # stray thin lines are not worth a second colour stop for this thread
                    own = [x for x in own if x["med"] < 1.3]
                    if sum(x["area"] for x in own) < 0.05 * total[ci]:
                        own = []
                big = shapes + [x for x in strokes if not x["outer"] and not any(x is k for k in own)]""")
rep("""    fab["pull"] += bold                          # house style: bolder outlines and satin edges""",
    """    fab["pull"] += bold                          # house style: bolder outlines and satin edges
    OPTS = seq_opts()
    del SEGLOG[:]
    del TRIMLOG[:]""")

rep("""            if lum(pal[cj]) <= lum(pal[ci]) + 30:        # a darker thread on top hides the travel run
                cover |= mk""", """            if lum(pal[cj]) <= lum(pal[ci]) + 30:        # a darker thread on top hides the travel run
                cover |= paste(lab.shape, [x for x in passes[n + 1 + nj][1] if hides_travel(x)]) if OPTS["strict"] else mk""")
rep("""        for (cj, _), mk in zip(passes[n + 1:], pmask[n + 1:]):""", """        for nj, ((cj, _), mk) in enumerate(zip(passes[n + 1:], pmask[n + 1:])):""")
rep("""        blocks, pos = order_items(items, pos)
        blocks = link_blocks([b for b in blocks if len(b) > 1], pmask[n], cover)
        if not blocks:
            continue""", """        blocks, pos, segs = sequence_pass(items, pos, lab.shape, pcomps, cover, OPTS)
        if not blocks:
            continue
        SEGLOG.append(segs)
        TRIMLOG.append(("pass", name))""")
rep("""    pat = build_pattern(sequence, centre)""", """    pat = build_pattern(sequence, centre, OPTS["cc_trim"])
    Path(str(out) + "_trimlog.json").write_text(json.dumps(TRIMLOG))
    Path(str(out) + "_segs.json").write_text(json.dumps([[[[k, [[round(float(x), 2), round(float(y), 2)] for x, y in pts]]
                                                              for k, pts in blk] for blk in segs] for segs in SEGLOG]))""")
Path("engines/x-sequencing/digitize.py").write_text(src)
print("written", len(src.splitlines()), "lines")

src = Path("engines/x-sequencing/digitize.py").read_text()
a = """        seq = solids + sorted(lines, key=area) + sorted(borders, key=area)
"""
b = """        seq = solids + sorted(lines, key=area) + sorted(borders, key=area)
        if OPTS["late_dark"] and len(solids) > 1:
            dark = min(solids, key=lambda p: lum(pal[p[0]]))
            again = [p for p in lines + borders if p[0] == dark[0]]
            if again and lum(pal[dark[0]]) < 40:
                rest = [p for p in solids if p is not dark]
                mid = [p for p in sorted(lines, key=area) if p[0] != dark[0]]
                seq = rest + mid + [dark] + [p for p in sorted(lines, key=area) if p[0] == dark[0]] + sorted(borders, key=area)
"""
assert src.count(a) == 1
Path("engines/x-sequencing/digitize.py").write_text(src.replace(a, b))
print("late_dark hook added")
