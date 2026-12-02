"""Score stitch-outs against the SOURCE artwork label map instead of the frozen reference vector (same maths as bench.score).
score_vs_source.py <out/bench/dir> ..."""
import sys, json; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from common import *
sys.path.insert(0, str(ROOT)); import bench
P = 16; TOL = 0.3
print("%-28s %-8s | vs SOURCE labels: within0.3  exact   bare%%  edge_shift | vs frozen vector: within0.3  exact" % ("run", "case"))
for d in sys.argv[1:]:
    met = json.loads((ROOT/d/"metrics.json").read_text())
    for name in ("saints", "bull", "frog"):
        z = np.load(ROOT/("diag/vector/%s_labels.npz" % name)); lab, pal = z["labs"].astype(np.int32), [tuple(int(v) for v in c) for c in z["palv"]]
        data = json.loads((ROOT/d/(name + "_stitches.json")).read_text())
        shift = np.array([lab.shape[1]/P/2 - data["centre"][0], lab.shape[0]/P/2 - data["centre"][1]])
        top = bench.simulate(lab.shape, data["colours"], shift, pal, P)
        design = lab != -1
        wrong, spill, bare = design & (top != lab), ~design & (top != -1), design & (top == -1)
        e = np.zeros(lab.shape, bool); e[:, 1:] |= lab[:, 1:] != lab[:, :-1]; e[1:] |= lab[1:] != lab[:-1]
        depth = ndi.distance_transform_edt(~e)/P
        n = float(design.sum())
        print("%-28s %-8s |                   %6.2f    %6.2f  %5.2f  %6.3f     |                   %6.2f    %6.2f" % (
            d.split("/")[-1], name, 100*(1 - (wrong & (depth > TOL)).sum()/n), 100*(1 - wrong.sum()/n), 100*bare.sum()/n,
            (wrong | spill).sum()/max(e.sum(), 1)/P, met[name]["match_within_tol_pct"], met[name]["exact_match_pct"]))
