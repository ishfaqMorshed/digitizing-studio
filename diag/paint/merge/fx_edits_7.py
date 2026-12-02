EDITS = []
E = lambda old, new: EDITS.append((old, new))
E('''    lines = paint_lines(lab, out, plab, fields)      # line work stays as drawn: the majority filter is for tone, not for ink
    out[lines] = lab[lines]
''', '''    src = drawn if __import__("os").environ.get("FXD", "1") == "1" else lab
    lines = paint_lines(src, out, plab, fields)      # line work stays as drawn: the majority filter is for tone, not for ink
    out[lines] = src[lines]
''')
