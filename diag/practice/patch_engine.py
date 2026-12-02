"""Apply the practice experiments to engines/x-practice/digitize.py (a copy of baseline). Each experiment is
switched by the PRACTICE environment variable (comma list): pull, tails, keyline, onepass, bgfirst."""
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
src = (ROOT / "engines/baseline/digitize.py").read_text()

def rep(old, new, count=1):
    global src
    assert src.count(old) == count, (src.count(old), old)
    src = src.replace(old, new)

rep('sys.setrecursionlimit(10000)\n',
    'sys.setrecursionlimit(10000)\nimport os\nEXP = set(x for x in os.environ.get("PRACTICE", "").split(",") if x)\nPULL_PCT = 0.15     # pull compensation per side as a share of column width, capped at the fabric value\n')

# --- E1 pull: continuous, width-proportional pull compensation (no on/off step at 1.2 mm)
rep('''    comp = np.where(sides[0] + sides[1] > 1.2, pull, 0.0)
    left, right = (sd * width_scale + comp - inset for sd in sides)''',
    '''    if "pull" in EXP:
        # proportional to the stitch length (column width), capped at the fabric value; the minimum
        # outline width is applied after it, so the stitched width is continuous in the drawn width
        raw = [np.maximum(sd, 0.0) for sd in sides_raw]
        comp = np.minimum(pull, PULL_PCT * (raw[0] + raw[1])) if "pullfull" not in EXP else np.full(len(raw[0]), pull)
        left, right = (np.maximum(sd + comp, min_hw) * width_scale - inset for sd in raw)
    else:
        comp = np.where(sides[0] + sides[1] > 1.2, pull, 0.0)
        left, right = (sd * width_scale + comp - inset for sd in sides)''')
rep('''    sides = [hw, hw]
    if mask is not None:''', '''    sides = [hw, hw]
    sides_raw = [r[:, 2].copy(), r[:, 2].copy()]
    if mask is not None:''')
rep('''            sides[j] = sd
''', '''            sides[j] = sd
            sr = np.where(np.isfinite(e) & (e > 0.08), e, r[:, 2])
            if n >= w:
                sr = np.convolve(np.pad(sr, w // 2, mode="edge"), np.ones(w) / w, mode="valid")
            sides_raw[j] = sr
''')
rep('''    top = [((x0 - pull) if n % 2 == 0 else (x1 + pull), y) for n, (y, x0, x1) in enumerate(spans[::-1])]''',
    '''    if "pull" in EXP:
        top = [((x0 - min(pull, PULL_PCT * (x1 - x0))) if n % 2 == 0 else (x1 + min(pull, PULL_PCT * (x1 - x0))), y)
               for n, (y, x0, x1) in enumerate(spans[::-1])]
    else:
        top = [((x0 - pull) if n % 2 == 0 else (x1 + pull), y) for n, (y, x0, x1) in enumerate(spans[::-1])]''')

# --- E2a tails: only delete a tail that hangs off a genuinely solid body (>= 2 mm wide), never a keyline's own fat part
rep('''        body = cv2.dilate(cv2.morphologyEx(m, cv2.MORPH_OPEN, ker), ker2) > 0
''', '''        body = cv2.dilate(cv2.morphologyEx(m, cv2.MORPH_OPEN, ker), ker2) > 0
        if "tails" in EXP:
            bl, bn = ndi.label(body)
            if bn:
                wmax = ndi.maximum(ndi.distance_transform_edt(m), bl, range(1, bn + 1))
                body = np.isin(bl, [i + 1 for i, v in enumerate(np.atleast_1d(wmax)) if 2 * v / PPM >= 2.0])
''')
# --- E2b keyline: one stitch type and one minimum width for every thin line of a colour (satin, 1.0 mm), no real-width 0.5 mm satin
rep('''            thin = c["med"] < 0.9
            fine = thin and c["length"] < 20                 # short and thin: lettering or small detail
            as_run = c["med"] < (MIN_SATIN if fine else 0.7)    # hairlines are run stitch, not satin
            blocks = stroke_stitches(m, c["dt"], fab, as_run, fine, 0.25 if fine else MIN_OUTLINE / 2, off)''',
    '''            thin = c["med"] < 0.9
            fine = thin and c["length"] < 20                 # short and thin: lettering or small detail
            as_run = c["med"] < (MIN_SATIN if fine else 0.7)    # hairlines are run stitch, not satin
            if "keyline" in EXP and thin and c.get("keyline"):
                fine, as_run = False, False                  # a keyline is one object: satin at one minimum width
                blocks = stroke_stitches(m, c["dt"], fab, False, False, 0.5, off)
            else:
                blocks = stroke_stitches(m, c["dt"], fab, as_run, fine, 0.25 if fine else MIN_OUTLINE / 2, off)''')
rep('''        comps.extend(x for x in split_comp(m, sl, lab.shape) if not (x["stroke"] and x["med"] < (0.5 if x["length"] >= 20 else 0.32)))''',
    '''        for x in split_comp(m, sl, lab.shape):
            if x["stroke"] and "keyline" in EXP:
                # a keyline separates two other colours (lettering sits inside one colour)
                ring = ndi.binary_dilation(x["m"], iterations=3) & ~x["m"]
                nb = lab[x["sl"]][ring]
                nb = nb[(nb != ci) & (nb != BG)]
                vals, cnt = np.unique(nb, return_counts=True) if nb.size else (np.array([]), np.array([]))
                x["keyline"] = bool(nb.size and (cnt >= 0.2 * nb.size).sum() >= 2)
                x["keyline_nb"] = [int(v) for v, k in zip(vals, cnt) if k >= 0.2 * nb.size]
                if x["keyline"] and x["med"] >= 0.2:
                    comps.append(x)
                    continue
            if not (x["stroke"] and x["med"] < (0.5 if x["length"] >= 20 else 0.32)):
                comps.append(x)''')

# --- E3 onepass: wide even lines of a fill colour (letter rings) stay in that colour's main pass
rep('''                big = shapes + [x for x in strokes if x["length"] < 20 and not x["outer"]]
                own = [x for x in strokes if x["length"] >= 20 and not x["outer"]]''',
    '''                late = lambda x: x["length"] >= 20 and not ("onepass" in EXP and x["med"] >= 1.2)
                big = shapes + [x for x in strokes if not late(x) and not x["outer"]]
                own = [x for x in strokes if late(x) and not x["outer"]]''')

# --- E4 bgfirst: a colour whose solid shapes enclose the other colours is background and is stitched first
rep('''        solids.sort(key=lambda p: -lum(pal[p[0]]))
''', '''        solids.sort(key=lambda p: -lum(pal[p[0]]))
        if "bgfirst" in EXP and solids:
            def enclosed(p):                         # area of other colours lying in the holes of this colour
                m = lab == p[0]
                return float((ndi.binary_fill_holes(m) & ~m & design).sum()) / PPM ** 2
            bg = max(solids, key=enclosed)
            if enclosed(bg) >= 0.25 * design.sum() / PPM ** 2:
                solids.remove(bg)
                solids.insert(0, bg)
''')

# --- E5 keyunder: the classic offset-keyline technique - a thin keyline is stitched FIRST as a 1.2 mm satin and the
# letter and the background are stitched over its two edges, so only the drawn sliver stays visible
rep("""            if x["stroke"] and "keyline" in EXP:""", """            if x["stroke"] and ("keyline" in EXP or "keyunder" in EXP):""")
rep("""            if "keyline" in EXP and thin and c.get("keyline"):
                fine, as_run = False, False                  # a keyline is one object: satin at one minimum width
                blocks = stroke_stitches(m, c["dt"], fab, False, False, 0.5, off)""",
    """            if ("keyline" in EXP or "keyunder" in EXP) and thin and c.get("keyline"):
                fine, as_run = False, False                  # a keyline is one object: satin at one minimum width
                blocks = stroke_stitches(m, c["dt"], fab, False, False, 0.6 if "keyunder" in EXP else 0.5, off)""")
rep("""        solids, lines, borders = [], [], []
""", """        solids, lines, borders, under = [], [], [], []
""")
rep("""            shapes = [x for x in c if not x["stroke"]]
            strokes = [x for x in c if x["stroke"]]
""", """            shapes = [x for x in c if not x["stroke"]]
            strokes = [x for x in c if x["stroke"]]
            if "keyunder" in EXP:
                # only a line lighter than one of its neighbours goes underneath; a dark outline stays on top
                kl = [x for x in strokes if x.get("keyline") and x["med"] < 0.9 and not x.get("outer")
                      and lum(pal[ci]) > min(lum(pal[k]) for k in x["keyline_nb"]) + 30]
                if kl:
                    under.append((ci, kl))
                    strokes = [x for x in strokes if not any(x is k for k in kl)]
                    c = [x for x in c if not any(x is k for k in kl)]
""")
rep("""        seq = solids + sorted(lines, key=area) + sorted(borders, key=area)
""", """        seq = solids + sorted(lines, key=area) + sorted(borders, key=area)
        if under:
            based = bool(solids) and total[solids[0][0]] >= 0.40 * design.sum() / PPM ** 2 and lum(pal[solids[0][0]]) > 40
            seq = (seq[:1] + under + seq[1:]) if based else (under + seq)
""")

# --- E6 split7: auto-split - no satin stitch longer than 7.0 mm (Wilcom's figure); the split points are staggered
rep("""def tie(a, b):""", """def split_long(pts, max_len=7.0):
    out = [pts[0]]
    for n, q in enumerate(pts[1:]):
        p = out[-1]
        d = dist(p, q)
        if d > max_len:
            k = int(math.ceil(d / max_len))
            f = (0.42, 0.58)[n % 2] if k == 2 else None        # stagger the needle points of neighbouring stitches
            for j in range(1, k):
                t = f if f else j / k
                out.append((p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t))
        out.append(q)
    return out


def tie(a, b):""")
rep("""        sequence.append((pal[ci], name, [clean_block(b) for b in blocks]))""",
    """        sequence.append((pal[ci], name, [(split_long(clean_block(b)) if "split7" in EXP else clean_block(b)) for b in blocks]))""")

# --- E7 angle: fill rows run across the short side of an elongated shape (never along it), instead of an angle picked by pass number
rep("""                b = blob_satin(poly, fab) if c["area"] < 120 else None
                blocks.extend(b or tatami(poly, angle, fab))""",
    """                b = blob_satin(poly, fab) if c["area"] < 120 else None
                ang = angle
                if "angle" in EXP and not b:
                    rc = list(poly.minimum_rotated_rectangle.exterior.coords)
                    e1, e2 = dist(rc[0], rc[1]), dist(rc[1], rc[2])
                    if max(e1, e2) > 1.5 * min(e1, e2):
                        p0, p1 = (rc[0], rc[1]) if e1 >= e2 else (rc[1], rc[2])
                        ang = math.degrees(math.atan2(p1[1] - p0[1], p1[0] - p0[0])) + 90
                blocks.extend(b or tatami(poly, ang, fab))""")

# --- E8 satinletters: stitch type by width, as in practice - any shape whose strokes stay under 6.5 mm wide is satin along its centreline
rep("""    c["sl"] = sl
    r = int(max(1.3, 0.9 * c["med"]) * PPM)""", """    c["sl"] = sl
    if "satinletters" in EXP and c["p90"] <= 6.5 and c["length"] >= 3 * c["med"] and c["area"] >= 4:
        c["stroke"] = True
        return [c]
    r = int(max(1.3, 0.9 * c["med"]) * PPM)""")

# --- E9 linesort: line passes ordered wide columns first, thin keylines after them, (dark outline network last as before)
rep("""        seq = solids + sorted(lines, key=area) + sorted(borders, key=area)
""", """        if "linesort" in EXP:
            wmean = lambda p: sum(x["med"] * x["area"] for x in p[1]) / max(sum(x["area"] for x in p[1]), 1e-9)
            lines = sorted(lines, key=lambda p: (lum(pal[p[0]]) < 40, -wmean(p)))       # black line work stays last
            seq = solids + lines + sorted(borders, key=area)
        else:
            seq = solids + sorted(lines, key=area) + sorted(borders, key=area)
""")
(ROOT / "engines/x-practice/digitize.py").write_text(src)
print("patched")
