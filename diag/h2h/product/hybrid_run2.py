#!/usr/bin/env python3
"""Hybrid experiment, step B2 (Digitizer's Python): the same as hybrid_run.py, but Digitizer's own
colour reduction (prep.quantize: k-means, merging of colours closer than 22 Lab units, dropping of
'blend' colours) is replaced, for this run only, by a function that keeps exactly the colours Studio's
vector master has. Everything after that (tracing, smoothing, classifying, lettering, satin, fills,
sequencing) is Digitizer's unchanged code. This is what a real adapter "Studio stage 1 -> Digitizer
stitch engine" would do. The real package is imported read-only and patched in memory.

    <ED>/.venv/bin/python diag/h2h/product/hybrid_run2.py saints
"""
import json
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common  # noqa: E402
import run_theirs  # noqa: E402
from digitizer import prep, threads  # noqa: E402

SRC = ROOT / "out" / "h2h" / "x-product" / "hybrid"
OUT = ROOT / "out" / "h2h" / "x-product" / "hybrid2"
KEEP = {}


def exact_quantize(rgb, transparent, max_colors=8, **_kw):
    pal = np.array([[int(h[i:i + 2], 16) for i in (1, 3, 5)] for h in KEEP["colours"]], np.uint8)
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    centres = cv2.cvtColor(pal.reshape(-1, 1, 3), cv2.COLOR_RGB2LAB).reshape(-1, 3).astype(np.float32)
    labels = prep.nearest_centre(lab, centres)
    labels = prep.majority_filter(labels, len(centres)).copy()
    labels[transparent] = -1
    return labels, pal, None


def main():
    info = json.loads((SRC / "flat_info.json").read_text())
    charts = threads.Charts(ROOT / "out" / "h2h" / "x-product" / "charts-empty")
    original = prep.quantize
    prep.quantize = exact_quantize
    try:
        for case in common.cases(",".join(sys.argv[1:]), "theirs"):
            name = case["name"]
            KEEP["colours"] = info[name]["colours"]
            c = json.loads(json.dumps(case))
            c["image"] = "out/h2h/x-product/hybrid/%s_flat.png" % name
            c["theirs"]["max_colors"] = 15
            m = run_theirs.run(c, OUT, charts)
            st = m["stats"]
            print("%-10s Studio's %d colours kept -> Digitizer: %d stitches, %d trims, %d colours, %.1fs, kinds %s" % (
                name, len(info[name]["colours"]), st["stitches"], st["trims"], st["colors"], m["seconds"],
                {k: v["objects"] for k, v in m["kinds"].items()}), flush=True)
            print("           threads:", m["threads"], flush=True)
    finally:
        prep.quantize = original


if __name__ == "__main__":
    main()
