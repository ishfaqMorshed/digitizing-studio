"""bshapes scratch: does a candidate colour have a SOLID CORE somewhere, or does it only occur as a thin fringe?

    <ED python> diag/h2h/bshapes/blend_test.py saints tiger bull ...      (needs <case>_front.pkl)

For every k-means candidate that survives min_share and merge_de: the area it would own (pixels nearest to it or to
its near-duplicates among ALL candidates), how much of that area is deeper than 0.3 / 0.5 mm inside it, the widest
place, and what the engine did with it.
"""
import pickle
import sys

import cv2
import numpy as np

sys.dont_write_bytecode = True
import bfront as bf  # noqa: E402

prep = bf.prep


def core_stats(mask, radii_mm=(0.3, 0.5)):
    """Depth of the mask (distance to its edge), read at 10 px/mm."""
    dt = cv2.distanceTransform(mask.astype(np.uint8), cv2.DIST_L2, 5)
    area = float(mask.sum()) / 100.0
    out = [area]
    for r in radii_mm:
        out.append(float((dt > r * 10).sum()) / 100.0)
    out.append(2 * float(dt.max()) / 10.0)
    return out


def table(name, suffix=""):
    res = pickle.load(open(bf.OUT / (name + suffix + "_front.pkl"), "rb"))
    q = res["qlog"]
    lab, tm, C = q["lab"], res["tmask"], q["centres"]
    L_all = prep.nearest_centre(lab, C)
    L_all[tm] = -1
    rows = []
    print("=" * 110)
    print("%s%s  (source %.3f mm per pixel)" % (name, suffix, res["mm_per_px"]))
    print("  %-8s %7s %9s %9s %9s %8s  %s" % ("colour", "share", "area mm2", ">0.3mm in", ">0.5mm in", "widest", "engine verdict"))
    for d in q["decisions"]:
        if d["why"].startswith(("min_share", "merge_de")):
            continue
        i = d["i"]
        group = [j for j in range(len(C)) if np.linalg.norm(C[j] - C[i]) < 22.0]
        mask = np.isin(L_all, group)
        a, c3, c5, wid = core_stats(mask)
        rows.append((d, a, c3, c5, wid))
        print("  %-8s %7.4f %9.1f %8.1f%% %8.1f%% %7.2f   %s %s" % (d["rgb"], d["share"], a, 100 * c3 / max(a, 1e-9), 100 * c5 / max(a, 1e-9), wid, d["verdict"], d["why"][:70]))
    return rows


if __name__ == "__main__":
    for n in sys.argv[1:]:
        if n.endswith("_c12"):
            table(n[:-4], "_c12")
        else:
            table(n)
