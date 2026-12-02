"""Is a benchmark run numerically identical to the baseline run?  Compares every metric in metrics.json
(except seconds) and the bytes of <case>.dst, <case>_vector.svg and <case>_stitches.json.
bench_identity.py out/bench/<name>"""
import sys, json, hashlib
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
a, b = ROOT/"out/bench/baseline", ROOT/sys.argv[1]
ma, mb = json.loads((a/"metrics.json").read_text()), json.loads((b/"metrics.json").read_text())
ma = {m["case"] if "case" in m else m.get("name"): m for m in (ma if isinstance(ma, list) else ma.values())} if not (isinstance(ma, dict) and "saints" in ma) else ma
mb = {m["case"] if "case" in m else m.get("name"): m for m in (mb if isinstance(mb, list) else mb.values())} if not (isinstance(mb, dict) and "saints" in mb) else mb
bad = 0
for case in ("saints", "bull", "frog", "bull_cap"):
    diff = {k: (ma[case][k], mb[case].get(k)) for k in ma[case] if k != "seconds" and ma[case][k] != mb[case].get(k)}
    files = {}
    for suf in (".dst", "_vector.svg", "_stitches.json"):
        ha, hb = (hashlib.sha256((d/(case + suf)).read_bytes()).hexdigest() for d in (a, b))
        files[suf] = ha == hb
    ok = not diff and all(files.values()); bad += not ok
    print("%-9s metrics identical: %-5s (%d compared)  dst %s  vector.svg %s  stitches.json %s  seconds %.1f vs %.1f%s" % (
        case, not diff, len(ma[case]) - 1, *("same" if files[s] else "DIFFERENT" for s in (".dst", "_vector.svg", "_stitches.json")),
        ma[case]["seconds"], mb[case]["seconds"], "" if not diff else "  " + str(diff)))
sys.exit(1 if bad else 0)
