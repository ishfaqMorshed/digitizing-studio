"""Thread count and ink recovery on the synthetic set, straight out of separate_colours.
synth_test.py <engine dir> [-v] [design ...]

A design/variant PASSES when
  * the number of colours holding at least 0.05% of the design equals the number of inks drawn, and
  * every ink (or group of inks that is one thread) owns a label of its own: the commonest label inside
    the ink is not fabric, is not shared with another ink, and covers at least 80% of the ink's interior, and
  * that label does not spill: at least 85% of its pixels lie on the ink (grown by 0.4% of the image size
    for anti-aliasing; pixels marked "either neighbour is fine" in the truth are not counted).
Anything else is reported with the reason."""
import sys, json; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from p1b_common import *
S = HERE/"synth"; META = json.loads((S/"synth.json").read_text())
VARIANTS = [("full", ".png"), ("half", "_half.png"), ("jpg75", "_jpg75.jpg"), ("half_jpg75", "_half_jpg75.jpg")]


def evaluate(dg, name, suffix):
    meta = META[name]
    rgb, alpha = dg.load_image(str(S/(name + suffix)))
    lab, pal = dg.separate_colours(rgb, alpha)
    truth = np.load(S/(name + "_truth.npy"))
    if truth.shape != lab.shape:
        truth = np.asarray(Image.fromarray(truth).resize((lab.shape[1], lab.shape[0]), Image.NEAREST))
    use = used(lab, pal)
    owners, why = {}, []
    for gi, g in enumerate(meta["groups"]):
        m = np.isin(truth, g)
        core = ndi.binary_erosion(m, iterations=2)
        if core.sum() < 0.3 * m.sum():
            core = m
        vals, cnts = np.unique(lab[core], return_counts=True)
        k = int(vals[cnts.argmax()]); rec = cnts.max() / core.sum()
        gname = "+".join(meta["names"][i] for i in g)
        if k == -1:
            why.append("%s became fabric" % gname)
        elif rec < 0.8:
            why.append("%s only %.0f%% in one label" % (gname, 100*rec))
        if k in owners and k != -1:
            why.append("%s MERGED with %s" % (gname, owners[k]))
        elif k != -1:
            grow = ndi.binary_dilation(m, iterations=max(2, round(0.004 * max(lab.shape)))) | (truth == -2)
            prec = (grow & (lab == k)).sum() / max(1, (lab == k).sum())
            if prec < 0.85:
                why.append("%s label spills: only %.0f%% of it is on the ink" % (gname, 100*prec))
        owners.setdefault(k, gname)
    phantom = [k for k in use if k not in owners]
    for k in phantom:
        if meta.get("also_ok") == len(use) and ((truth == -2) & (lab == k)).sum() > 0.7 * (lab == k).sum():
            continue                               # the optional extra thread, sitting on the 'either' pixels
        why.append("extra colour %s %.2f%%" % (fmt(pal[k]), 100*(lab == k).sum()/(lab != -1).sum()))
    if len(use) not in (meta["expected"], meta.get("also_ok")) and not why:
        why.append("count %d" % len(use))
    return len(use), why, [fmt(pal[k]) for k in use]


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "-v"]; verbose = "-v" in sys.argv
    dg = load(args[0]); only = args[1:]
    print("engine %s" % args[0])
    print("%-18s %-8s" % ("design", "inks") + "".join("%-12s" % v for v, _ in VARIANTS))
    fails = []
    for name, meta in META.items():
        if only and name not in only: continue
        row = "%-18s %-8d" % (name, meta["expected"])
        for v, suf in VARIANTS:
            n, why, cols = evaluate(dg, name, suf)
            row += "%-12s" % ("%d %s" % (n, "ok" if not why else "FAIL"))
            if why: fails.append((name, v, n, why))
            if verbose: print("      %s %s: %s" % (name, v, " ".join(cols)))
        print(row, flush=True)
    print("%d design/variant combinations fail" % len(fails))
    for name, v, n, why in fails:
        print("  %-18s %-11s %d colours: %s" % (name, v, n, "; ".join(why)))
