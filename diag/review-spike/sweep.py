"""Reviewer's stability sweep: run the REAL engine (digitize()) on the benchmark inputs at many sizes
and options, and keep the worksheet (decision log) and stitch plan of each run.
usage: sweep.py <engine dir> <out dir> name=case:size[:opt=val,...] ..."""
import importlib.util, json, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
eng_dir, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
out.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(eng_dir))
spec = importlib.util.spec_from_file_location("digitize", eng_dir / "digitize.py")
eng = importlib.util.module_from_spec(spec); spec.loader.exec_module(eng)
cases = {c["name"]: c for c in json.loads((ROOT / "bench_ref" / "cases.json").read_text())}
for a in sys.argv[3:]:
    name, rest = a.split("=", 1)
    parts = rest.split(":")
    case, size = parts[0], float(parts[1])
    c = cases[case]
    args = dict(c["args"])
    for k in ("width_mm", "height_mm"):
        if k in args:
            args[k] = size
    if len(parts) > 2:
        for kv in parts[2].split(","):
            k, v = kv.split("~")
            args[k] = {"True": True, "False": False}.get(v, v)
            if k == "bold":
                args[k] = float(v)
    t0 = time.time()
    try:
        s = eng.digitize(str(ROOT / c["image"]), str(out / name), **args)
        print("%-22s ok %5.1f s  stitches %d trims %d cc %d" % (name, time.time() - t0, s["stitches"], s["trims"], s["colour_changes"]), flush=True)
    except BaseException as e:
        print("%-22s ERROR %s: %s" % (name, type(e).__name__, e), flush=True)
