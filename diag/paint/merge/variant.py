#!/usr/bin/env python3
"""Merge: a throw-away variant of engines/paint/digitize.py for one trial, built by asserted text replacement
(the engine file itself is never touched by a trial).

    python diag/paint/merge/variant.py <name> <edits.json | NAME=value ...>

  NAME=value        sets a module constant: the line starting with 'NAME = ' gets that value (found exactly once)
  edits.json        a list of [old, new] pairs, each old text found exactly once
Writes diag/paint/merge/variants/<name>/digitize.py."""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
src = (HERE.parents[2] / "engines" / "paint" / "digitize.py").read_text()
name, done = sys.argv[1], []
for arg in sys.argv[2:]:
    if arg.endswith(".json"):
        for old, new in json.loads(Path(arg).read_text()):
            assert src.count(old) == 1, (src.count(old), old[:80])
            src = src.replace(old, new)
            done.append(old.strip()[:50])
    else:
        key, value = arg.split("=", 1)
        pat = re.compile(r"^%s = [^#\n]*?(?=\s*(#|$))" % re.escape(key), re.M)
        assert len(pat.findall(src)) == 1, (key, len(pat.findall(src)))
        src = pat.sub(lambda m: "%s = %s" % (key, value), src)
        done.append(arg)
compile(src, name, "exec")
dest = HERE / "variants" / name
dest.mkdir(parents=True, exist_ok=True)
(dest / "digitize.py").write_text(src)
print("variant %s: %s" % (name, "; ".join(done)))
