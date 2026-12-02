EDITS = []
E = lambda old, new: EDITS.append((old, new))
E('''        keep = (length >= PAINT_INK_MIN) & held
        if VARIANT == 2:
            dark = np.bincount(cc[mk], weights=(plab[:, 0][coarse[mk]] - plab[k, 0]), minlength=m + 1) > 0
            keep |= (length >= PAINT_LINE_MIN) & dark
''', '''        keep = (length >= PAINT_INK_MIN) & held
        if VARIANT == 2:
            dark = np.bincount(cc[mk], weights=(plab[:, 0][coarse[mk]] - plab[k, 0]), minlength=m + 1) > 0
            keep |= (length >= PAINT_LINE_MIN) & dark
        if VARIANT in (3, 4, 5):
            near = cv2.dilate(cc.astype(np.float32), one).astype(np.int32)
            ring = (near > 0) & ~mk & (coarse != BG)
            tot = np.bincount(near[ring], minlength=m + 1)
            own = np.bincount(near[ring], weights=(coarse[ring] == k), minlength=m + 1)
            keep = (length >= (PAINT_INK_MIN if VARIANT == 3 else PAINT_LINE_MIN)) & (own < float(__import__("os").environ.get("FXS", "0.33")) * tot)
            if VARIANT != 5:
                keep &= held
''')
