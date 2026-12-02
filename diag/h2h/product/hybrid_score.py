#!/usr/bin/env python3
"""Hybrid experiment, step C (Studio's Python): score the hybrid plans with the lead's ruler
(h2h/score.py score(), unchanged, against the customer's ORIGINAL artwork) and print them beside the
numbers already in out/h2h/metrics.json for Studio and Digitizer. Writes only out/h2h/x-product/.

    .venv/bin/python diag/h2h/product/hybrid_score.py hybrid:bull,frog,fqs,saints hybrid2:saints
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common  # noqa: E402
import score  # noqa: E402

OUT = ROOT / "out" / "h2h" / "x-product"
COLS = ["edge_lost_pct", "bare_pct", "colour_err_art", "edge_scatter_mm", "edge_wobble_mm", "edge_rough2_pct", "pinholes_per_cm2",
        "spill_pct", "satin_pct", "stitches", "trims", "colour_changes", "tiny_blocks", "short_stitch_pct", "longest_stitch_mm"]


def main():
    base = json.loads((ROOT / "out" / "h2h" / "metrics.json").read_text())
    store = OUT / "hybrid_metrics.json"
    res = json.loads(store.read_text()) if store.exists() else {}
    for arg in sys.argv[1:]:
        side, names = arg.split(":")
        for case in common.cases(names):
            m, frame = score.score(case, "x-product/" + side)
            res.setdefault(case["name"], {})[side] = dict(m, frame=frame)
            store.write_text(json.dumps(res, indent=1))
            print("scored", case["name"], side, flush=True)
    for name, sides in res.items():
        print("\n%s" % name)
        print("  %-18s %10s %10s %s" % ("", "Studio", "Digitizer", "".join("%14s" % ("St.colours>Dig" if s == "hybrid" else "exact colours") for s in sides)))
        for c in COLS:
            print("  %-18s %10s %10s %s" % (c, base[name]["ours"].get(c), base[name]["theirs"].get(c), "".join("%14s" % sides[s].get(c) for s in sides)))


if __name__ == "__main__":
    main()
