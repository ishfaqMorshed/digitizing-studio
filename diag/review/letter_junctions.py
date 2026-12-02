"""Package 4 step D relies on package 2's junction roles to keep satin letters free of star-bursts.
Apply the prototype's own junction test (engines/x-outlines stroke_stitches, lines 685-724) to the shapes
step D would promote to columns (silver letters, red flames on saints) and to the black outline network
it was designed for, and count what happens at each skeleton node of degree >= 3."""
import sys, os, json, importlib.util
from collections import defaultdict
import numpy as np
from scipy import ndimage as ndi
os.environ["OUTL_FIX"] = "junction,taper,spur,reach,stagger"
spec = importlib.util.spec_from_file_location("ox", "engines/x-outlines/digitize.py"); ox = importlib.util.module_from_spec(spec); spec.loader.exec_module(ox)
P = ox.PPM
lab, pal, _ = ox.read_svg("bench_ref/saints_vector.svg", 88, 88, set())
lab = ox.clean_tails(lab, len(pal))
min_hw = ox.MIN_OUTLINE / 2
def nodes_of(m, sl):
    dt = ndi.distance_transform_edt(m)
    off = (sl[0].start, sl[1].start)
    branches = ox.skeleton_branches(m, dt, 0)
    deg = defaultdict(int)
    for u, v, _ in branches: deg[u] += 1; deg[v] += 1
    edges = [(u, v, ox.prep_branch(p, dt, deg[u] == 1, deg[v] == 1, False, m, off)) for u, v, p in branches]
    adj = defaultdict(list)
    for i, (u, v, _) in enumerate(edges):
        adj[u].append(i)
        if v != u: adj[v].append(i)
    res = []
    for node in adj:
        if deg[node] < 3: continue
        arms = []
        for i in adj[node]:
            u, v, a = edges[i]
            for end, at in ((0, u), (1, v)):
                if at != node: continue
                seg = a if end == 0 else a[::-1]
                d = seg[min(len(seg) - 1, int(2.0 * P)), :2] - seg[0, :2]
                nn = np.linalg.norm(d)
                if nn > 1e-6: arms.append((i, end, seg, d / nn))
        if len(arms) < 3: res.append(("few", 0, 0, 0)); continue
        best = min(((float(np.dot(p[3], q[3])), x, y) for x, p in enumerate(arms) for y, q in enumerate(arms) if x < y))
        thru = [arms[best[1]], arms[best[2]]]
        R = float(thru[0][2][0, 2])
        def hw_of(seg):
            s_ = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(seg[:, :2], axis=0).T))])
            band = (s_ >= R) & (s_ <= R + 1.5)
            return float(np.median(seg[band, 2])) if band.any() else float(seg[-1, 2])
        ht = max(float(np.mean([hw_of(t[2]) for t in thru])), min_hw)
        hj = max(hw_of(arms[x][2]) for x in range(len(arms)) if x not in best[1:])
        angle = np.degrees(np.arccos(np.clip(-best[0], -1, 1)))    # deviation of the 'through' pair from straight
        if R > 1.7 * ht + 0.2: res.append(("blob", R, ht, hj))
        elif hj > 1.3 * ht: res.append(("wrong", R, ht, hj))      # a wider line is made to JOIN a narrower 'through' line
        elif angle > 40: res.append(("bent", R, ht, hj))          # the 'through' pair is not a through line at all
        else: res.append(("ok", R, ht, hj))
    tips = sum(1 for d in deg.values() if d == 1)
    return res, tips, len(branches)
for label, rgb in (("silver letters", (206, 206, 206)), ("red flames", (234, 1, 12)), ("black network", (0, 0, 0))):
    ci = [i for i, q in enumerate(pal) if tuple(q) == rgb][0]
    cc, n = ndi.label(lab == ci, structure=np.ones((3, 3)))
    tot = defaultdict(int); ntips = nbr = npieces = 0; Rs = []
    for k, sl in enumerate(ndi.find_objects(cc), 1):
        sl = ox.padded(sl, lab.shape); m = cc[sl] == k
        a = m.sum() / P ** 2
        if a < 4: continue
        if a >= 12: m = ox.fill_thin_holes(m, lab[sl], None)
        res, tips, nb = nodes_of(m, sl)
        npieces += 1; ntips += tips; nbr += nb
        for r in res:
            tot[r[0]] += 1
            if r[0] == "blob": Rs.append(r[1] / max(r[2], 1e-6))
    n3 = sum(tot.values())
    print("%-15s pieces %2d  branches %3d  free tips %3d  nodes(deg>=3) %3d :  handled as plain junction %d (%.0f%%) | skipped as 'blob' %d (%.0f%%) | wider line made to JOIN a narrower one %d | 'through' pair bent > 40 deg %d" % (
        label, npieces, nbr, ntips, n3, tot["ok"], 100 * tot["ok"] / max(n3, 1), tot["blob"], 100 * tot["blob"] / max(n3, 1), tot["wrong"], tot["bent"]))
