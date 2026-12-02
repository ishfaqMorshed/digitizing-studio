"""Fourth one-off patch: hosts by field + same-colour siblings + hugging thin lines; shape-count criterion."""
p = "engines/spike-layers/digitize.py"
src = open(p).read()
a = src.index("            hosts, carried, nhost = np.zeros(lab.shape, bool), 0.0, 0\n")
b = src.index("            ratio = carried / max(dark, 1e-6)\n")
new = '''            # (a) shapes sitting in the field
            host_ids = {}
            for cj in lighter:
                if cj not in full:
                    L = ndi.label(lab == cj, structure=np.ones((3, 3)))[0]
                    full[cj] = (L, np.bincount(L.ravel()), L[::k, ::k])
                L, tot, Ls = full[cj]
                ins = np.bincount(L[field], minlength=len(tot))
                ok = np.nonzero((ins >= HOST_SHARE * tot) & (tot > 0))[0]
                host_ids[cj] = set(int(v) for v in ok[ok > 0])
            # (b) siblings: a same-colour neighbour set in the dark colour like a hosted shape is hosted
            # too, so a word is taken as a whole (the K of BOOK has only thin dark lines round it)
            for cj in lighter:
                L, tot, Ls = full[cj]
                grew = bool(host_ids[cj])
                while grew:
                    grew = False
                    near = cv2.dilate(np.isin(Ls, list(host_ids[cj])).astype(np.uint8), disc(2 * PANEL_GAP)) > 0
                    for sid in np.unique(Ls[near]):
                        sid = int(sid)
                        if sid == 0 or sid in host_ids[cj] or tot[sid] < 4 * PPM ** 2:
                            continue
                        s = Ls == sid
                        rim = ndi.binary_dilation(s, structure=np.ones((3, 3)), iterations=2) & ~s
                        share = float(dark_or_line[rim].mean()) if rim.any() else 0.0
                        if share >= SIB_RIM:
                            host_ids[cj].add(sid)
                            grew = True
                        else:
                            near_miss[(cj, sid)] = dict(kind="sibling", colour=colour_name(pal[cj]), decision="not on the ground",
                                                        area_mm2=round(tot[sid] / PPM ** 2, 1), rim_in_dark=round(share, 2),
                                                        margin=round(share - SIB_RIM, 2))
            hosts, carried, nhost = np.zeros(lab.shape, bool), 0.0, 0
            for cj in lighter:
                L, tot, Ls = full[cj]
                ok = [s for s in host_ids[cj]]
                if ok:
                    hosts |= np.isin(L, ok)
                    big = [s for s in ok if tot[s] >= 4 * PPM ** 2]
                    carried += float(sum(tot[s] for s in big)) / PPM ** 2
                    nhost += len(big)
            # (c) thin lighter lines hugging the hosted shapes (their keylines) ride on the ground with them
            if hosts.any():
                hug = cv2.dilate(hosts[::k, ::k].astype(np.uint8), disc(1.0)) > 0
                hug = np.repeat(np.repeat(hug, k, axis=0), k, axis=1)[:lab.shape[0], :lab.shape[1]]
                if hug.shape != lab.shape:
                    hug = np.pad(hug, ((0, lab.shape[0] - hug.shape[0]), (0, lab.shape[1] - hug.shape[1])))
                hug |= field
                for cj in lighter:
                    L, tot, Ls = full[cj]
                    ins = np.bincount(L[hug], minlength=len(tot))
                    ok = np.nonzero((ins >= HOST_SHARE * tot) & (tot > 0) & (tot < 60 * PPM ** 2))[0]
                    ok = [int(s) for s in ok if s > 0 and s not in host_ids[cj]]
                    ok = [s for s in ok if thin[L == s].mean() > 0.5] if ok else ok
                    if ok:
                        hosts |= np.isin(L, ok)
'''
src = src[:a] + new + src[b:]
def rep(old, new, count=1):
    global src
    assert src.count(old) == count, (src.count(old), old[:90])
    src = src.replace(old, new)
rep('''            is_ground = bool(ratio >= GROUND_CARRY and dark >= GROUND_MIN_AREA)''',
    '''            is_ground = bool(ratio >= GROUND_CARRY and dark >= GROUND_MIN_AREA and nhost >= GROUND_MIN_SHAPES)''')
rep('''        U = np.isin(ids_s, [i for i, _, _ in cand])
''', '''        U = np.isin(ids_s, [i for i, _, _ in cand])
        dark_or_line = (small == A) | thin_s
        near_miss = {}
''')
rep('''            grounds.append(dict(colour=A, panel=panel, hosts=hosts & panel, row=frow))
''', '''            grounds.append(dict(colour=A, panel=panel, hosts=hosts & panel, row=frow))
        log.extend(near_miss.values())
''')
rep('''HOST_SHARE = 0.50         # a lighter shape belongs to the panel when at least this share of its area lies inside the dark field
''', '''HOST_SHARE = 0.50         # a lighter shape belongs to the panel when at least this share of its area lies inside the dark field
SIB_RIM = 0.80            # a same-colour neighbour of a hosted shape is hosted too when this share of its 0.5 mm rim is the dark colour or a thin line (measured: saints letters 0.9-1.0, bull horn highlight 0.6)
GROUND_MIN_SHAPES = 2     # a ground carries shapes, plural; a dark piece with one highlight in it is not a panel
''')
rep('''      3. together with the other such pieces of A within 2 x GROUND_SPAN it forms a field whose
         concavities hold lighter shapes (each at least GROUND_LUM lighter, not the base colour, at
         least HOST_SHARE of its area inside the field) worth at least GROUND_CARRY of the field's
         own dark area, and the field holds at least GROUND_MIN_AREA of dark solid area.''',
'''      3. together with the other such pieces of A within 2 x GROUND_SPAN it forms a field that
         carries lighter shapes: each at least GROUND_LUM lighter, not the base colour, and either at
         least HOST_SHARE inside the field or a same-colour sibling of such a shape that is itself set
         in the dark colour (SIB_RIM). There must be at least GROUND_MIN_SHAPES of them, worth at
         least GROUND_CARRY of the field's own dark area, on at least GROUND_MIN_AREA of dark area.''')
open(p, "w").write(src)
print("ok")
