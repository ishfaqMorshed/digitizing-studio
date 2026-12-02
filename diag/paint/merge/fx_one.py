#!/usr/bin/env python3
"""Fix step: one order through one engine, into diag/paint/merge/fx_out/<tag>_*. Prints the production numbers, the
colour sequence and the worksheet's notes and warnings.

    python diag/paint/merge/fx_one.py <engine dir> <image> <width or 0> <height or 0> <tag> [machine=.. placement=.. fabric=..]"""
import hashlib
import importlib.util
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
eng, img, W, H, tag = sys.argv[1], sys.argv[2], float(sys.argv[3]) or None, float(sys.argv[4]) or None, sys.argv[5]
kw = dict(a.split("=", 1) for a in sys.argv[6:])
spec = importlib.util.spec_from_file_location("digitize_fx", ROOT / eng / "digitize.py")
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)
img = img if img.startswith("/") else str(ROOT / img)
out = HERE / "fx_out" / tag
t0 = time.time()
try:
    s = p.digitize(img, str(out), W, H, **kw)
except SystemExit as e:
    print(tag, "SystemExit:", e)
    sys.exit(0)
plan = hashlib.sha256(Path(str(out) + "_stitches.json").read_bytes()).hexdigest()[:16]
print("%s: %.1f x %.1f mm, %d stitches, %d trims, %d threads, %d colour changes, plan %s, %.1f s, paint path %s" % (
    tag, s["width_mm"], s["height_mm"], s["stitches"], s["trims"], len({c["hex"] for c in s["colours"]}), s["colour_changes"], plan,
    time.time() - t0, any(d.get("kind") == "paint" for d in s["decisions"])))
for c in s["colours"]:
    print("   %2d %-28s %s %6d" % (c["order"], c["name"], c["hex"], c["stitches"]))
for n in s["notes"]:
    print("   NOTE", n)
for w in s["warnings"]:
    print("   WARN", w)
