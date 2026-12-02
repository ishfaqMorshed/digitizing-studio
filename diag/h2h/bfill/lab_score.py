#!/usr/bin/env python3
"""Score stitch plans in my scratch folders with the functions of h2h/score.py (nothing of the harness is
written: results go to <folder>/metrics.json and <folder>/frame.json).

    .venv/bin/python diag/h2h/bfill/lab_score.py lab                       all variants of the fill lab
    .venv/bin/python diag/h2h/bfill/lab_score.py real fqs asis shared     x-bfill/real/<variant>/fqs_* against the fqs artwork
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common
import score as S

KEYS = ["stitches", "trims", "short_stitch_pct", "edge_scatter_mm", "edge_p95_mm", "edge_wobble_mm", "edge_wobble_p95_mm", "edge_rough2_pct",
        "edge_rough_pct", "pinholes_per_cm2", "edge_offset_mm", "bare_pct", "spill_pct", "edge_lost_pct", "overbuilt_pct", "thread_mm_per_mm2_median"]


def run(case, base, variants, frame_file, metrics_file):
    rgb, ink, foot, fabric = S.target(case)
    Image.fromarray(rgb).save(str(frame_file).replace(".json", "_art.png"))
    ys, xs = np.nonzero(ink)
    fr = dict(ppm=S.PPM, shape=list(ink.shape), fabric=list(fabric), crops={},
              ink_box_mm=[xs.min() / S.PPM, ys.min() / S.PPM, (xs.max() + 1) / S.PPM, (ys.max() + 1) / S.PPM], sides={})
    res = json.loads(metrics_file.read_text()) if metrics_file.exists() else {}
    if frame_file.exists():
        fr["sides"] = json.loads(frame_file.read_text()).get("sides", {})
    for v in variants:
        side = "%s/%s" % (base, v)
        m, frame = S.score(case, side)
        res[v] = m
        if frame:
            fr["sides"][side] = frame
        print("%-16s " % v + "  ".join("%s=%s" % (k.replace("edge_", "e_").replace("_mm", "").replace("_pct", "%"), m.get(k)) for k in KEYS[:13]), flush=True)
        frame_file.write_text(json.dumps(fr, indent=1))
        metrics_file.write_text(json.dumps(res, indent=1))


def main():
    what = sys.argv[1]
    if what == "lab":
        lab = common.OUT / "x-bfill" / "lab"
        case = json.loads((lab / "case.json").read_text())
        variants = sys.argv[2:] or sorted(p.name for p in lab.iterdir() if p.is_dir() and (p / "lab_stitches.json").exists())
        run(case, "x-bfill/lab", variants, lab / "frame.json", lab / "metrics.json")
    else:
        name = sys.argv[2]
        case = common.cases(name)[0]
        real = common.OUT / "x-bfill" / "real"
        variants = sys.argv[3:] or sorted(p.name for p in real.iterdir() if p.is_dir() and (p / (name + "_stitches.json")).exists())
        run(case, "x-bfill/real", variants, real / (name + "_frame.json"), real / (name + "_metrics.json"))


if __name__ == "__main__":
    main()
