"""Run the engine's own ground rule (find_grounds) on a case at a size; print every piece/field
decision with its margin; save a picture of the panel.
usage: ground_rule.py [--engine engines/spike-layers] [--pic] case:size ..."""
import sys, json, importlib.util
import numpy as np
from PIL import Image
args = sys.argv[1:]
eng = "engines/spike-layers"
if "--engine" in args:
    i = args.index("--engine"); eng = args[i + 1]; del args[i:i + 2]
pic = "--pic" in args
args = [a for a in args if a != "--pic"]
spec = importlib.util.spec_from_file_location("dg", eng + "/digitize.py"); dg = importlib.util.module_from_spec(spec); spec.loader.exec_module(dg)
P = dg.PPM
cases = {c["name"]: c for c in json.load(open("bench_ref/cases.json"))}

def load(case, size, vec=None):
    c = cases[case]
    kw = dict(width_mm=size, height_mm=size) if (c.get("width_mm") and c.get("height_mm")) else (dict(height_mm=size) if c.get("height_mm") else dict(width_mm=size))
    vec = vec or "out/bench/baseline/%s_vector.svg" % case      # the engine's own stage-1 vector of the benchmark image
    lab, pal, _ = dg.read_svg(vec, kw.get("width_mm"), kw.get("height_mm"), set())
    lab = dg.clean_tails(lab, len(pal), pal)
    comps = {}
    for ci in range(len(pal)):
        if (lab == ci).any():
            x = dg.analyse_colour(lab, ci)
            if x: comps[ci] = x
    total = {ci: sum(x["area"] for x in c) for ci, c in comps.items()}
    outline = {ci: sum(x["area"] for x in c if x["stroke"]) > 0.5 * total[ci] for ci, c in comps.items()}
    design = lab != -1
    top = max(total, key=total.get)
    base = top if (not outline[top] and dg.luminance(pal[top]) > 40 and total[top] >= 0.40 * design.sum() / P ** 2) else None
    return lab, pal, comps, base

def run(case, size, vec=None, quiet=False):
    lab, pal, comps, base = load(case, size, vec)
    grounds, log = dg.find_grounds(lab, pal, comps, base)
    fields = [r for r in log if r["kind"] == "field"]
    pieces = [r for r in log if r["kind"] == "piece"]
    if not quiet:
        print("\n== %s @ %g mm: base colour %s; %d dark solid pieces examined, %d fields, %d ground(s)" % (
            case, size, dg.colour_name(pal[base]) if base is not None else "none", len(pieces), len(fields), len(grounds)))
        for r in fields:
            print("   FIELD %-10s pieces %2d dark %7.1f mm2 carried %7.1f mm2 shapes %2d  ratio %.2f (limit %.2f, margin %+.2f%s) -> %s%s" % (
                r["colour"], r["pieces"], r["dark_mm2"], r["carried_mm2"], r["shapes_on_it"], r["ratio"], dg.GROUND_CARRY, r["margin"],
                ", MARGINAL" if r["marginal"] else "", r["decision"].upper(),
                "  panel %.0f mm2 in %d piece(s)" % (r["panel_mm2"], r["panel_pieces"]) if "panel_mm2" in r else ""))
        shp = [r for r in log if r["kind"] == "shape" and r["area_mm2"] >= 4]
        if shp:
            on = [r for r in shp if r["decision"] == "on the ground"]; off = [r for r in shp if r["decision"] != "on the ground"]
            print("   shapes: %d on a field (set-in-dark min %.2f), %d refused (max %.2f); limit %.2f" % (
                len(on), min([r["set_in_dark"] for r in on] or [0]), len(off), max([r["set_in_dark"] for r in off] or [0]), dg.SET_IN))
            for r in sorted(off, key=lambda r: -r["set_in_dark"])[:6]:
                print("      refused: %s %.0f mm2 (%s) set-in-dark %.2f" % (r["colour"], r["area_mm2"], r["how"], r["set_in_dark"]))
        for r in [r for r in log if r["kind"] == "siblings"]:
            print("   siblings %s: hosted %.0f of %.0f mm2 = %.2f (limit %.2f, margin %+.2f) -> %s" % (r["colour"], r["seed_mm2"], r["group_mm2"], r["seed_share"], dg.SIB_SEED, r["margin"], r["decision"]))
        det = [r for r in pieces if r["decision"] == "detail on top"]
        if det:
            print("   details on top (inside one lighter shape, limit %.2f): %s" % (dg.INSIDE_ONE, ", ".join(
                "%s %.0fmm2 %.2f" % (r["colour"], r["area_mm2"], r["inside_one"]) for r in det)))
        oth = [r for r in pieces if r["decision"] != "detail on top"]
        if oth:
            print("   candidate pieces (inside-one share; nearest to the %.2f limit: %.2f): %s" % (dg.INSIDE_ONE, max(r["inside_one"] for r in oth),
                  ", ".join("%.0fmm2 %.2f" % (r["area_mm2"], r["inside_one"]) for r in sorted(oth, key=lambda r: -r["area_mm2"])[:12])))
    if pic and grounds:
        img = np.full(lab.shape + (3,), 255, np.uint8)
        for ci, q in enumerate(pal):
            img[lab == ci] = (0.45 * np.array(q) + 140).astype(np.uint8)
        for G in grounds:
            img[G["panel"]] = (40, 40, 40)
            img[G["hosts"]] = (120, 190, 255)
        Image.fromarray(img[::2, ::2]).save("diag/spike/panel_%s_%g.png" % (case, size))
    return grounds, log

if __name__ == "__main__":
    for a in args:
        n, s = a.split(":"); run(n, float(s))
