"""Margins of the fringe rules.  Every colour without a solid core that the old rule would merge (a larger
colour within 110 RGB), over the three benchmark sources, the degraded saints copies, the synthetic set and
its stress copies.  For the synthetic images the truth says whether the colour is a drawn ink or an
artefact; on the real images every such colour is an artefact (all real inks there have a core).
Columns: nearest larger colour beside it (shade rule), share of the ring held by other thin bands (soft-edge
rule), distance to the blend of its solid neighbours (blend rule), verdict.
fringe_margins.py <engine> [--stress]"""
import sys, os, json; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from p1b_common import *
import fringe_trace as ft
dg = load(sys.argv[1]); S = HERE/"synth"; META = json.loads((S/"synth.json").read_text())
files = [("real", "samples/saints_input.png", None), ("real", "samples/bull_input.png", None), ("real", "samples/frog_input.webp", None)]
files += [("saints copy", "diag/vector/variants/" + f, None) for f in sorted(os.listdir(ROOT/"diag/vector/variants"))]
for name in META:
    files += [("synthetic", "diag/p1b/synth/%s%s" % (name, suf), name) for suf in (".png", "_half.png", "_jpg75.jpg", "_half_jpg75.jpg")]
    if "--stress" in sys.argv:
        files += [("stress", "diag/p1b/synth/_stress/%s%s" % (name, suf), name) for suf in ("_jpg50.jpg", "_jpg30.jpg", "_quarter.png", "_quarter_jpg75.jpg")]
out = []
for kind, path, design in files:
    pal, count, cshare, solid, rows, same, n2 = ft.trace(dg, path)
    assert same, "trace and engine disagree on " + path
    lab = truth = None
    for row in rows:
        if "ring" not in row: continue
        is_ink = False
        if design:
            if lab is None:
                lab, _ = ft.premerge(dg, path); truth = np.load(S/(design + "_truth.npy"))
                if truth.shape != lab.shape: truth = np.asarray(Image.fromarray(truth).resize((lab.shape[1], lab.shape[0]), Image.NEAREST))
            m = lab == row["k"]
            for i, c in enumerate(META[design]["inks"]):
                t = truth == i
                if np.linalg.norm(np.array(c, float) - row["colour"]) < 45 and (m & ndi.binary_dilation(t, iterations=3)).sum() > 0.6*m.sum() and (m & t).sum() > 0.5*t.sum():
                    is_ink = True
        out.append((kind, os.path.basename(path), row, is_ink, pal))
print("%-11s %-34s %-15s %7s  %-8s %-7s %-6s %-6s %s" % ("set", "image", "colour", "px", "truth", "beside", "thin%", "blend", "verdict"))
for kind, f, row, is_ink, pal in sorted(out, key=lambda t: (not t[3], t[2]["verdict"][:6], t[1])):
    print("%-11s %-34s %-15s %7d  %-8s %-7s %-6.0f %-6s %s" % (kind, f, fmt(row["colour"]), row["count"], "INK" if is_ink else "artefact",
          "%.1f" % row["nearest_beside"][0] if row["nearest_beside"] else "-", 100*row["soft"], "%.1f" % row["mix"] if "mix" in row else "-", row["verdict"]))
ink = [t for t in out if t[3]]; art = [t for t in out if not t[3]]
kept = lambda t: "veto" in t[2]
print()
print("drawn inks without a core: %d, kept %d, merged %d" % (len(ink), sum(map(kept, ink)), len(ink) - sum(map(kept, ink))))
print("artefacts without a core:  %d, merged %d, kept (spurious thread) %d" % (len(art), len(art) - sum(map(kept, art)), sum(map(kept, art))))
b = lambda ts: sorted(t[2]["nearest_beside"][0] for t in ts if t[2]["nearest_beside"])
print("shade rule (limit %d): artefacts merged as shades are %.1f-%.1f from the neighbour; kept inks have their nearest larger neighbour at %s" % (
    dg.FRINGE_SHADE_DIST, min(t[2]["nearest_beside"][0] for t in art if "shade" in t[2]["verdict"]), max(t[2]["nearest_beside"][0] for t in art if "shade" in t[2]["verdict"]),
    ", ".join("%.0f" % v for v in sorted(set(round(x) for x in b([t for t in ink if kept(t)])))[:6]) + " ..."))
print("soft-edge rule (limit %.2f): thin-band share is %s for kept inks; %.2f-%.2f for artefacts merged by it" % (
    dg.FRINGE_SOFT_SHARE, "%.2f-%.2f" % (min(t[2]["soft"] for t in ink if kept(t)), max(t[2]["soft"] for t in ink if kept(t))),
    min(t[2]["soft"] for t in art if "soft" in t[2]["verdict"]), max(t[2]["soft"] for t in art if "soft" in t[2]["verdict"])))
bl = [t[2]["mix"] for t in art if "blend" in t[2]["verdict"]]; ki = [t[2]["mix"] for t in ink if kept(t) and "mix" in t[2]]
print("blend rule (limit %d): artefacts merged as blends are %.1f-%.1f from the blend; kept inks with two or more solid neighbours are %.1f-%.1f from it" % (
    dg.FRINGE_MIX_DIST, min(bl), max(bl), min(ki), max(ki)))
