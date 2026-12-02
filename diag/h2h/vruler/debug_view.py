#!/usr/bin/env python3
"""Pictures of what score2.py sees, to check it by eye.

    .venv/bin/python diag/h2h/vruler/debug_view.py <case> <side[,side]> [--model std] [--crop fx0,fy0,fx1,fy1] [--synth variant] [--px 1100]

Tiles: artwork | artwork cut into its own colours (page-coloured enclosed area hatched grey) | per side: what
shows (threads in the artwork colour they stand for; drawn artwork left bare = magenta; thread outside the
drawn area keeps its colour) with artwork edges that were lost drawn in yellow.
Writes out/h2h/x-vruler/view/<case>[_<tag>].jpg
"""
import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import score2 as S          # noqa: E402

G = S.G


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("case")
    ap.add_argument("sides")
    ap.add_argument("--model", default="std")
    ap.add_argument("--crop", default="")
    ap.add_argument("--synth", default="")
    ap.add_argument("--px", type=int, default=1100)
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    if a.synth:
        cs = [c for c in json.loads((S.MINE / "synth" / "cases.json").read_text()) if c["name"] == a.case][0]
        case = dict(name=a.case, image=cs["image"], width_mm=cs["width_mm"])
        frames = {}
    else:
        case = [c for c in json.loads((S.ROOT / "h2h" / "cases.json").read_text()) if c["name"] == a.case][0]
        frames = json.loads((S.OUT / "frames" / (a.case + ".json")).read_text())["sides"]
    art = S.Art(case, verbose=True)
    H, W = art.shape
    x0, y0, x1, y1 = [int(v * G) for v in art.box_mm]
    if a.crop:
        f = [float(v) for v in a.crop.split(",")]
        x0, y0, x1, y1 = int(x0 + f[0] * (x1 - x0)), int(y0 + f[1] * (y1 - y0)), int(x0 + f[2] * (x1 - x0)), int(y0 + f[3] * (y1 - y0))
    else:
        x0, y0, x1, y1 = max(0, x0 - G), max(0, y0 - G), min(W, x1 + G), min(H, y1 + G)
    k = min(1.0, a.px / float(max(x1 - x0, y1 - y0))) if not a.crop else a.px / float(max(x1 - x0, y1 - y0))

    def tile(img, title):
        im = Image.fromarray(img[y0:y1, x0:x1])
        im = im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))), Image.LANCZOS if k < 1 else Image.NEAREST)
        out = Image.new("RGB", (im.width, im.height + 26), "white")
        out.paste(im, (0, 26))
        ImageDraw.Draw(out).text((4, 3), title, fill="black", font=ImageFont.load_default(size=16))
        return out
    tiles = [tile(art.rgb, "artwork (%s)" % ("transparent" if art.transparent else "page %s" % [int(v) for v in art.page]))]
    cls = np.empty((H, W, 3), np.uint8)
    cls[:] = (235, 235, 235)
    for kk in range(art.K):
        cls[art.A == kk] = art.class_rgb[kk]
    yy, xx = np.nonzero(art.encl)
    hatch = ((yy + xx) // 6) % 2 == 0
    cls[yy[hatch], xx[hatch]] = (150, 150, 150)
    tiles.append(tile(cls, "artwork's own colours: %d (hatched: enclosed page colour)" % art.K))
    for side in a.sides.split(","):
        d = (S.MINE / "synth" / side) if a.synth else (S.OUT / side)
        seq = [c for c in json.loads((d / (a.case + "_stitches.json")).read_text())["colours"] if c["blocks"]]
        if a.synth:
            scale, shift, _ = S.register(art, seq)
        else:
            scale, shift = frames[side]["scale"], np.array(frames[side]["shift"])
        P = S.paint(art, seq, scale, shift, a.model)
        m, _ = S.measure_plan(art, seq, scale, shift, a.model)
        top, cover = P["top"], P["cover"]
        sim = np.empty((H, W, 3), np.uint8)
        sim[:] = (235, 235, 235)
        th = np.array([i[2] for i in P["info"]], np.uint8)
        sim[top >= 0] = th[top[top >= 0]]
        sim[art.drawn & ~cover] = (255, 0, 255)
        # lost artwork edges (class-aware), in yellow
        for kk in range(art.K):
            C = art.outline[kk]
            if len(C) == 0:
                continue
            Ms = np.zeros((H, W), np.uint8)
            for g, Vg in P["V"].items():
                if kk in P["soft"].get(g, ()):
                    Ms = cv2.add(Ms, Vg)
            Mb = Ms >= 128
            cx, cy = np.clip(np.round(C[:, 0] * G - 0.5).astype(int), 0, W - 1), np.clip(np.round(C[:, 1] * G - 0.5).astype(int), 0, H - 1)
            if Mb.any():
                b = Mb & ~(cv2.erode(Mb.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0)
                lost = S.dist_to(b)[cy, cx] / G > S.MATCH
            else:
                lost = np.ones(len(C), bool)
            mark = np.zeros((H, W), np.uint8)
            mark[cy[lost], cx[lost]] = 1
            sim[cv2.dilate(mark, np.ones((5, 5), np.uint8)) > 0] = (255, 220, 0)
        tiles.append(tile(sim, "%s: bare %.2f%% (core %.2f)  lost %.1f%% (any %.1f)  extra %.1f%%  wobble %.3f  dev %.3f  col %.2f" % (
            side, m.get("bare_pct", -1), m.get("bare_core_pct", -1), m.get("edge_lost_pct", -1), m.get("edge_lost_any_pct", -1), m.get("edge_extra_pct", -1),
            m.get("edge_wobble_mm", -1), m.get("edge_dev_mm", -1), m.get("colour_err_art", -1))))
        print(side, {kk: v for kk, v in m.items() if kk not in ("lost_by_colour", "threads_as")})
        print("   lost by colour (mm of edge, % lost):", m.get("lost_by_colour"))
        print("   threads:", m.get("threads_as"))
    Wt = sum(t.width for t in tiles) + 8 * (len(tiles) - 1)
    sheet = Image.new("RGB", (Wt, max(t.height for t in tiles)), (255, 255, 255))
    x = 0
    for t in tiles:
        sheet.paste(t, (x, 0))
        x += t.width + 8
    out = S.MINE / "view"
    out.mkdir(parents=True, exist_ok=True)
    f = out / ("%s%s.jpg" % (a.case, ("_" + a.tag) if a.tag else ""))
    sheet.save(f, quality=88)
    print(f, sheet.size)


if __name__ == "__main__":
    main()
