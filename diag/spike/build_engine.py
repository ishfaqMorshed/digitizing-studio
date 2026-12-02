"""One-off: build engines/spike-layers/digitize.py from engines/baseline/digitize.py by exact text
replacement (every anchor must match exactly once). Later edits were made by hand in the engine."""
import sys
src = open("engines/baseline/digitize.py").read()
def rep(old, new, count=1):
    global src
    assert src.count(old) == count, (src.count(old), old[:80])
    src = src.replace(old, new)

# ------------------------------------------------------------------ constants
rep('''RUN_STITCH = 2.0
''', '''RUN_STITCH = 2.0

# --- spike-layers (throwaway trial). Nothing below has been sewn; every number needs a sew-out.
PULL_FRAC = 0.15          # satin pull per side as a share of the column width (practice lens rule, engines/x-practice)
PULL_CAP_SCALE = 0.6      # fabric pull cap scaled to the hand-digitized bull: 0.13-0.15 mm measured on pique against 0.25 in FABRICS (diag/lead/hand_pull.py)
GROUND = True             # lay a dark ground under a lettering panel (False = the same engine without the new layering)
GROUND_SPAN = 3.0         # mm, closing radius that links dark solid pieces across a letter stroke (saints strokes: p90 5.5 mm at 88 mm, so 6 mm must be bridged)
GROUND_CARRY = 0.50       # a dark field is a ground when the lighter shapes sitting in it hold at least this share of its own dark area (measured: saints 1.2-1.5, bull/frog under 0.2)
GROUND_BAND = 0.20        # dead band round GROUND_CARRY: inside it the decision is flagged 'marginal' on the worksheet for the reviewer
GROUND_LUM = 40           # luminance margin (0-255) by which the shapes on a ground must be lighter; the same 40 the base-layer test uses
GROUND_MIN_AREA = 40.0    # mm2 of dark solid area in a field; smaller is a detail, not a ground (the engine's own edge-run underlay limit)
INSIDE_ONE = 0.60         # a dark piece with this share of its rim on ONE lighter fill shape, or lying in its hole, is a detail on top (pupil, nostril)
HOST_SHARE = 0.50         # a lighter shape belongs to the panel when at least this share of its area lies inside the dark field
RULE_PPM = 4              # the ground rule works on a 4 px/mm copy of the label map (closing with a 3 mm disc at 16 px/mm costs seconds)
PANEL_GAP = 1.5           # mm, closing radius that fills the dark channels between letters into the panel (critic's ground.py used 1.5)
LETTER_ANGLE_MIN = 45     # degrees between the ground rows and the rows of the shapes stitched on it (critic's proposal)
LIGHT_ON_DARK = 1.10      # density factor for a light fill stitched on a dark ground (critic's proposal: about 10% closer)
LETTER_ROW_PULL = True    # extend the row ends of a fill stitched on top of the ground by the fabric pull cap (tatami pulls in along its rows)
GAP_SHARE = 0.25          # row-end pull may take at most this share of the gap to the facing edge (critic's clearance budget for counters)
KEY_MIN = 0.9             # mm, satin stretches of a keyline on a ground are never narrower than this (x-keylines used 1.0; 0.9 is two thread widths)
KEY_SATIN_ON, KEY_SATIN_OFF = 0.60, 0.45   # mm, drawn width where a keyline turns into satin / back into run (x-keylines; = 5 px and 3 px at 16 px/mm)
KEY_RUN = 1.8             # mm, run stitch length on the hairline stretches of a keyline (x-keylines)
STUB_ASPECT = 4.0         # a split-off leftover is a line only if its area is at least this many times its widest point squared (lettering lens)
FOLD_SHARE = 0.05         # long thin lines of a fill colour get their own later pass only if they hold this share of the colour (plan, layers step B)
DECISIONS = []            # decision log of the last digitize() call (also written to the worksheet)
''')

# ------------------------------------------------------------------ pull
rep('''def blob_satin(poly, fab):''', '''def pull_comp(width, cap, bold=0.0):
    """Pull compensation per side in mm for a satin stitch of drawn length `width`: proportional
    to the stitch, capped at the fabric value; the house 'bold' is added on top."""
    return np.minimum(cap, PULL_FRAC * np.maximum(width, 0.0)) + bold


def blob_satin(poly, fab):''')
rep('''    pull = fab["pull"]
    spans = [(y, s[0][0], s[-1][1]) for _, y, s in rows]''', '''    pull = lambda w: float(pull_comp(w, fab["pull"], fab.get("bold", 0.0)))
    spans = [(y, s[0][0], s[-1][1]) for _, y, s in rows]''')
rep('''    top = [((x0 - pull) if n % 2 == 0 else (x1 + pull), y) for n, (y, x0, x1) in enumerate(spans[::-1])]''',
    '''    top = [((x0 - pull(x1 - x0)) if n % 2 == 0 else (x1 + pull(x1 - x0)), y) for n, (y, x0, x1) in enumerate(spans[::-1])]''')

rep('''def satin_along(a, spacing, pull, width_scale=1.0, inset=0.0, mask=None, min_hw=0.45, off=(0, 0)):''',
    '''def satin_along(a, spacing, pull, width_scale=1.0, inset=0.0, mask=None, min_hw=0.45, off=(0, 0), bold=0.0,
                taper=(False, False), key_min=None, avoid=None):''')
rep('''    hw = np.clip(r[:, 2], min_hw, MAX_SATIN / 2 + 0.5)
    sides = [hw, hw]
    if mask is not None:                            # measure each side to the real edge, not an estimate
        tmax = np.clip(1.6 * r[:, 2] + 0.3, 0.9, MAX_SATIN / 2 + 0.5)
        for j, sign in enumerate((1.0, -1.0)):
            e = ray_edge(mask, r[:, :2], nrm * sign, tmax, off)
            sd = np.where(np.isfinite(e) & (e > 0.08), np.maximum(e, min_hw), hw)
            w = int(0.5 / fine_step) | 1               # take out pixel jitter (0.5 mm window)
            if n >= w:
                sd = np.convolve(np.pad(sd, w // 2, mode="edge"), np.ones(w) / w, mode="valid")
            sides[j] = sd
    comp = np.where(sides[0] + sides[1] > 1.2, pull, 0.0)
    left, right = (sd * width_scale + comp - inset for sd in sides)
''', '''    hw = np.clip(r[:, 2], min_hw, MAX_SATIN / 2 + 0.5)
    raw = [np.minimum(r[:, 2], MAX_SATIN / 2 + 0.5)] * 2
    w = int(0.5 / fine_step) | 1                    # take out pixel jitter (0.5 mm window)
    smooth = lambda v, w=w: np.convolve(np.pad(v, w // 2, mode="edge"), np.ones(w) / w, mode="valid") if n >= w else v
    if mask is not None:                            # measure each side to the real edge, not an estimate
        tmax = np.clip(1.6 * r[:, 2] + 0.3, 0.9, MAX_SATIN / 2 + 0.5)
        raw = [None, None]
        for j, sign in enumerate((1.0, -1.0)):
            e = ray_edge(mask, r[:, :2], nrm * sign, tmax, off)
            raw[j] = smooth(np.where(np.isfinite(e) & (e > 0.08), e, hw))
    if key_min:
        # a keyline: bring the column up to its minimum width on the side away from the shapes it
        # must not eat (the letters), so the extra thread lies on the ground
        deficit = np.maximum(0.0, key_min - (raw[0] + raw[1]))
        share = np.full(n, 0.5)
        if avoid is not None:
            hit = []
            for j, sign in enumerate((1.0, -1.0)):
                q = r[:, :2] + nrm * sign * (raw[j] + 0.3)[:, None]
                qx = np.clip(np.round(q[:, 0] * PPM).astype(int) - off[1], 0, avoid.shape[1] - 1)
                qy = np.clip(np.round(q[:, 1] * PPM).astype(int) - off[0], 0, avoid.shape[0] - 1)
                hit.append(avoid[qy, qx])
            share = np.where(hit[0] & ~hit[1], 0.0, np.where(hit[1] & ~hit[0], 1.0, 0.5))
            share = smooth(share, int(1.0 / fine_step) | 1)
        comp = np.where(deficit > 0, 0.0, pull_comp(raw[0] + raw[1], pull, bold) if pull > 0 else 0.0)
        left, right = raw[0] + deficit * share + comp, raw[1] + deficit * (1 - share) + comp
    else:
        # one continuous pull function; the minimum width is applied after it, so the stitched
        # width is continuous in the drawn width (no step at 1.2 mm)
        comp = pull_comp(raw[0] + raw[1], pull, bold) if pull > 0 else 0.0
        left, right = (np.maximum(sd + comp, min_hw) * width_scale - inset for sd in raw)
    if taper[0] or taper[1]:                        # run the column out to a point over the last 1.2 mm
        along = np.arange(n) * fine_step
        ramp = np.ones(n)
        if taper[0]:
            ramp = np.minimum(ramp, 0.35 + 0.65 * np.clip(along / 1.2, 0, 1))
        if taper[1]:
            ramp = np.minimum(ramp, 0.35 + 0.65 * np.clip((along[-1] - along) / 1.2, 0, 1))
        left, right = left * ramp, right * ramp
''')
rep('''        return satin_along(a, fab["spacing"], 0.0 if fine else fab["pull"], mask=mask, min_hw=min_hw, off=off)''',
    '''        return satin_along(a, fab["spacing"], 0.0 if fine else fab["pull"], mask=mask, min_hw=min_hw, off=off,
                           bold=fab.get("bold", 0.0))''')
rep('''    fab["pull"] += bold                          # house style: bolder outlines and satin edges''',
    '''    fab["pull"] *= PULL_CAP_SCALE                # cap of the pull function, calibrated on the hand file (provisional)
    fab["bold"] = bold                           # house style: bolder outlines and satin edges, added outside the cap''')

# ------------------------------------------------------------------ keyline stitching (ported from engines/x-keylines)
rep('''def stroke_stitches(mask, dt, fab, as_run, fine=False, min_hw=0.3, off=(0, 0)):
    """Stitch a stroke network with no jumps: underlay runs out along each branch, satin comes back."""''',
'''def split_sections(a, on=KEY_SATIN_ON, offw=KEY_SATIN_OFF, min_len=1.5):
    """Cut a centreline (x, y, half-width) where the line changes between satin width and hairline.
    Hysteresis stops flicker at the threshold; stretches shorter than min_len join their neighbours.
    Returns [(i0, i1, is_satin)] with shared end points. (engines/x-keylines)"""
    w = 2 * a[:, 2]
    cum = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(a[:, :2], axis=0).T))])
    if cum[-1] < min_len:
        return [(0, len(a) - 1, bool(np.median(w) >= (on + offw) / 2))]
    kind, state = np.zeros(len(a), bool), bool(w[0] >= (on + offw) / 2)
    for i, wi in enumerate(w):
        if state and wi < offw:
            state = False
        elif not state and wi >= on:
            state = True
        kind[i] = state

    def runs():
        out, s0 = [], 0
        for i in range(1, len(kind) + 1):
            if i == len(kind) or kind[i] != kind[s0]:
                out.append((s0, i - 1, bool(kind[s0])))
                s0 = i
        return out

    while True:
        rs = runs()
        short = [(cum[min(i1 + 1, len(a) - 1)] - cum[i0], k) for k, (i0, i1, _) in enumerate(rs)
                 if cum[min(i1 + 1, len(a) - 1)] - cum[i0] < min_len]
        if len(rs) == 1 or not short:
            break
        i0, i1, sat = rs[min(short)[1]]
        kind[i0:i1 + 1] = not sat
    return [(i0, min(i1 + 1, len(a) - 1), sat) for i0, i1, sat in rs]


def mixed_stitches(edges, deg, mask, fab, off, avoid=None):
    """A keyline as a digitizer stitches it: one continuous path per connected line. Stretches at
    satin width are a satin column of at least KEY_MIN with pointed ends; hairline stretches are a
    double run that also carries the thread from one satin stretch to the next. (engines/x-keylines)"""
    parts = []                                       # (node a, node b, centreline, is_satin, taper at a, taper at b)
    for ei, (u, v, a) in enumerate(edges):
        secs = split_sections(a)
        prev = u
        for k, (i0, i1, sat) in enumerate(secs):
            nxt = v if k == len(secs) - 1 else ("cut", ei, k)
            ta = k > 0 or deg[u] == 1
            tb = k < len(secs) - 1 or deg[v] == 1
            parts.append((prev, nxt, a[i0:i1 + 1], sat, ta, tb))
            prev = nxt
    adj, d2 = defaultdict(list), defaultdict(int)
    for i, (u, v, *_ ) in enumerate(parts):
        adj[u].append(i)
        d2[u] += 1
        d2[v] += 1
        if v != u:
            adj[v].append(i)
    used, blocks = set(), []

    def dfs(n, visited, out):
        for ei in adj[n]:
            if ei in used:
                continue
            used.add(ei)
            u, v, a, sat, ta, tb = parts[ei]
            if u == n:
                fwd, other = a, v
            else:
                fwd, other, ta, tb = a[::-1], u, tb, ta
            out.extend(run_points(fwd, 2.0 if sat else KEY_RUN))
            if other not in visited:
                visited.add(other)
                dfs(other, visited, out)
            if sat:
                out.extend(satin_along(fwd[::-1], fab["spacing"], fab["pull"], mask=mask, off=off, bold=fab.get("bold", 0.0),
                                       taper=(tb, ta), key_min=KEY_MIN, avoid=avoid))
            else:
                out.extend(run_points(fwd[::-1], KEY_RUN))

    for start in sorted(adj, key=lambda n: d2[n]):
        if all(e in used for e in adj[start]):
            continue
        out = []
        dfs(start, {start}, out)
        if len(out) > 1:
            blocks.append(out)
    return blocks


def stroke_stitches(mask, dt, fab, as_run, fine=False, min_hw=0.3, off=(0, 0), mixed=False, avoid=None):
    """Stitch a stroke network with no jumps: underlay runs out along each branch, satin comes back.
    mixed: a keyline on a ground. Each stretch is satin or run stitch by its own width, in one path."""''')
rep('''    adj = defaultdict(list)
    for i, (u, v, _) in enumerate(edges):
        adj[u].append(i)
        if v != u:
            adj[v].append(i)
    used, blocks = set(), []

    def out_pass(a):''', '''    if mixed:
        return mixed_stitches(edges, deg, mask, fab, off, avoid)
    adj = defaultdict(list)
    for i, (u, v, _) in enumerate(edges):
        adj[u].append(i)
        if v != u:
            adj[v].append(i)
    used, blocks = set(), []

    def out_pass(a):''')

# ------------------------------------------------------------------ clean_tails: blend rule (engines/x-vector-blendtails)
rep('''def clean_tails(lab, ncol):''', '''def could_be_mix(c, a, b, tol=45.0):
    """True if colour c lies near the straight line between colours a and b: an anti-aliasing or
    compression mix of the two, not an ink of its own. (engines/x-vector-blendtails)"""
    c, a, b = (np.asarray(v, float) for v in (c, a, b))
    ab = b - a
    t = float(np.clip(np.dot(c - a, ab) / max(float(np.dot(ab, ab)), 1e-9), 0.0, 1.0))
    return float(np.linalg.norm(c - (a + t * ab))) < tol


def clean_tails(lab, ncol, pal=None):''')
rep('''            if nb.size and (np.unique(nb, return_counts=True)[1] >= 0.2 * nb.size).sum() >= 2:
                drop[sl] |= piece''', '''            vals, cnts = np.unique(nb, return_counts=True)
            if nb.size and (cnts >= 0.2 * nb.size).sum() >= 2:
                two = [int(v) for v in vals[np.argsort(-cnts)[:2]]]
                if pal is not None and min(two) >= 0 and not could_be_mix(pal[k], pal[two[0]], pal[two[1]]):
                    continue                        # a real ink between two others (a keyline), not an edge artefact
                drop[sl] |= piece''')
rep('''    lab = clean_tails(lab, len(pal))''', '''    lab = clean_tails(lab, len(pal), pal)''')

# ------------------------------------------------------------------ stub rule (lettering lens)
rep('''            line = measure(pm)
            if line and is_linework(line) and line["length"] >= 5.0:''', '''            line = measure(pm)
            if line and line["area"] < STUB_ASPECT * (2 * float(line["dt"].max()) / PPM) ** 2:
                line = None                          # a stub (its skeleton is mostly corner spurs), not a line
            if line and is_linework(line) and line["length"] >= 5.0:''')
open("engines/spike-layers/digitize.py", "w").write(src)
print("written", len(src.splitlines()), "lines")
