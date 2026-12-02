"""Print what my wrappers logged for a variant:  python3 show_log.py <variant> [section ...] [--cases a,b]"""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent.parent.parent
args = [a for a in sys.argv[1:] if not a.startswith("--")]
only = [a.split("=")[1].split(",") for a in sys.argv[1:] if a.startswith("--cases=")]
var, secs = args[0], args[1:] or ["blend", "dots", "satinize_lost", "halos", "enclosed"]
names = [json.loads(l)["name"] if False else None for l in []]
cases = [c["name"] for c in json.loads((ROOT / "h2h" / "cases.json").read_text())]
for name in cases:
    if only and name not in only[0]:
        continue
    f = ROOT / "out" / "h2h" / "x-vdigitizer" / var / (name + "_log.json")
    if not f.exists():
        continue
    L = json.loads(f.read_text())
    print("=== %s  palette %s  fabric colour %s  threads %s" % (name, L.get("palette"), L.get("background"), len(L.get("threads", []))))
    for s in secs:
        rows = L.get(s, [])
        if not rows:
            continue
        print("  -- %s (%d)" % (s, len(rows)))
        for r in rows:
            print("     " + "  ".join("%s=%s" % (k, v) for k, v in r.items()))
