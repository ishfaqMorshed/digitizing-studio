"""Fifth one-off patch: every hosted shape must be SET IN the dark colour (rim test), siblings guarded
by a seed share, shape count taken before sibling growth."""
p = "engines/spike-layers/digitize.py"
src = open(p).read()
a = src.index("            # (a) shapes sitting in the field\n")
b = src.index("            hosts, carried, nhost = np.zeros(lab.shape, bool), 0.0, 0\n")
new = '''            # (a) shapes sitting in the field AND set in the dark colour: of the 0.5 mm rim that is not
            # another light shape, at least SET_IN must be the dark colour (a letter in a panel: 1.0;
            # a white stripe between two red ones: its ends lie on the outline, 0.6-0.8)
            def set_in(cj, sid):
                key = (A, cj, sid)
                if key not in rim_share:
                    s = full[cj][2] == sid
                    rim = ndi.binary_dilation(s, structure=np.ones((3, 3)), iterations=2) & ~s & ~light_s
                    rim_share[key] = float((small[rim] == A).mean()) if rim.sum() >= 4 else 1.0
                return rim_share[key]

            host_ids, seed_n, rows = {}, 0, []
            for cj in lighter:
                if cj not in full:
                    L = ndi.label(lab == cj, structure=np.ones((3, 3)))[0]
                    full[cj] = (L, np.bincount(L.ravel()), L[::k, ::k])
                L, tot, Ls = full[cj]
                ins = np.bincount(L[field], minlength=len(tot))
                ok = np.nonzero((ins >= HOST_SHARE * tot) & (tot > 0))[0]
                host_ids[cj] = set()
                for sid in (int(v) for v in ok[ok > 0]):
                    big = tot[sid] >= 4 * PPM ** 2
                    share = set_in(cj, sid) if big else 1.0
                    if share >= SET_IN:
                        host_ids[cj].add(sid)
                        seed_n += int(big)
                    if big:
                        rows.append(dict(kind="shape", colour=colour_name(pal[cj]), area_mm2=round(tot[sid] / PPM ** 2, 1),
                                         set_in_dark=round(share, 2), margin=round(share - SET_IN, 2), how="in the field",
                                         decision="on the ground" if share >= SET_IN else "not on the ground"))
            # (b) siblings: a same-colour neighbour set in the dark colour like a hosted shape is hosted
            # too, so a word is taken as a whole (the K of BOOK has only thin dark lines round it). The
            # shapes hosted by (a) must hold at least SIB_SEED of the grown group, or nothing is added.
            for cj in lighter:
                L, tot, Ls = full[cj]
                seed = set(host_ids[cj])
                grown, sib_rows = set(seed), []
                grew = bool(seed)
                while grew:
                    grew = False
                    near = cv2.dilate(np.isin(Ls, list(grown)).astype(np.uint8), disc(2 * PANEL_GAP)) > 0
                    for sid in np.unique(Ls[near]):
                        sid = int(sid)
                        if sid == 0 or sid in grown or tot[sid] < 4 * PPM ** 2:
                            continue
                        share = set_in(cj, sid)
                        if share >= SET_IN:
                            grown.add(sid)
                            grew = True
                        sib_rows.append(dict(kind="shape", colour=colour_name(pal[cj]), area_mm2=round(tot[sid] / PPM ** 2, 1),
                                             set_in_dark=round(share, 2), margin=round(share - SET_IN, 2), how="sibling",
                                             decision="on the ground" if share >= SET_IN else "not on the ground"))
                if len(grown) > len(seed):
                    a_seed = sum(tot[s] for s in seed if tot[s] >= 4 * PPM ** 2)
                    a_all = sum(tot[s] for s in grown if tot[s] >= 4 * PPM ** 2)
                    seed_share = a_seed / max(a_all, 1)
                    keep = seed_share >= SIB_SEED
                    rows.append(dict(kind="siblings", colour=colour_name(pal[cj]), seed_mm2=round(a_seed / PPM ** 2, 1),
                                     group_mm2=round(a_all / PPM ** 2, 1), seed_share=round(seed_share, 2),
                                     margin=round(seed_share - SIB_SEED, 2), decision="word hosted as a whole" if keep else "siblings refused"))
                    if keep:
                        host_ids[cj] = grown
                        rows.extend(sib_rows)
'''
src = src[:a] + new + src[b:]
def rep(old, new, count=1):
    global src
    assert src.count(old) == count, (src.count(old), old[:90])
    src = src.replace(old, new)
rep('''            is_ground = bool(ratio >= GROUND_CARRY and dark >= GROUND_MIN_AREA and nhost >= GROUND_MIN_SHAPES)''',
    '''            is_ground = bool(ratio >= GROUND_CARRY and dark >= GROUND_MIN_AREA and seed_n >= GROUND_MIN_SHAPES)''')
rep('''                        carried_mm2=round(carried, 1), shapes_on_it=nhost, ratio=round(ratio, 2),''',
    '''                        carried_mm2=round(carried, 1), shapes_on_it=nhost, shapes_in_field=seed_n, ratio=round(ratio, 2),''')
rep('''            log.append(frow)
            for _, _, row in members:''', '''            log.append(frow)
            if seed_n:
                log.extend(rows)
            for _, _, row in members:''')
rep('''        dark_or_line = (small == A) | thin_s
        near_miss = {}
''', '''        light_s = np.isin(small, lighter)
        rim_share = {}
''')
rep('''        log.extend(near_miss.values())
''', '')
rep('''SIB_RIM = 0.80            # a same-colour neighbour of a hosted shape is hosted too when this share of its 0.5 mm rim is the dark colour or a thin line (measured: saints letters 0.9-1.0, bull horn highlight 0.6)
''', '''SET_IN = 0.85             # a shape is 'set in' the dark colour when this share of its 0.5 mm rim (other light shapes not counted) is that colour
SIB_SEED = 0.10           # same-colour siblings of hosted shapes are added only if the hosted ones hold this share of the whole group
''')
rep('''         least HOST_SHARE inside the field or a same-colour sibling of such a shape that is itself set
         in the dark colour (SIB_RIM). There must be at least GROUND_MIN_SHAPES of them, worth at
         least GROUND_CARRY of the field's own dark area, on at least GROUND_MIN_AREA of dark area.''',
'''         least HOST_SHARE inside the field or a same-colour sibling of such a shape (SIB_SEED), and
         in both cases set in the dark colour (SET_IN). At least GROUND_MIN_SHAPES must lie in the
         field itself, and all together they must be worth at least GROUND_CARRY of the field's own
         dark area, on at least GROUND_MIN_AREA of dark area.''')
open(p, "w").write(src)
print("ok")
