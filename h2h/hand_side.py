#!/usr/bin/env python3
"""Put the hand-digitized bull file on the same ruler as the two engines.

    .venv/bin/python h2h/hand_side.py      -> out/h2h/hand/bull_stitches.json, bull.dst
    .venv/bin/python h2h/score.py --only bull --sides hand

A DST holds no colours: each colour block gets the artwork colour found under most of its stitches.
"""
import json
import shutil
import sys
from pathlib import Path

import cv2
import numpy as np
import pyembroidery as pe

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common
import score as S

SRC = common.ROOT / "samples" / "manual_bull" / "bull_manual.dst"


def main():
    out = common.OUT / "hand"
    out.mkdir(parents=True, exist_ok=True)
    pat = pe.read(str(SRC))
    groups, cur, blocks = [], [], []
    for x, y, c in pat.stitches:
        c &= pe.COMMAND_MASK
        if c == pe.STITCH:
            cur.append([x / 10.0, y / 10.0])
            continue
        if len(cur) > 1:
            blocks.append(cur)
        cur = []
        if c in (pe.COLOR_CHANGE, pe.STOP):
            groups.append(blocks)
            blocks = []
    if len(cur) > 1:
        blocks.append(cur)
    groups.append(blocks)
    groups = [g for g in groups if g]
    case = [c for c in common.cases("bull")][0]
    rgb, ink, foot, fabric = S.target(case)
    seq = [dict(rgb=[40 * i, 40 * i, 40 * i], blocks=g) for i, g in enumerate(groups)]
    scale, shift, iou = S.register(ink, foot, seq)
    soft = cv2.GaussianBlur(rgb, (0, 0), 0.15 * S.PPM)
    colours = []
    for i, g in enumerate(groups):
        pts = np.vstack([np.array(b) for b in g]) * scale + shift
        px = np.clip(np.round(pts * S.PPM).astype(int), 0, [rgb.shape[1] - 1, rgb.shape[0] - 1])
        samp = soft[px[:, 1], px[:, 0]].astype(np.float32)
        # the commonest colour under the stitches (coarse bins), not the mean: underlay runs under other colours
        key = (samp // 32).astype(int)
        vals, counts = np.unique(key, axis=0, return_counts=True)
        best = vals[counts.argmax()]
        col = samp[(key == best).all(axis=1)].mean(axis=0)
        colours.append(dict(rgb=[int(round(v)) for v in col], name="colour %d" % (i + 1), blocks=g))
        print("block %d: %d runs, %d stitches, colour %s" % (i + 1, len(g), sum(len(b) for b in g), colours[-1]["rgb"]))
    (out / "bull_stitches.json").write_text(json.dumps(dict(colours=colours)))
    shutil.copy(SRC, out / "bull.dst")
    (out / "bull_meta.json").write_text(json.dumps(dict(seconds=None, note="hand-digitized reference")))
    print("fit: scale %.3f, overlap %.3f" % (scale, iou))


if __name__ == "__main__":
    main()
