"""Every pair of histogram bins the valley test could be asked about (two bins with enough flat pixels whose
centroids are closer than merge_dist), over the whole corpus, with what is known about the pair:
    the RGB distance, the largest channel step, the CIEDE2000 difference, how dark the pair is, the half-way ratio,
    and the truth (synthetic designs: the two bins belong to one ink, to two inks that are one thread, or to two threads;
    real artwork: 'saints gold/orange' is two threads, every other pair is one thread because the baseline label map must not change).
Written once to _valley_pairs.json; valley_scan.py --table prints the pairs with a ratio under 0.5."""
import sys, json
sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent))
import fx
import numpy as np
from skimage.color import rgb2lab, deltaE_ciede2000
OUT = fx.HERE/"_valley_pairs.json"


def lab(c): return rgb2lab(np.array(c, float).reshape(1, 1, 3)/255.0).reshape(3)


def pairs(job):
    e = job; dg = fx.load("diag/fix-palette/eng/n60")
    rgb, alpha = dg.load_image(str(fx.ROOT/e["path"])); flat = fx.flat_mask(rgb)
    px = rgb[flat].astype(np.int64)
    key = (px[:, 0] >> 4) * 256 + (px[:, 1] >> 4) * 16 + (px[:, 2] >> 4)
    uniq, inv, cnt = np.unique(key, return_inverse=True, return_counts=True)
    cents = np.stack([np.bincount(inv, weights=px[:, i]) for i in range(3)], axis=1) / cnt[:, None]
    mc = max(40, int(1e-4 * rgb.shape[0] * rgb.shape[1]))
    big = [i for i in np.argsort(-cnt) if cnt[i] >= mc]
    hist = dg._flat_histogram(px); out = []
    inks = None
    if "truth" in e:
        meta = json.loads((fx.ROOT/e["truth"]).parent.joinpath("synth.json" if "review" not in e["truth"] else "meta.json").read_text())[e["design"]]
        inks = np.array(meta["inks"], float); grp = {i: gi for gi, g in enumerate(e["groups"]) for i in g}
    for x, i in enumerate(big):
        for j in big[x + 1:]:
            a, b = cents[i], cents[j]; d = float(np.linalg.norm(a - b))
            if d >= 30: continue
            na, nb, nm = dg._peak_count(hist, a), dg._peak_count(hist, b), dg._peak_count(hist, (a + b)/2)
            truth = "?"
            if inks is not None:
                ia, ib = int(np.argmin(np.linalg.norm(inks - a, axis=1))), int(np.argmin(np.linalg.norm(inks - b, axis=1)))
                da, db = float(np.linalg.norm(inks[ia] - a)), float(np.linalg.norm(inks[ib] - b))
                if max(da, db) > 12: truth = "blend"          # at least one bin is not an ink (ramp, halo, gradient)
                elif ia == ib: truth = "one ink"
                elif grp[ia] == grp[ib]: truth = "duplicate"   # two drawn values that are one thread
                else: truth = "two threads"
            elif e["design"] == "saints":
                g, o = np.array([253, 190, 12.]), np.array([254, 160, 11.])
                near = lambda c, t: np.linalg.norm(c - t) < 14
                truth = "two threads" if (near(a, g) and near(b, o)) or (near(a, o) and near(b, g)) else "one thread"
            else:
                truth = "one thread"
            out.append(dict(set=e["set"], img=e["path"].split("/")[-1], a=[round(v, 1) for v in a], b=[round(v, 1) for v in b], d=round(d, 1),
                            step=round(float(np.abs(a - b).max()), 1), de=round(float(deltaE_ciede2000(lab(a), lab(b))), 1),
                            dark=round(float(max(a.max(), b.max())), 1), na=na, nb=nb, nm=nm, ratio=round(nm/max(1, min(na, nb)), 3), truth=truth))
    return out


if __name__ == "__main__":
    if not OUT.exists() or "--fresh" in sys.argv:
        from concurrent.futures import ProcessPoolExecutor
        entries = fx.synth(False) + fx.synth(True) + fx.real()
        rows = []
        with ProcessPoolExecutor(max_workers=6) as ex:
            for r in ex.map(pairs, entries, chunksize=1): rows += r
        OUT.write_text(json.dumps(rows))
    rows = json.loads(OUT.read_text())
    print("%d pairs of bins closer than 30 RGB over the corpus" % len(rows))
    if "--table" in sys.argv:
        print("%-9s %-40s %-20s %-20s %5s %5s %5s %5s %7s  %s" % ("set", "image", "bigger bin", "smaller bin", "RGB", "step", "dE00", "dark", "ratio", "truth"))
        for r in sorted(rows, key=lambda r: (r["truth"], r["ratio"])):
            if r["ratio"] < 0.5 and r["set"] != "reviewer perf":
                print("%-9s %-40s %-20s %-20s %5.1f %5.1f %5.1f %5.0f %7.3f  %s" % (r["set"][:9], r["img"][:40], tuple(r["a"]), tuple(r["b"]), r["d"], r["step"], r["de"], r["dark"], r["ratio"], r["truth"]))
