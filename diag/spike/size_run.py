"""Hold-out sizes: run an engine on a benchmark case at other sizes and score it with bench.py's own
score() (bench.py and bench_ref are not edited). usage: size_run.py <engine dir> <out root> case:size ..."""
import sys, json, time, importlib.util
from pathlib import Path
spec = importlib.util.spec_from_file_location("bench", "bench.py"); bench = importlib.util.module_from_spec(spec); spec.loader.exec_module(bench)
ref = bench.load_module(bench.REF / "digitize.py", "digitize_ref")
engine, root = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
sys.path.insert(0, str(engine))
eng = bench.load_module(engine / "digitize.py", "digitize")
cases = {c["name"]: c for c in json.load(open("bench_ref/cases.json"))}
rows = {}
for a in sys.argv[3:]:
    name, size = a.split(":"); size = float(size)
    c = json.loads(json.dumps(cases[name]))
    for k in ("width_mm", "height_mm"):
        if k in c: c[k] = size
        if k in c["args"]: c["args"][k] = size
    out = root / ("%s_%g" % (name, size)); out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    sheet = eng.digitize(str(bench.ROOT / c["image"]), str(out / name), **c["args"])
    m = bench.score(c, out, ref); m["seconds"] = round(time.time() - t0, 1)
    g = [d for d in sheet.get("decisions", []) if d.get("kind") == "field" and d.get("decision") == "ground"]
    m["grounds"] = len(g); m["ground_ratio"] = [d["ratio"] for d in g]; m["passes_names"] = [x["name"] for x in sheet["colours"]]
    rows[a] = m
    print("%-12s within %.2f exact %.2f bare %.2f stitches %d trims %d cc %d over7 %d overbuilt %.2f hot %.2f sec %.1f grounds %d %s  order: %s" % (
        a, m["match_within_tol_pct"], m["exact_match_pct"], m["bare_fabric_pct"], m["stitches"], m["trims"], m["colour_changes"], m["stitches_over_7mm"],
        m["overbuilt_pct"], m["needle_hot_pct"], m["seconds"], m["grounds"], m["ground_ratio"], ">".join(m["passes_names"])))
(root / "metrics.json").write_text(json.dumps(rows, indent=1))
