#!/usr/bin/env python3
"""Hybrid experiment, step B (Digitizer's Python): run Digitizer's engine, exactly as the harness does
(h2h/run_theirs.py run()), on the flat picture of Studio's vector master instead of the customer's image.
Nothing is written into the Digitizer folder.

    <ED>/.venv/bin/python diag/h2h/product/hybrid_run.py bull saints frog fqs
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common  # noqa: E402
import run_theirs  # noqa: E402  (adds the Digitizer package to the path, read-only)
from digitizer import threads  # noqa: E402

OUT = ROOT / "out" / "h2h" / "x-product" / "hybrid"


def main():
    info = json.loads((OUT / "flat_info.json").read_text())
    charts = threads.Charts(ROOT / "out" / "h2h" / "x-product" / "charts-empty")
    for case in common.cases(",".join(sys.argv[1:]), "theirs"):
        name = case["name"]
        c = json.loads(json.dumps(case))
        c["image"] = "out/h2h/x-product/hybrid/%s_flat.png" % name
        c["theirs"]["max_colors"] = min(15, max(8, len(info[name]["colours"])))
        m = run_theirs.run(c, OUT, charts)
        st = m["stats"]
        print("%-10s flat picture has %d colours -> Digitizer: %d stitches, %d trims, %d colours, %.1fs, kinds %s" % (
            name, len(info[name]["colours"]), st["stitches"], st["trims"], st["colors"], m["seconds"],
            {k: v["objects"] for k, v in m["kinds"].items()}), flush=True)
        print("           palette found:", m["palette"], flush=True)


if __name__ == "__main__":
    main()
