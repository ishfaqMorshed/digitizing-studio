"""Third one-off patch: digitize() - ground decision, relabel, pass order, angles, decision log."""
p = "engines/spike-layers/digitize.py"
src = open(p).read()
def rep(old, new, count=1):
    global src
    assert src.count(old) == count, (src.count(old), old[:90])
    src = src.replace(old, new)

rep('''    def analyse_all(fillable=None):
        out = {}
        for ci in range(len(pal)):
            if (lab == ci).any():
                c = analyse_colour(lab, ci, fillable(ci) if fillable else None)
                if c:
                    out[ci] = c
        return out
''', '''    ground_of, fill_colour, hosts_mask = {}, set(), [None]    # ground label -> its record from find_grounds
    thr = lambda ci: ground_of[ci]["colour"] if ci in ground_of else ci      # the thread a label is stitched in

    def analyse_all(fillable=None):
        out = {}
        for ci in range(len(pal)):
            if ci in ground_of:                      # a ground: each connected part of the panel is one fill
                pl, npn = ndi.label(ground_of[ci]["panel"])
                out[ci] = []
                for k, sl in enumerate(ndi.find_objects(pl), 1):
                    sl = padded(sl, lab.shape)
                    m = pl[sl] == k
                    out[ci].append(dict(m=m, sl=sl, dt=None, stroke=False, ground=True, area=m.sum() / PPM ** 2,
                                        med=99.0, p10=99.0, p90=99.0, length=0.0))
            elif (lab == ci).any():
                c = analyse_colour(lab, ci, fillable(ci) if fillable else None, hosts_mask[0], ci in fill_colour)
                if c:
                    out[ci] = c
        return out
''')
rep('''    lum = lambda c: 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]
    design = lab != BG
''', '''    lum = luminance
    design = lab != BG
    DECISIONS.clear()
    if GROUND:
        top = max(total, key=total.get)              # the colour that will be the base layer, if any
        base_c = top if (base_fill and not outline[top] and lum(pal[top]) > 40
                         and total[top] >= 0.40 * design.sum() / PPM ** 2) else None
        grounds, glog = find_grounds(lab, pal, comps, base_c)
        DECISIONS.extend(glog)
        if grounds:
            pal = list(pal)
            fill_colour = {ci for ci in comps if not outline[ci]}
            hosts_mask[0] = np.zeros(lab.shape, bool)
            for G in grounds:
                g = len(pal)
                pal.append(tuple(pal[G["colour"]]))
                ground_of[g] = G
                lab[G["panel"] & (lab == G["colour"])] = g
                hosts_mask[0] |= G["hosts"]
                notes.append("Ground: %s is laid as one fill under the panel of %d lighter shapes (%.0f mm2); they are "
                             "stitched on top of it. Carry ratio %.2f against a limit of %.2f%s. Not yet sewn: check "
                             "show-through of the light thread." % (colour_name(pal[g]), G["row"]["shapes_on_it"],
                             G["row"]["panel_mm2"], G["row"]["ratio"], GROUND_CARRY,
                             " (MARGINAL - review)" if G["row"]["marginal"] else ""))
            comps = analyse_all()
            total = {ci: sum(x["area"] for x in c) for ci, c in comps.items()}
            outline = {ci: (ci not in ground_of) and sum(x["area"] for x in c if x["stroke"]) > 0.5 * total[ci]
                       for ci, c in comps.items()}
''')
rep('''            else:                                    # a fill colour: only long lines (keylines) go on later
                big = shapes + [x for x in strokes if x["length"] < 20 and not x["outer"]]
                own = [x for x in strokes if x["length"] >= 20 and not x["outer"]]
''', '''            else:                                    # a fill colour: only long thin lines (keylines) go on later,
                own = [x for x in strokes if x["length"] >= 20 and x["med"] < 1.2 and not x["outer"]]
                if sum(x["area"] for x in own) < FOLD_SHARE * total[ci]:     # and only if they are worth a pass
                    own = []
                keep = {id(x) for x in own}
                big = shapes + [x for x in strokes if id(x) not in keep and not x["outer"]]
''')
rep('''        seq = solids + sorted(lines, key=area) + sorted(borders, key=area)
        merged = []
        for ci, c in seq:                            # the same thread twice in a row is one pass
            if merged and merged[-1][0] == ci:''', '''        for g in ground_of:                          # a ground goes directly before the first pass with a shape on it
            gp = [p for p in solids if p[0] == g]
            if gp:
                solids.remove(gp[0])
                on = [i for i, p in enumerate(solids) if any(x.get("on_ground") for x in p[1])]
                solids.insert(on[0] if on else len(solids), gp[0])
        seq = solids + sorted(lines, key=area) + sorted(borders, key=area)
        merged = []
        for ci, c in seq:                            # the same thread twice in a row is one pass
            if merged and thr(merged[-1][0]) == thr(ci) and (merged[-1][0] in ground_of) == (ci in ground_of):''')
rep('''    sequence, seq_ci, pos = [], [], None
    for n, (ci, pcomps) in enumerate(passes):''', '''    # fill angle by position in the order WITHOUT the grounds, so a ground does not shift every other colour
    rank, k = {}, 0
    for n, (ci, _) in enumerate(passes):
        if ci not in ground_of:
            rank[n] = k
            k += 1
    ctx = None
    if ground_of:
        on_top = [FILL_ANGLES[rank[n] % len(FILL_ANGLES)] for n, (ci, c) in enumerate(passes) if any(x.get("whole") for x in c)]
        ctx = dict(letters=paste(lab.shape, [x for _, c in passes for x in c if x.get("whole")]),
                   dark=np.isin(lab, list(ground_of) + [G["colour"] for G in ground_of.values()]),
                   ground_angle=(on_top[0] if on_top else 0) + 90)
        assert LETTER_ANGLE_MIN <= 90
    sequence, seq_ci, pos = [], [], None
    for n, (ci, pcomps) in enumerate(passes):''')
rep('''        items = stitch_colour(pcomps, later, fab, FILL_ANGLES[n % len(FILL_ANGLES)], warnings, name, bool(text))''',
    '''        angle = ctx["ground_angle"] if ci in ground_of else FILL_ANGLES[rank[n] % len(FILL_ANGLES)]
        items = stitch_colour(pcomps, later, fab, angle, warnings, name, bool(text), ctx)''')
rep('''        seq_ci.append(ci)''', '''        seq_ci.append(thr(ci))''')
rep('''                 notes=[x for x in [fab["note"]] + notes if x], warnings=sorted(warnings))''',
    '''                 notes=[x for x in [fab["note"]] + notes if x], warnings=sorted(warnings), decisions=list(DECISIONS))''')
open(p, "w").write(src)
print("ok", len(src.splitlines()))
