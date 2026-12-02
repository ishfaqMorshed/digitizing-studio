import sys, os, importlib.util, json
eng, flags, case = sys.argv[1], sys.argv[2], (sys.argv[3] if len(sys.argv) > 3 else "saints")
os.environ["PRACTICE"] = flags
spec = importlib.util.spec_from_file_location("dg", eng + "/digitize.py"); dg = importlib.util.module_from_spec(spec); spec.loader.exec_module(dg)
orig = dg.stitch_colour
def sc(comps, later, fab, angle, warnings, name, text_reset=False):
    items = orig(comps, later, fab, angle, warnings, name, text_reset)
    st = [c for c in comps if c["stroke"]]; so = [c for c in comps if not c["stroke"]]
    print("pass %-10s pieces %3d  strokes %3d (%.0f mm2)  solids %3d (%.0f mm2)  items %d" % (name, len(comps), len(st), sum(c["area"] for c in st), len(so), sum(c["area"] for c in so), len(items)))
    return items
dg.stitch_colour = sc
cases = {c["name"]: c for c in json.load(open("bench_ref/cases.json"))}
c = cases[case]
dg.digitize(c["image"], "diag/lead/tmp_" + case, **c["args"])
print("NOSATIN", getattr(dg, "NOSATIN", None))
