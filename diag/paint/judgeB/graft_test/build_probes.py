#!/usr/bin/env python3
"""Judge B graft probes: three throw-away engines that test the proposed merge order, built from the
prototypes' files with asserted text replacements (nothing in engines/ is changed).

    python diag/paint/judgeB/graft_test/build_probes.py

  colour_gate/   paint-colour + the two-line gate of paint-flatten (no base layer, no ground rule for
                 painted artwork) + a clean 'too small' refusal instead of a crash.
  hybridA/       paint-layers' stage 2 (paint_plan) fed by paint-colour's detector and paint-colour's
                 finished colour map; the raw nearest-colour map is the 'drawn' picture for texture.
  hybridB/       the same, but paint-colour supplies only the loader and the palette: the raw
                 nearest-colour map goes through paint-layers' own paint_simplify.
"""
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
colour = (ROOT / "engines/paint-colour/digitize.py").read_text()
layers = (ROOT / "engines/paint-layers/digitize.py").read_text()


def swap(src, a, b, count=1):
    assert src.count(a) == count, (src.count(a), a[:80])
    return src.replace(a, b)


TOO_SMALL = '        raise SystemExit("Nothing in this artwork is large enough to stitch at this size. Sizes are in millimetres: for 5 cm enter 50, for 5 inches enter 127.")\n'

# ---------------------------------------------------------------- probe 1: colour_gate
src = colour
src = swap(src, '''    used = [k for k in range(len(cen)) if (lab == k).any()]
    lut = np.full(len(cen) + 1, BG)
    lut[used] = np.arange(len(used))
    return lut[lab], paint_rgb(cen[used])
''', '''    used = [k for k in range(len(cen)) if (lab == k).any()]
    if not used:                                     # judgeB probe: nothing left after the cleaning
''' + TOO_SMALL + '''    lut = np.full(len(cen) + 1, BG)
    lut[used] = np.arange(len(used))
    return lut[lab], paint_rgb(cen[used])
''')
src = swap(src, '''        if paint["painted"]:
            lab0, pal0 = paint_separate(image, width_mm, height_mm)
        else:
''', '''        if paint["painted"]:
            lab0, pal0 = paint_separate(image, width_mm, height_mm)
            base_fill = False                        # judgeB probe (paint-flatten hook 2): no base layer under the whole design
            ground = False                           # ... and no lettering-panel ground rule for painted artwork
        else:
''')
(HERE / "colour_gate").mkdir(exist_ok=True)
(HERE / "colour_gate" / "digitize.py").write_text(src)

# ---------------------------------------------------------------- probes 2 and 3: colour stage 1 + layers stage 2
a = colour.index("# ----------------------------------------------------------------- paint-colour: the colour model")
b = colour.index("# ----------------------------------------------------------------- geometry helpers")
block = colour[a:b]
for old, new in (("paint_lab", "paintc_lab"), ("PAINT_FLAT_MAX", "PAINTC_FLAT_MAX"), ("PAINT_FIT_MAX", "PAINTC_FIT_MAX")):
    block = re.sub(r"\b%s\b" % old, new, block)                 # the three names both prototypes define
block = swap(block, '''    lab[design] = paint_nearest(px, cen)
''', '''    lab[design] = paint_nearest(px, cen)
    raw = lab.copy()                                 # judgeB probe: the drawing before any simplification
''')
block = swap(block, '''    used = [k for k in range(len(cen)) if (lab == k).any()]
    lut = np.full(len(cen) + 1, BG)
    lut[used] = np.arange(len(used))
    return lut[lab], paint_rgb(cen[used])
''', '''    used = [k for k in range(len(cen)) if (lab == k).any()]
    if not used:                                     # judgeB probe: nothing left after the cleaning
''' + TOO_SMALL + '''    lut = np.full(len(cen) + 1, BG)
    lut[used] = np.arange(len(used))
    return lut[lab], paint_rgb(cen[used]), raw, paint_rgb(cen)
''')
old_hook = '''        seen = {}
        lab0, pal0 = separate_colours(rgb, alpha, seen)
        paint = paint_detect(seen)                   # paint-layers hook: complex artwork is recognised from the artwork alone
        if paint:
            lab0, pal0 = paint_colours(image, width_mm, height_mm)
            paint.update(drawn=lab0, drawn_pal=pal0)     # the drawing before simplification: where it is texture
            lab0 = paint_simplify(lab0, pal0)
'''
hook = {
    "hybridA": '''        pm = paint_measure(rgb, alpha)               # judgeB probe: paint-colour's three-measure switch
        if pm["painted"]:
            lab0, pal0, raw, _ = paint_separate(image, width_mm, height_mm)      # paint-colour's finished colour map
            paint = dict(flat_share=round(pm["flat"], 3), palette_fit=round(pm["fit"], 3), marginal=False, drawn=raw)
        else:
            lab0, pal0 = separate_colours(rgb, alpha)
''',
    "hybridB": '''        pm = paint_measure(rgb, alpha)               # judgeB probe: paint-colour's three-measure switch
        if pm["painted"]:
            _, _, raw, pal0 = paint_separate(image, width_mm, height_mm)         # paint-colour's loader and palette only
            paint = dict(flat_share=round(pm["flat"], 3), palette_fit=round(pm["fit"], 3), marginal=False, drawn=raw)
            lab0 = paint_simplify(raw, pal0)             # paint-layers' own simplification of that map
        else:
            lab0, pal0 = separate_colours(rgb, alpha)
''',
}
marker = "# ================================================================= paint-layers: complex artwork"
for name in ("hybridA", "hybridB"):
    src = swap(layers, old_hook, hook[name])
    src = swap(src, marker, block + "\n" + marker)
    (HERE / name).mkdir(exist_ok=True)
    (HERE / name / "digitize.py").write_text(src)
    compile(src, name, "exec")
compile((HERE / "colour_gate" / "digitize.py").read_text(), "colour_gate", "exec")

# ---------------------------------------------------------------- probe 4: hybridC = hybridB, but the planner is handed the drawing BEFORE the viewing blur
src = swap((HERE / "hybridB" / "digitize.py").read_text(), '''    raw = lab.copy()                                 # judgeB probe: the drawing before any simplification
''', '''    raw = np.full(design.shape, BG, np.int32)        # judgeB probe C: the drawing before any simplification AND before the viewing blur
    raw[design] = paint_nearest(paintc_lab(np.clip(rgb, 0, 255))[design], cen)
''')
(HERE / "hybridC").mkdir(exist_ok=True)
(HERE / "hybridC" / "digitize.py").write_text(src)
compile(src, "hybridC", "exec")

# ---------------------------------------------------------------- probe 5: layers_safe = paint-layers as it is, behind paint-colour's switch
plain = colour[a:b]
for old, new in (("paint_lab", "paintc_lab"), ("PAINT_FLAT_MAX", "PAINTC_FLAT_MAX"), ("PAINT_FIT_MAX", "PAINTC_FIT_MAX")):
    plain = re.sub(r"\b%s\b" % old, new, plain)
src = swap(layers, old_hook, '''        pm = paint_measure(rgb, alpha)               # judgeB probe: paint-colour's three-measure switch, nothing else of paint-colour is used
        if pm["painted"]:
            paint = dict(flat_share=round(pm["flat"], 3), palette_fit=round(pm["fit"], 3), marginal=False)
            lab0, pal0 = paint_colours(image, width_mm, height_mm)
            paint.update(drawn=lab0, drawn_pal=pal0)     # the drawing before simplification: where it is texture
            lab0 = paint_simplify(lab0, pal0)
        else:
            lab0, pal0 = separate_colours(rgb, alpha)
''')
src = swap(src, marker, plain + "\n" + marker)
(HERE / "layers_safe").mkdir(exist_ok=True)
(HERE / "layers_safe" / "digitize.py").write_text(src)
compile(src, "layers_safe", "exec")
print("built: colour_gate, hybridA, hybridB, hybridC, layers_safe")
