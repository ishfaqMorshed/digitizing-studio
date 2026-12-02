#!/usr/bin/env python3
"""Whole-plan renders with Digitizer's TrueView renderer (one process, no pool), in plan millimetres,
for measuring the edge AS DRAWN (see render_edge.py).

    <ED python> diag/h2h/bfill/render_full.py <k px/mm> <out_dir> <plan.json> [<plan.json> ...] [--rgb r,g,b]
Each plan is drawn on white cloth into <out_dir>/<parent folder>__<file stem>.png; the box is the same for all
plans given in one call (union of their extents + 2 mm), written to <out_dir>/box.json.
"""
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")
sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common

sys.path.insert(0, str(common.ED))
import numpy as np
from PIL import Image

from digitizer import trueview


def main():
    args = [a for a in sys.argv[1:]]
    rgb = None
    if "--rgb" in args:
        i = args.index("--rgb")
        rgb = tuple(int(v) for v in args[i + 1].split(","))
        del args[i:i + 2]
    k, out = float(args[0]), Path(args[1])
    out.mkdir(parents=True, exist_ok=True)
    plans = []
    for f in args[2:]:
        f = Path(f)
        cols = json.loads(f.read_text())["colours"]
        plans.append((f, [((rgb or tuple(int(v) for v in c["rgb"])), [[(float(x), float(y)) for x, y in b] for b in c["blocks"] if len(b) > 1]) for c in cols]))
    pts = np.vstack([np.array(sw) for _, p in plans for _, sews in p for sw in sews])
    x0, y0 = pts.min(0) - 2.0
    x1, y1 = pts.max(0) + 2.0
    W, H = int((x1 - x0) * k), int((y1 - y0) * k)
    (out / "box.json").write_text(json.dumps(dict(k=k, x0=float(x0), y0=float(y0), W=W, H=H)))
    for f, plan in plans:
        img = trueview.render_blocks(plan, k, float(x0), float(y0), H, W, (255, 255, 255), workers=1)
        name = "%s__%s.png" % (f.parent.name, f.stem.replace("_stitches", ""))
        Image.fromarray(img).save(out / name)
        print("wrote", out / name, img.shape)


if __name__ == "__main__":
    main()
