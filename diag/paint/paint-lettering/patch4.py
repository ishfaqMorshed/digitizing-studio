"""Fourth patch: the keyline of a letter is stitched as a keyline (satin or run stretch by stretch), not at the 1.1 mm outline minimum."""
from pathlib import Path
f = Path(__file__).resolve().parents[3] / "engines" / "paint-lettering" / "digitize.py"
s = f.read_text()

def rep(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old[:70])
    s = s.replace(old, new, 1)

# revert hook 7
rep('''            as_run = c["med"] < (MIN_SATIN if (fine or fab.get("paint")) else 0.7)    # hairlines are run stitch, not satin (PAINT HOOK 7: complex artwork keeps its outlines satin down to MIN_SATIN)
''', '''            as_run = c["med"] < (MIN_SATIN if fine else 0.7)    # hairlines are run stitch, not satin
''')
rep('''            key = bool(thin and c.get("on_ground"))          # a keyline on a ground: satin or run stretch by stretch
            if key:
                fine = False
            blocks = stroke_stitches(m, c["dt"], fab, as_run, fine, 0.25 if fine else MIN_OUTLINE / 2, off,
                                     mixed=key, avoid=ctx["letters"][sl] if key else None)
''', '''            key = bool(thin and (c.get("on_ground") or c.get("keyline")))    # a keyline on a ground (PAINT HOOK 7: or round a free-standing letter): satin or run stretch by stretch
            if key:
                fine = False
            blocks = stroke_stitches(m, c["dt"], fab, as_run, fine, 0.25 if fine else MIN_OUTLINE / 2, off,
                                     mixed=key, avoid=(c["avoid"] if c.get("keyline") else ctx["letters"][sl]) if key else None)
''')
rep('''        for x in split_comp(m, sl, lab.shape):
            if on:                                   # the ground shows where a hairline is not stitched, so keep all but specks
''', '''        for x in split_comp(m, sl, lab.shape):
            if keyed is not None and x["stroke"]:    # PAINT HOOK 5b: a line that follows a letter is its keyline, kept like a keyline on a ground
                kk = keyed[x["sl"]]
                if kk.any() and ndi.binary_dilation(kk, iterations=int(PAINT_KEY_NEAR * PPM))[x["m"]].mean() >= 0.5:
                    x["keyline"], x["avoid"] = True, kk
                    if not (x["p90"] < 0.25 or (x["p90"] < KEY_SATIN_OFF and x["length"] < 3)):
                        comps.append(x)
                    continue
            if on:                                   # the ground shows where a hairline is not stitched, so keep all but specks
''')
rep('''PAINT_LETTER_MIN = 3.0 ''', '''PAINT_KEY_NEAR = 0.3      # mm, a dark line with at least half of itself this close to such shapes is their keyline
PAINT_LETTER_MIN = 3.0 ''')
rep('''"strokes where the strokes allow it, with the keyline as satin on top. Not yet sewn."''',
    '''"strokes where the strokes allow it; their keyline is stitched on top, satin where it is drawn at satin width and run stitch where it is a hairline. Not yet sewn."''')
f.write_text(s)
print("patched 4")
