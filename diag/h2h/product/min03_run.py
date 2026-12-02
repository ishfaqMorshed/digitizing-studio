#!/usr/bin/env python3
"""Test, in memory only: Digitizer with the shortest allowed stitch raised from 0.1 mm to 0.3 mm
(Studio's rule, digitize.py clean_block min_len=0.3; the PRD's pass mark counts stitches under 0.3 mm).
Digitizer keeps 0.1 mm on purpose (digitizer/stitches.py:83 "row turns (~0.2mm) must survive").
Only the cleaning of finished paths is changed (stitches.clean is called with at least 0.3).

    <ED>/.venv/bin/python diag/h2h/product/min03_run.py fqs bull badge
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common  # noqa: E402
import run_theirs  # noqa: E402
from digitizer import stitches, threads  # noqa: E402

OUT = ROOT / "out" / "h2h" / "x-product" / "min03"
_clean = stitches.clean


def clean03(path, min_len):
    return _clean(path, max(min_len, 0.3))


def main():
    charts = threads.Charts(ROOT / "out" / "h2h" / "x-product" / "charts-empty")
    stitches.clean = clean03
    try:
        for case in common.cases(",".join(sys.argv[1:]), "theirs"):
            m = run_theirs.run(case, OUT, charts)
            st = m["stats"]
            print("%-10s %d stitches, %d trims, %d colours, %.1fs" % (case["name"], st["stitches"], st["trims"], st["colors"], m["seconds"]), flush=True)
    finally:
        stitches.clean = _clean


if __name__ == "__main__":
    main()
