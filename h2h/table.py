#!/usr/bin/env python3
"""Print the head-to-head numbers side by side:  .venv/bin/python h2h/table.py [metric ...]"""
import json
import sys
from pathlib import Path

M = json.loads((Path(__file__).resolve().parent.parent / "out" / "h2h" / "metrics.json").read_text())
COLS = sys.argv[1:] or ["edge_scatter_mm", "edge_wobble_mm", "edge_rough2_pct", "pinholes_per_cm2", "edge_lost_pct", "bare_pct", "colour_err", "colour_err_art", "satin_pct",
                        "stitches", "trims", "tiny_blocks", "short_stitch_pct", "colour_changes", "seconds"]
LOWER = {"edge_scatter_mm", "edge_wobble_mm", "edge_wobble_p95_mm", "edge_rough2_pct", "pinholes_per_cm2", "edge_rough_pct", "edge_lost_pct", "edge_extra_pct", "edge_p95_mm", "bare_pct", "spill_pct", "colour_err",
         "colour_err_art", "wrong_pct", "wrong_pct_art", "trims", "tiny_blocks", "short_stitch_pct", "trims_per_1000", "overbuilt_pct", "seconds"}
print("%-12s" % "design" + "".join("%-19s" % c[:17] for c in COLS))
wins = {c: [0, 0, 0] for c in COLS}
for name, sides in M.items():
    a, b = sides.get("ours", {}), sides.get("theirs", {})
    row = "%-12s" % name
    for c in COLS:
        x, y = a.get(c), b.get(c)
        row += "%-19s" % ("%s | %s" % ("-" if x is None else x, "-" if y is None else y))
        if c in LOWER and x is not None and y is not None:
            wins[c][0 if x < y else 1 if y < x else 2] += 1
    print(row)
print("\nbetter on (Studio | Digitizer | tie), lower-is-better columns only:")
for c in COLS:
    if c in LOWER:
        print("  %-18s %d | %d | %d" % (c, *wins[c]))
