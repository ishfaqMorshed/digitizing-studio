"""End to end: the whole engine (digitize) on the synthetic set at 80 mm wide, pique.  Thread count is read
from <out>_stitches.json the way bench.py does (distinct rgb in the stitch sequence).  This also shows
whether keeping more thin colours trips anything later in the pipeline.
e2e.py <engine> [<engine> ...]"""
import sys, json, time, traceback; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from p1b_common import *
S = HERE/"synth"; META = json.loads((S/"synth.json").read_text())
VAR = [("full", ".png"), ("half", "_half.png"), ("jpg75", "_jpg75.jpg")]
for e in sys.argv[1:]:
    dg = load(e); out = HERE/"e2e"/e.split("/")[-1]; out.mkdir(parents=True, exist_ok=True)
    print("engine %s" % e); print("%-18s %-6s" % ("design", "inks") + "".join("%-26s" % v for v, _ in VAR)); bad = 0; t0 = time.time()
    for name, meta in META.items():
        row = "%-18s %-6d" % (name, meta["expected"])
        for v, suf in VAR:
            try:
                dg.digitize(str(S/(name + suf)), str(out/(name + "_" + v)), width_mm=80, machine="Tajima", placement="left-chest")
                seq = json.loads((out/(name + "_" + v + "_stitches.json")).read_text())["colours"]
                threads = len({tuple(c["rgb"]) for c in seq}); st = sum(len(b) for c in seq for b in c["blocks"])
                ok = threads in (meta["expected"], meta.get("also_ok")); bad += not ok
                row += "%-26s" % ("%d threads %s %5d st" % (threads, "ok  " if ok else "FAIL", st))
            except BaseException as ex:
                bad += 1; row += "%-26s" % ("ERROR " + type(ex).__name__)
                print("   %s %s: %s" % (name, v, traceback.format_exc().strip().splitlines()[-1]))
        print(row, flush=True)
    print("%d of %d not at the expected thread count; %.0f s" % (bad, len(META)*len(VAR), time.time() - t0))
