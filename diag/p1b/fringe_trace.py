"""What merge_fringe_colours sees for every colour that has no solid core, and which of its rules decides:
the share each colour holds in the ring round it, how much of the ring is other thin bands, the nearest
shade candidate, the blend parents and the distance to their blend.
It re-runs the engine's rule step by step on the label map as it is just before the merge and checks that
it reaches the same result as the engine itself (prints MISMATCH otherwise).
fringe_trace.py <engine> [-q] <image> [...]      -q: only the core-less colours"""
import sys, os; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from p1b_common import *


def premerge(dg, path):
    rgb, alpha = dg.load_image(str(ROOT/path)); flat = flat_mask(rgb)
    pal = dg.detect_palette(rgb, flat)
    d = np.stack([np.linalg.norm(rgb.astype(np.float32) - c.astype(np.float32), axis=2) for c in pal], axis=2)
    lab = d.argmin(axis=2); sure = flat | (d.min(axis=2) < 30)
    idx = ndi.distance_transform_edt(~sure, return_distances=False, return_indices=True)
    return lab[idx[0], idx[1]], pal


def trace(dg, path, max_dist=110):
    lab, pal = premerge(dg, path)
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
        if not others: row["verdict"] = "kept: largest colour"; continue
        j = min(others, key=lambda i: dist(k, i)); row["nearest_larger"] = (dist(k, j), j)
        if dist(k, j) >= max_dist: row["verdict"] = "kept: nothing larger within %d (old rule keeps it too)" % max_dist; continue
        m = lab == k; body = ndi.binary_opening(m)
        ring = np.asarray(remap)[lab[ndi.binary_dilation(body if body.any() else m, iterations=r) & ~m]]; ring = ring[ring != k]
        share = np.bincount(ring, minlength=n) / max(1, ring.size)
        row["ring"] = [(float(share[i]), i) for i in np.argsort(-share) if share[i] >= 0.03]
        row["soft"] = 1 - float(share[solid].sum())
        row["nearest_beside"] = min(((dist(k, i), i) for i in others if share[i] >= dg.FRINGE_RING_SHARE), default=None)
        shades = [i for i in others if share[i] >= dg.FRINGE_RING_SHARE and dist(k, i) < dg.FRINGE_SHADE_DIST]
        parents = [i for i in sorted(solid, key=lambda i: -share[i]) if share[i] > 0 and share[i] >= dg.FRINGE_RING_SHARE * share[solid].sum()][:dg.FRINGE_MIX_PARENTS]
        row["parents"] = parents
        if len(parents) >= 2:
            row["mix"] = dg._mix_dist(pal[k], [pal[i] for i in parents]); row["mix2"] = dg._mix_dist(pal[k], [pal[i] for i in parents[:2]])
        if shades:
            j = min(shades, key=lambda i: dist(k, i)); row["verdict"] = "merged: shade of %s beside it" % fmt(pal[j])
        elif share[solid].sum() < 1 - dg.FRINGE_SOFT_SHARE:
            row["verdict"] = "merged: soft edge, old rule, into %s" % fmt(pal[j])
        elif len(parents) >= 2 and row["mix"] < dg.FRINGE_MIX_DIST:
            j = min(parents, key=lambda i: dist(k, i)); row["verdict"] = "merged: blend, into %s" % fmt(pal[j])
        else:
            row["verdict"] = "KEPT as an ink (old rule merged it into %s)" % fmt(pal[j]); row["veto"] = True; continue
        remap = [j if x == k else x for x in remap]
    lab2, pal2 = dg.merge_fringe_colours(lab.copy(), pal.copy())
    mine = sorted(fmt(pal[k]) for k in range(n) if remap[k] == k and count[k]); theirs = sorted(fmt(c) for c in pal2)
    return pal, count, cshare, solid, rows, mine == theirs, len(pal2)


def describe(pal, row):
    s = "   %-15s %7d px  core %.3f" % (fmt(row["colour"]), row["count"], row["core"])
    if "nearest_larger" in row: s += "; nearest larger %s at %.1f" % (fmt(pal[row["nearest_larger"][1]]), row["nearest_larger"][0])
    if "ring" in row:
        s += "; ring: " + ", ".join("%s %.0f%%" % (fmt(pal[j]), 100*sh) for sh, j in row["ring"]) + "; thin bands %.0f%%" % (100*row["soft"])
        if row["nearest_beside"]: s += "; nearest larger beside it at %.1f" % row["nearest_beside"][0]
        if "mix" in row: s += "; blend of %d parents: %.1f (first two: %.1f)" % (len(row["parents"]), row["mix"], row["mix2"])
    return s + "  -> " + row["verdict"]


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "-q"]; quiet = "-q" in sys.argv
    dg = load(args[0])
    for path in args[1:]:
        pal, count, cshare, solid, rows, same, n2 = trace(dg, path)
        print("== %s  palette %d -> %d after merge%s" % (path, len(pal), n2, "" if same else "   MISMATCH with engine"))
        if not quiet:
            for k in solid: print("   %-15s %7d px  core %.3f  solid" % (fmt(pal[k]), count[k], cshare[k]))
        for row in rows: print(describe(pal, row))
