EDITS = []
E = lambda old, new: EDITS.append((old, new))

E('''    n = len(pal)
    plab = paint_lab(pal)
    lab[:] = paint_merge_small(lab, n)
    design = lab != BG
    area = np.bincount(lab[design], minlength=n) / PPM ** 2
    dE = np.linalg.norm(plab[:, None] - plab[None], axis=2)
    drawn = paint_place(seen["drawn"], lab)
''', '''    n = len(pal)
    plab, names = paint_lab(pal), paint_names(pal)
    design = lab != BG
    area = np.bincount(lab[design], minlength=n) / PPM ** 2
    dE = np.linalg.norm(plab[:, None] - plab[None], axis=2)
    drawn = paint_place(seen["drawn"], lab)
''')
E('''    texture = paint_texture(drawn) if drawn is not None else np.zeros(lab.shape, bool)
    strays = paint_strays(lab, plab, design, texture)
    lab[:] = paint_merge_small(lab, n)
''', '''    texture = paint_texture(drawn) if drawn is not None else np.zeros(lab.shape, bool)
    fur = np.zeros(lab.shape, bool)                  # every tone field: line work is kept outside them only
    for ramp in paint_ramps(lab, plab, area):
        fur |= paint_field(lab, ramp, texture, design)
    lab[:] = paint_merge_small(lab, plab, fur)
    strays = paint_strays(lab, plab, design, texture)
    lab[:] = paint_merge_small(lab, plab, fur)
''')
E('''        name = colour_name(pal[c])
        thread = "%s #%02x%02x%02x" % ((name,) + tuple(int(v) for v in pal[c]))
        angle = FILL_ANGLES[rank % len(FILL_ANGLES)]
        # 2. the pieces''', '''        name = thread = names[c]
        angle = FILL_ANGLES[rank % len(FILL_ANGLES)]
        # 2. the pieces''')
E('''        DECISIONS.append(dict(kind="paint ramp", shades=[colour_name(pal[i]) for i in r_], rgb=[[int(v) for v in pal[i]] for i in r_],
                              base=colour_name(b_[0][0]) if b_ else None, base_rgb=[int(v) for v in b_[0][0]] if b_ else None,''',
  '''        DECISIONS.append(dict(kind="paint ramp", shades=[names[i] for i in r_], rgb=[[int(v) for v in pal[i]] for i in r_],
                              base=names[b_[0][0]] if b_ else None, base_rgb=[int(v) for v in pal[b_[0][0]]] if b_ else None,''')
E('''        b_ = [(pal[b], g) for b, g in zip(bases, gmask) if b in r_]''', '''        b_ = [(b, g) for b, g in zip(bases, gmask) if b in r_]''')
E('''                     "An open ground of %s lies under the texture (fur)." % ", ".join("%s #%02x%02x%02x" % ((colour_name(pal[b]),) + tuple(int(v) for v in pal[b])) for b in bases)
''', '''                     "An open ground of %s lies under the texture (fur)." % ", ".join(names[b] for b in bases)
''')
