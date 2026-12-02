#!/usr/bin/env python3
"""checker vstudio: before -> after per design for one variant, from out/h2h/x-vstudio/metrics.json.

    .venv/bin/python diag/h2h/vstudio/vtable.py <variant> [--against base] [--all] [metric ...]

Only designs whose stitch plan changed are listed unless --all is given.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
M = json.loads((ROOT / "out" / "h2h" / "x-vstudio" / "metrics.json").read_text())
args = [a for a in sys.argv[1:] if not a.startswith("--")]
flags = [a for a in sys.argv[1:] if a.startswith("--")]
variant = args[0]
against = "base"
if "--against" in sys.argv:
    against = sys.argv[sys.argv.index("--against") + 1]
    args = [a for a in args if a != against]
cols = args[1:] or ["stitches", "trims", "colour_changes", "bare_pct", "edge_wobble_mm", "edge_lost_pct", "edge_extra_pct",
                    "colour_err_art", "ssim_art", "tiny_blocks", "overbuilt_pct", "spill_pct"]
print("%s against %s" % (variant, against))
print("%-12s" % "design" + "".join("%-20s" % c[:18] for c in cols))
same = []
for name, m in M[variant].items():
    b = M[against].get(name, {})
    if m.get("sha") == b.get("sha") and "--all" not in flags:
        same.append(name)
        continue
    row = "%-12s" % name
    for c in cols:
        x, y = b.get(c), m.get(c)
        row += "%-20s" % ("%s > %s" % ("-" if x is None else x, "-" if y is None else y))
    print(row)
print("unchanged (stitch plan byte-identical):", ", ".join(same) or "none")
