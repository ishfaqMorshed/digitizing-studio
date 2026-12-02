"""Second line of defence: switch off one criterion of the ground rule at a time and see whether the
bull or the frog would then get a ground, and how saints moves. Also saints rotated 90 degrees."""
import sys
sys.argv = [sys.argv[0]]
sys.path.insert(0, "diag/spike")
import numpy as np
import ground_rule as gr
dg = gr.dg
def table(tag):
    for case, sizes in (("saints", (70, 80, 88, 100)), ("bull", (55, 67, 80)), ("frog", (50, 72.1))):
        for s in sizes:
            lab, pal, comps, base = gr.load(case, s)
            g, log = dg.find_grounds(lab, pal, comps, base)
            f = [r for r in log if r["kind"] == "field"]
            best = max(f, key=lambda r: r["ratio"]) if f else None
            print("  %-22s %-6s %5g mm: grounds %d; highest field ratio %s" % (tag, case, s, len(g),
                  "%.2f (%s, dark %.0f mm2, shapes in field %d)" % (best["ratio"], best["colour"], best["dark_mm2"], best["shapes_in_field"]) if best else "none (no candidate piece)"))
print("as shipped:"); table("as shipped")
keep = dg.INSIDE_ONE; dg.INSIDE_ONE = 9.0
print("without criterion 2 (inside one lighter shape):"); table("no inside-one test"); dg.INSIDE_ONE = keep
keep = dg.SET_IN; dg.SET_IN = 0.0
print("without the set-in-dark test:"); table("no set-in test"); dg.SET_IN = keep
keep = (dg.INSIDE_ONE, dg.SET_IN, dg.GROUND_MIN_SHAPES); dg.INSIDE_ONE, dg.SET_IN, dg.GROUND_MIN_SHAPES = 9.0, 0.0, 1
print("without inside-one, set-in and shape count (ratio and area only):"); table("ratio only")
dg.INSIDE_ONE, dg.SET_IN, dg.GROUND_MIN_SHAPES = keep
# rotation: the rule on saints turned 90 degrees
lab, pal, comps, base = gr.load("saints", 88)
lab = np.rot90(lab).copy()
comps = {}
for ci in range(len(pal)):
    if (lab == ci).any():
        x = dg.analyse_colour(lab, ci)
        if x: comps[ci] = x
g, log = dg.find_grounds(lab, pal, comps, None)
f = [r for r in log if r["kind"] == "field" and r["decision"] == "ground"]
print("saints 88 mm rotated 90 degrees: grounds %d, %s" % (len(g), ["ratio %.2f panel %.0f mm2 shapes %d" % (r["ratio"], r["panel_mm2"], r["shapes_on_it"]) for r in f]))
