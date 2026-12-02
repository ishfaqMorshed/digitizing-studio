#!/usr/bin/env python3
"""Fix step: asserted text replacements on engines/paint/digitize.py. Each edit is (old, new); old must occur exactly once.
    python diag/paint/merge/fx_edit.py <edits file.py>      (the file defines EDITS = [(old, new), ...])"""
import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
target = ROOT / "engines/paint/digitize.py"
src = target.read_text()
edits = runpy.run_path(sys.argv[1])["EDITS"]
for i, (old, new) in enumerate(edits):
    assert src.count(old) == 1, "edit %d: found %d times: %r" % (i, src.count(old), old[:80])
    src = src.replace(old, new)
compile(src, str(target), "exec")
target.write_text(src)
print("applied", len(edits), "edits")
