EDITS = []
E = lambda old, new: EDITS.append((old, new))
E('''            if line.any():                           # long and thin''', '''            if line.any() and __import__("os").environ.get("FXM", "1") == "1":                           # long and thin''')
E('''        keep[0] = False
        out |= keep[cc]''', '''        keep[0] = False
        if VARIANT == 0:
            keep[:] = False
        out |= keep[cc]''')
