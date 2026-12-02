"""Full-engine robustness: digitize degraded copies of saints and score them with bench.py's scorer against the
frozen reference vector.  variant_bench.py <engine dir> <out dir> [variant ...]"""
import sys, os, time; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from common import *
sys.path.insert(0, str(ROOT)); import bench
engine, out = ROOT/sys.argv[1], ROOT/sys.argv[2]; only = sys.argv[3:]
out.mkdir(parents=True, exist_ok=True)
ref = bench.load_module(ROOT/"bench_ref/digitize.py", "digitize_ref")
eng = bench.load_module(engine/"digitize.py", "digitize")
V = ROOT/"diag/vector/variants"
case0 = CASES["saints"]
files = [("saints_input", ROOT/"samples/saints_input.png")] + [(os.path.splitext(f)[0], V/f) for f in sorted(os.listdir(V))]
cols = ["threads", "colour_changes", "match_within_tol_pct", "exact_match_pct", "bare_fabric_pct", "mean_edge_shift_mm", "stitches", "trims", "stitches_over_7mm"]
print("%-20s" % "variant" + "".join("%-10s" % c[:9] for c in cols))
for tag, path in files:
    if only and tag not in only: continue
    case = dict(case0, name=tag, vector="saints", crops={"letters_story": case0["crops"]["letters_story"], "halo_cross": case0["crops"]["halo_cross"]})
    try:
        eng.digitize(str(path), str(out/tag), **case0["args"])
        m = bench.score(case, out, ref)
        print("%-20s" % tag + "".join("%-10s" % m.get(c, "") for c in cols), flush=True)
    except BaseException as e:
        print("%-20s ERROR %s: %s" % (tag, type(e).__name__, e), flush=True)
