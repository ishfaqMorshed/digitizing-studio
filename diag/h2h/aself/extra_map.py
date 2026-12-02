#!/usr/bin/env python3
"""Where are the 'extra' (invented) stitched edges, and which thread makes them?

Re-does h2h/score.py's edge comparison for ONE side of ONE case and paints the result:
  out/h2h/x-aself/<case>_<side>_extra.png   artwork (faded) + stitched edges: green = matched (within 1 mm),
                                             magenta = extra (no artwork edge of that colour within 1 mm),
                                             blue = lost artwork edge.
Prints the per-thread split of extra / lost / rough.

    .venv/bin/python diag/h2h/aself/extra_map.py monogram ours
"""
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
sys.path.insert(0, str(ROOT))
import common
import score as S

PPM = S.PPM


def main(name, side, plan=None, tag=""):
    case = [c for c in common.cases(name)][0]
    rgb, ink, foot, fabric = S.target(case)
    f = Path(plan) if plan else common.OUT / side / (name + "_stitches.json")
    seq = [c for c in json.loads(f.read_text())["colours"] if c["blocks"]]
    fr = json.loads((common.OUT / "frames" / (name + ".json")).read_text())
    if plan or side not in fr["sides"]:
        scale, shift, _ = S.register(ink, foot, seq)
    else:
        scale, shift = fr["sides"][side]["scale"], np.array(fr["sides"][side]["shift"])
    top = S.paint(ink.shape, seq, scale, shift)
    # --- the same steps as score.edges, keeping the per-colour pieces
    cols, key_of = [], {}
    for c in seq:
        k = tuple(c["rgb"])
        if k not in key_of:
            key_of[k] = len(cols)
            cols.append(c.get("art_rgb", c["rgb"]))
    names = {}
    for c in seq:
        names.setdefault(key_of[tuple(c["rgb"])], c.get("name", "?"))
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
    r = max(1, int(round(0.25 * PPM)))
    disk = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    img = (0.35 * rgb + 0.65 * 255).astype(np.uint8)
    print("%s %s  scale %.3f  threads %s  fabric-like %s" % (name, side, scale, [(names[k], cols[k]) for k in range(len(cols))], fabric_like))
    tot = dict(extra=0, ok=0, lost=0, ideal=0, ra=0.0, rb=0.0)
    layers = []
    for k in range(len(cols)):
        I, M = ideal == k, T == k
        if I.sum() < PPM * PPM or M.sum() < PPM * PPM:
            print("  %-8s %-16s skipped: ideal %.1f mm2, stitched-on-top %.1f mm2" % (names[k], cols[k], I.sum() / PPM ** 2, M.sum() / PPM ** 2))
            continue
        phi = (ndi.distance_transform_edt(~I) - ndi.distance_transform_edt(I)) / PPM
        mb = M & ~cv2.erode(M.astype(np.uint8), ker3).astype(bool)
        s = phi[mb]
        ok = np.abs(s) <= S.MATCH
        ib = I & ~cv2.erode(I.astype(np.uint8), ker3).astype(bool)
        to_m = ndi.distance_transform_edt(~mb) / PPM
        lost = ib & (to_m > S.MATCH)
        sm = cv2.morphologyEx(cv2.morphologyEx(M.astype(np.uint8), cv2.MORPH_CLOSE, disk), cv2.MORPH_OPEN, disk)
        ra, rb = S.perimeter(M), S.perimeter(sm)
        ex = mb & (np.abs(phi) > S.MATCH)
        inside = int((ex & (phi < 0)).sum())            # extra edge lying INSIDE the drawn shape of that colour
        print("  %-8s %-16s edge px %6d  extra %6d (%.1f%%; %d inside its own drawn shape, %d outside)  lost %5d of %6d  rough %.1f%%  ideal %.0f mm2  on top %.0f mm2"
              % (names[k], cols[k], mb.sum(), ex.sum(), 100.0 * ex.sum() / max(1, mb.sum()), inside, int(ex.sum()) - inside,
                 lost.sum(), ib.sum(), 100 * (ra / max(rb, 1.0) - 1), I.sum() / PPM ** 2, M.sum() / PPM ** 2))
        tot["extra"] += int(ex.sum()); tot["ok"] += int(ok.sum()); tot["lost"] += int(lost.sum()); tot["ideal"] += int(ib.sum())
        tot["ra"] += ra; tot["rb"] += rb
        thick = lambda m: cv2.dilate(m.astype(np.uint8), ker3) > 0
        img[thick(mb & (np.abs(phi) <= S.MATCH))] = (0, 150, 60)
        layers.append((thick(ex), thick(lost), M & ~I & (phi > 0.3)))
    print("  ALL: extra %.2f%%  lost %.2f%%  rough %.2f%%" % (100.0 * tot["extra"] / max(1, tot["extra"] + tot["ok"]),
                                                             100.0 * tot["lost"] / max(1, tot["ideal"]), 100 * (tot["ra"] / max(1.0, tot["rb"]) - 1)))
    wrong = np.zeros(ink.shape, bool)
    for ex, lost, w in layers:
        wrong |= w
    img[wrong] = (0.5 * img[wrong] + 0.5 * np.array([255, 150, 0])).astype(np.uint8)   # orange: thread of a colour lying more than 0.3 mm outside its drawn shape
    for ex, lost, w in layers:
        img[lost] = (0, 90, 255)
    for ex, lost, w in layers:
        img[ex] = (230, 0, 160)
    out = common.OUT / "x-aself"
    out.mkdir(parents=True, exist_ok=True)
    p = out / ("%s_%s%s_extra.png" % (name, side, tag))
    Image.fromarray(img).save(p)
    # also the top-thread map, in thread colours (what the scorer 'sees')
    sim = np.empty(rgb.shape, np.uint8)
    sim[:] = fabric
    th = np.array([c["rgb"] for c in seq], np.uint8)
    sim[top >= 0] = th[top[top >= 0]]
    Image.fromarray(sim).save(out / ("%s_%s%s_top.png" % (name, side, tag)))
    print("  wrote", p)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], *(sys.argv[3:5]))
