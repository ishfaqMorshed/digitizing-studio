"""What merge_fringe_colours sees for every colour that has no solid core, and which of its rules decides.
It re-runs the engine's rule step by step on the label map as it is just before the merge, and checks that it
reaches the same palette as the engine itself (prints MISMATCH otherwise).
    fringe_trace.py <engine> [-q] <image> [...]      -q: only the core-less colours
Columns per colour: pixels, core share, ring shares (>= 3%), then the measurement behind each rule:
  shade   distance to the nearest larger colour beside it (limit FRINGE_SHADE_DIST)
  blend   distance to the blend of its solid neighbours / of its top neighbours of any kind (limit FRINGE_MIX_DIST)
  thinned the larger colours in reach that it is a dilution of."""
import sys
sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent))
import fx
import numpy as np
from scipy import ndimage as ndi
fmt = fx.fmt


def trace(dg, path, max_dist=110):
    lab, pal = fx.premerge(dg, fx.ROOT/path)
    r = max(2, int(round(0.008 * max(lab.shape)))); n = len(pal)
    count = [int((lab == k).sum()) for k in range(n)]
    cshare = [ndi.binary_erosion(lab == k, iterations=r).sum() / max(count[k], 1) for k in range(n)]
    core = [bool(count[k]) and cshare[k] > dg.FRINGE_CORE_SHARE for k in range(n)]
    solid = [k for k in range(n) if core[k]]
    dist = lambda a, b: float(np.linalg.norm(pal[a] - pal[b]))
    remap = list(range(n)); rows = []
    for k in sorted(range(n), key=lambda i: count[i]):
        if count[k] == 0 or core[k]: continue
        row = dict(k=k, colour=pal[k], count=count[k], core=cshare[k]); rows.append(row)
        others = [j for j in range(n) if j != k and remap[j] == j and count[j] > count[k]]
        reach = [i for i in others if dist(k, i) < max_dist]
        if not reach: row["verdict"] = "kept: nothing larger within %d (the old rule keeps it too)" % max_dist; continue
        row["old"] = min(reach, key=lambda i: dist(k, i))
        m = lab == k; body = ndi.binary_opening(m, iterations=dg.FRINGE_SPECK_OPEN)
        ring = np.asarray(remap)[lab[ndi.binary_dilation(body if body.any() else m, iterations=r) & ~m]]; ring = ring[ring != k]
        share = np.bincount(ring, minlength=n) / max(1, ring.size)
        row["ring"] = [(float(share[i]), int(i)) for i in np.argsort(-share) if share[i] >= 0.03]
        row["thin_share"] = 1 - float(share[solid].sum())
        beside = [int(i) for i in np.argsort(-share) if share[i] >= dg.FRINGE_RING_SHARE]
        row["nearest_beside"] = min(((dist(k, i), i) for i in beside if i in others), default=None)
        shades = [i for i in beside if i in others and dist(k, i) < dg.FRINGE_SHADE_DIST]
        parents = [i for i in sorted(solid, key=lambda i: -share[i]) if share[i] > 0 and share[i] >= dg.FRINGE_RING_SHARE * share[solid].sum()][:dg.FRINGE_MIX_PARENTS]
        top = beside[:dg.FRINGE_MIX_PARENTS]; bands = [i for i in top if i in others]
        thinned = [i for i in reach if any(dg._diluted(pal[k], pal[i], pal[x]) for x in parents if x != i)]
        if len(parents) >= 2: row["mix_solid"] = dg._mix_dist(pal[k], [pal[i] for i in parents])
        if len(top) >= 2: row["mix_any"] = dg._mix_dist(pal[k], [pal[i] for i in top])
        row["thinned"] = thinned
        if shades:
            j = min(shades, key=lambda i: dist(k, i)); row["verdict"] = "merged: shade of %s beside it" % fmt(pal[j]); row["rule"] = "shade"
        elif len(parents) >= 2 and row["mix_solid"] < dg.FRINGE_MIX_DIST:
            j = min(parents, key=lambda i: dist(k, i)); row["verdict"] = "merged: blend of solid neighbours, into %s" % fmt(pal[j]); row["rule"] = "blend"
        elif bands and len(top) >= 2 and row["mix_any"] < dg.FRINGE_MIX_DIST:
            j = min(bands, key=lambda i: dist(k, i)); row["verdict"] = "merged: band in a soft edge, into %s" % fmt(pal[j]); row["rule"] = "band"
        elif thinned:
            j = min(thinned, key=lambda i: dist(k, i)); row["verdict"] = "merged: thin feature of %s diluted by its surroundings" % fmt(pal[j]); row["rule"] = "thinned"
        else:
            row["verdict"] = "KEPT as an ink (the old rule merged it into %s)" % fmt(pal[row["old"]]); row["rule"] = "kept"; continue
        remap = [j if x == k else x for x in remap]
    lab2, pal2 = dg.merge_fringe_colours(lab.copy(), pal.copy())
    mine = sorted(fmt(pal[k]) for k in range(n) if remap[k] == k and count[k]); theirs = sorted(fmt(c) for c in pal2)
    return pal, count, cshare, solid, rows, mine == theirs, len(pal2), lab


def describe(pal, row):
    s = "   %-15s %7d px  core %.3f" % (fmt(row["colour"]), row["count"], row["core"])
    if "ring" in row:
        s += "; ring: " + ", ".join("%s %.0f%%" % (fmt(pal[j]), 100*sh) for sh, j in row["ring"]) + "; thin bands %.0f%%" % (100*row["thin_share"])
        if row["nearest_beside"]: s += "; shade %.1f" % row["nearest_beside"][0]
        if "mix_solid" in row: s += "; blend(solid) %.1f" % row["mix_solid"]
        if "mix_any" in row: s += "; blend(any) %.1f" % row["mix_any"]
        if row["thinned"]: s += "; thinned " + ",".join(fmt(pal[i]) for i in row["thinned"])
    return s + "  -> " + row["verdict"]


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "-q"]; quiet = "-q" in sys.argv
    dg = fx.load(args[0])
    for path in args[1:]:
        pal, count, cshare, solid, rows, same, n2, _ = trace(dg, path)
        print("== %s  palette %d -> %d after merge%s" % (path, len(pal), n2, "" if same else "   MISMATCH with engine"))
        if not quiet:
            for k in solid: print("   %-15s %7d px  core %.3f  solid" % (fmt(pal[k]), count[k], cshare[k]))
        for row in rows: print(describe(pal, row))
