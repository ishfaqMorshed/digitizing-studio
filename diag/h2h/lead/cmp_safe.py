import hashlib, json, sys
from pathlib import Path
a, b = Path(sys.argv[1]), Path(sys.argv[2])
same = diff = 0
for f in sorted(a.glob("*_stitches.json")):
    g = b / f.name
    if not g.exists():
        print("%-14s missing in %s" % (f.stem, b)); continue
    ha, hb = hashlib.sha256(f.read_bytes()).hexdigest(), hashlib.sha256(g.read_bytes()).hexdigest()
    if ha == hb:
        same += 1; print("%-14s identical" % f.stem.replace("_stitches", ""))
    else:
        diff += 1
        da, db = json.loads(f.read_text()), json.loads(g.read_text())
        n = lambda d: sum(len(x) for c in d["colours"] for x in c["blocks"])
        print("%-14s DIFFERENT  %d vs %d points, %d vs %d colours" % (f.stem, n(da), n(db), len(da["colours"]), len(db["colours"])))
print("identical %d, different %d" % (same, diff))
