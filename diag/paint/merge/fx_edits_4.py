EDITS = []
E = lambda old, new: EDITS.append((old, new))
E('''    both = (fine != BG) & (coarse != BG) & ~fields
    lost = np.zeros(fine.shape, bool)
    lost[both] = (np.linalg.norm(plab[:, None] - plab[None], axis=2) > PAINT_NEAR_TONE)[fine[both], coarse[both]]
    cc, m = ndi.label(lost, structure=np.ones((3, 3)))
    rim = lost & ~(cv2.erode(lost.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0)
    return (np.bincount(cc[rim], minlength=m + 1) / 2.0 >= PAINT_INK_MIN * PPM)[cc] & lost
''', '''    both, one = (fine != BG) & (coarse != BG) & ~fields, np.ones((3, 3), np.uint8)
    lost = np.zeros(fine.shape, bool)
    lost[both] = (np.linalg.norm(plab[:, None] - plab[None], axis=2) > PAINT_NEAR_TONE)[fine[both], coarse[both]]
    out = np.zeros(fine.shape, bool)
    for k in np.unique(fine[lost]):
        mk = lost & (fine == k)
        cc, m = ndi.label(mk, structure=one)
        rim = mk & ~(cv2.erode(mk.astype(np.uint8), one) > 0)
        length = np.bincount(cc[rim], minlength=m + 1) / 2.0 / PPM
        held = np.zeros(m + 1, bool)
        held[np.unique(cc[mk & (cv2.dilate((coarse == k).astype(np.uint8), one) > 0)])] = True
        keep = (length >= PAINT_INK_MIN) & held
        if VARIANT == 2:
            dark = np.bincount(cc[mk], weights=(plab[:, 0][coarse[mk]] - plab[k, 0]), minlength=m + 1) > 0
            keep |= (length >= PAINT_LINE_MIN) & dark
        keep[0] = False
        out |= keep[cc]
    return out
''')
E('''def paint_lines(fine, coarse, plab, fields):''', '''VARIANT = int(__import__("os").environ.get("FXV", "1"))


def paint_lines(fine, coarse, plab, fields):''')
