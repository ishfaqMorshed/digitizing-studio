"""Reviewer: whole digitize() time on gradient inputs, baseline against the deliverable."""
import sys, time, json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT/"diag/p1b"))
from p1b_common import load
eng = sys.argv[1]; dg = load(eng); tag = eng.replace("/", "_")
out = HERE/"perf"/"e2e"; out.mkdir(parents=True, exist_ok=True)
for name in sys.argv[2:]:
    p = HERE/name
    t = time.time()
    try:
        r = dg.digitize(str(p), str(out/(tag + "_" + p.stem)), width_mm=80, height_mm=80, machine="Tajima", placement="left-chest")
        s = json.load(open(out/(tag + "_" + p.stem + "_stitches.json")))
        print("%-24s %-40s %6.1f s  threads %d" % (eng, name, time.time() - t, len({tuple(c["rgb"]) for c in s["colours"]})), flush=True)
    except BaseException as e:
        print("%-24s %-40s %6.1f s  ERROR %s: %s" % (eng, name, time.time() - t, type(e).__name__, e), flush=True)
