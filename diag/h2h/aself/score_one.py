#!/usr/bin/env python3
"""Score plans that live in out/h2h/x-aself/variants/<tag>/ with the lead's neutral scorer (read-only use of h2h/score.py).

    .venv/bin/python diag/h2h/aself/score_one.py <tag> <case,case>
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "h2h"))
import common
import score as S

KEYS = ["edge_scatter_mm", "edge_wobble_mm", "edge_rough2_pct", "pinholes_per_cm2", "edge_offset_mm", "edge_extra_pct", "edge_lost_pct", "bare_pct",
        "colour_err", "colour_err_art", "wrong_pct_art", "stitches", "trims", "colour_changes", "threads", "short_stitch_pct", "tiny_blocks", "overbuilt_pct"]


def main():
    tag, names = sys.argv[1], sys.argv[2]
    root = ROOT / "out" / "h2h" / "x-aself" / "variants"
    res = {}
    for case in common.cases(names):
        keep = S.common.OUT
        S.common.OUT = root
        try:
            m, frame = S.score(case, tag)
        finally:
            S.common.OUT = keep
        res[case["name"]] = m
        if frame:
            (root / tag / (case["name"] + "_frame.json")).write_text(json.dumps(frame))
        print("%-10s %s" % (case["name"], "  ".join("%s=%s" % (k.replace("edge_", "e_").replace("_pct", "%").replace("_mm", ""), m.get(k)) for k in KEYS)), flush=True)
    (root / tag / "metrics.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
