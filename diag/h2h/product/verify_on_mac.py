#!/usr/bin/env python3
"""Digitizer's own 19-machine file test (tests/verify_machines.py), run on this Mac with its output
folder redirected into my scratch folder so nothing is written inside the Digitizer project."""
import sys
from pathlib import Path

ED = Path("/Users/macbookair/Downloads/Embroidery-Digitizer-Handoff/Embroidery-Digitizer")
sys.path.insert(0, str(ED / "tests"))
sys.path.insert(0, str(ED))
import verify_machines as vm  # noqa: E402

vm.OUT = Path(__file__).resolve().parents[3] / "out" / "h2h" / "x-product" / "verify"

if __name__ == "__main__":
    try:
        vm.main()
    except SystemExit as e:
        print("exit code", e.code)
