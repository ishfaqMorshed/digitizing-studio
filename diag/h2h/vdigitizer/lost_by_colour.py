#!/usr/bin/env python3
"""vdigitizer: where does edge_lost_pct come from? The harness's edges() repeated per thread colour, plus a picture.

    .venv/bin/python diag/h2h/vdigitizer/lost_by_colour.py <case> <side> [<side> ...]

Same steps as h2h/score.py edges() (same helper functions), but the lost / extra edge pixels are listed per colour and
drawn: out/h2h/x-vdigitizer/diag/<case>_<side>_lost.png (artwork dimmed; lost artwork edges in magenta; stitched edges in green).
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(ROOT / "h2h"))
import common  # noqa: E402

REAL = common.OUT
MY = REAL / "x-vdigitizer"
import cv2  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402
from scipy import ndimage as ndi  # noqa: E402
import score as S  # noqa: E402

PPM = S.PPM


def run(case, side):
    base = REAL if side in ("ours", "theirs", "hand") else MY
    seq = [c for c in json.loads((base / side / (case["name"] + "_stitches.json")).read_text())["colours"] if c["blocks"]]
    rgb, ink, foot, fabric = S.target(case)
    fr = json.loads(((REAL if side in ("ours", "theirs", "hand") else MY) / "frames" / (case["name"] + ".json")).read_text())["sides"][side]
    scale, shift = fr["scale"], np.array(fr["shift"])
    top = S.paint(ink.shape, seq, scale, shift)
    cols, key_of = [], {}
    for c in seq:
        k = tuple(c["rgb"])
        if k not in key_of:
            key_of[k] = len(cols)
            cols.append(c.get("art_rgb", c["rgb"]))
    pass_label = np.array([key_of[tuple(c["rgb"])] for c in seq])
    T = np.where(top >= 0, pass_label[np.clip(top, 0, None)], -1)
    lab = S.to_lab(cv2.GaussianBlur(rgb, (0, 0), 0.1 * PPM))
    pal = S.to_lab(np.array([cols + [list(fabric)]], np.uint8))[0]
    fabric_like = [k for k in range(len(cols)) if np.linalg.norm(pal[k] - pal[-1]) < 10]
    near = ((lab[:, :, None, :] - pal[None, None]) ** 2).sum(axis=3).argmin(axis=2)
    for k in fabric_like:
        near[near == k] = len(cols)
        T = np.where(T == k, -1, T)
    ideal = S.smooth_labels([near == k for k in range(len(pal))], 0.15 * PPM)
    ideal[ideal == len(cols)] = -1
    ideal[~foot] = -1
    ker3 = np.ones((3, 3), np.uint8)
    lost_map = np.zeros(ink.shape, bool)
    edge_map = np.zeros(ink.shape, bool)
    tot_lost = tot_ideal = 0
    print("%s / %s   (fabric-like threads left out: %s)" % (case["name"], side, [S_hex(cols[k]) for k in fabric_like]))
    for k in range(len(cols)):
        I, M = ideal == k, T == k
        if I.sum() < PPM * PPM or M.sum() < PPM * PPM:
            print("   %s  skipped (artwork %.1f mm2, stitched %.1f mm2)" % (S_hex(cols[k]), I.sum() / PPM ** 2, M.sum() / PPM ** 2))
            continue
        mb = M & ~cv2.erode(M.astype(np.uint8), ker3).astype(bool)
        ib = I & ~cv2.erode(I.astype(np.uint8), ker3).astype(bool)
        to_m = ndi.distance_transform_edt(~mb) / PPM
        lost = ib & (to_m > S.MATCH)
        lost_map |= lost
        edge_map |= mb
        tot_lost += int(lost.sum())
        tot_ideal += int(ib.sum())
        print("   %s  artwork %7.1f mm2  stitched on top %7.1f mm2  artwork edge %6d px  lost %6d px (%.1f %%)" % (
            S_hex(cols[k]), I.sum() / PPM ** 2, M.sum() / PPM ** 2, ib.sum(), lost.sum(), 100.0 * lost.sum() / max(1, ib.sum())))
    print("   total lost %.2f %%" % (100.0 * tot_lost / max(1, tot_ideal)))
    img = (rgb.astype(np.float32) * 0.45 + 140).clip(0, 255).astype(np.uint8)
    img[edge_map] = (0, 150, 0)
    img[cv2.dilate(lost_map.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0] = (255, 0, 255)
    (MY / "diag").mkdir(exist_ok=True)
    f = MY / "diag" / ("%s_%s_lost.png" % (case["name"], side))
    Image.fromarray(img).save(f)
    print("   picture", f)


def S_hex(c):
    return "#%02x%02x%02x" % tuple(int(v) for v in c)


if __name__ == "__main__":
    case = common.cases(sys.argv[1])[0]
    for side in sys.argv[2:]:
        run(case, side)
