"""Scratch runner: one case through my engine with timing and the per-pass log."""
import sys, time, json, cProfile, pstats
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import bench
eng = bench.load_module(ROOT / "engines/paint-layers/digitize.py", "digitize")
eng.DEBUG = True
case = sys.argv[1] if len(sys.argv) > 1 else "muuu_127"
cases = {c["name"]: c for c in json.loads((ROOT / "bench_ref/cases_paint.json").read_text())}
c = cases[case]
out = ROOT / "diag/paint/paint-layers/run" / case
out.parent.mkdir(exist_ok=True)
t0 = time.time()
if len(sys.argv) > 2 and sys.argv[2] == "prof":
    pr = cProfile.Profile(); pr.enable()
sheet = eng.digitize(str(ROOT / c["image"]), str(out), **c["args"])
if len(sys.argv) > 2 and sys.argv[2] == "prof":
    pr.disable(); pstats.Stats(pr).sort_stats("cumulative").print_stats(35)
print("seconds %.1f  stitches %d  trims %d  colour changes %d" % (time.time() - t0, sheet["stitches"], sheet["trims"], sheet["colour_changes"]))
for n in sheet["notes"]:
    print("note:", n)
d = json.loads((str(out) + "_stitches.json" and open(str(out) + "_stitches.json").read()))
tiny = sum(1 for col in d["colours"] for b in col["blocks"] if len(b) <= 12)
print("blocks", sum(len(col["blocks"]) for col in d["colours"]), "tiny", tiny)
