#!/usr/bin/env python3
"""Merge: the flat path beyond the guard. flat_guard.py compares the stitch plans; this compares EVERY file a
flat order writes (stitch plan, DST, machine format, vector, preview, match picture, worksheet) between the
current engine (engines/satin) and the merged one, and the refusal of an order that is too small.

    python diag/paint/merge/flat_outputs.py [engines/paint]

Cases: three of bench_ref/cases.json, the text hold-out, one order with a thread list. Output: diag/paint/merge/flat_outputs/."""
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
import bench  # noqa: E402

new_dir = sys.argv[1] if len(sys.argv) > 1 else "engines/paint"
engines = {"satin": bench.load_module(ROOT / "engines" / "satin" / "digitize.py", "digitize_satin"),
           "new": bench.load_module(ROOT / new_dir / "digitize.py", "digitize_new")}
cases = {c["name"]: c for f in ("cases.json", "cases_holdout.json") for c in json.loads((ROOT / "bench_ref" / f).read_text())}
runs = [(n, cases[n]["image"], cases[n]["args"]) for n in ("bull", "frog", "saints_text")]
runs.append(("bull_threads", cases["bull"]["image"], dict(cases["bull"]["args"], thread_colours=["#000000", "#ffffff", "#c8102e"])))
runs.append(("bull_1mm", cases["bull"]["image"], dict(width_mm=1.0)))
bad = 0
for name, image, args in runs:
    got = {}
    for tag, eng in engines.items():
        out = HERE / "flat_outputs" / tag
        out.mkdir(parents=True, exist_ok=True)
        try:
            eng.digitize(str(ROOT / image), str(out / name), **args)
            got[tag] = {p.name: hashlib.sha256(p.read_bytes().replace(str(out).encode(), b"<out>")).hexdigest() for p in sorted(out.glob(name + "*")) if p.is_file()}
        except SystemExit as e:
            got[tag] = {"SystemExit": str(e)}
    same = got["satin"] == got["new"]
    bad += not same
    print("%-13s %s  (%d files%s)" % (name, "identical" if same else "DIFFERENT", len(got["satin"]),
                                     ": " + ", ".join(k for k in got["satin"] if got["satin"][k] != got["new"].get(k)) if not same else ""))
    if "SystemExit" in got["satin"]:
        print("              both refuse with: %s" % got["new"].get("SystemExit"))
print("\n%s" % ("ALL FILES IDENTICAL to the current engine" if not bad else "%d case(s) differ" % bad))
sys.exit(1 if bad else 0)
