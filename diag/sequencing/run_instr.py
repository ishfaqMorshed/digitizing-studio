import sys, json, pickle, importlib.util
from pathlib import Path
ROOT = Path(".").resolve()
spec = importlib.util.spec_from_file_location("digitize_instr", ROOT / "diag/sequencing/instr/digitize.py")
eng = importlib.util.module_from_spec(spec); spec.loader.exec_module(eng)
cases = json.loads((ROOT / "bench_ref/cases.json").read_text())
only = set(sys.argv[1].split(",")) if len(sys.argv) > 1 else None
out = ROOT / "diag/sequencing/trace"; out.mkdir(exist_ok=True)
for case in cases:
    if only and case["name"] not in only: continue
    eng.TRACE.clear()
    sheet = eng.digitize(str(ROOT / case["image"]), str(out / case["name"]), **case["args"])
    tr = dict(eng.TRACE)
    # item_comp contains id(comps): drop the ids
    pickle.dump(tr, open(out / (case["name"] + "_trace.pkl"), "wb"))
    print(case["name"], "trims", sheet["trims"], "cc", sheet["colour_changes"], "stitches", sheet["stitches"])
