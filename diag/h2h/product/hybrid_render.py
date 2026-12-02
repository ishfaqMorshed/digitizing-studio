#!/usr/bin/env python3
"""Hybrid experiment, step D (Digitizer's Python): one sheet per design, same thread renderer and same
frame as the lead's sheets: artwork | Studio | Digitizer | hybrid (Studio's colours and shapes ->
Digitizer's stitch engine) | hybrid with Studio's exact colours kept.  Digitizer-based plans are drawn in
the ARTWORK colour each thread stands for, so the Mac's thread chart does not hide what was stitched.
Single process (workers=1). Writes only out/h2h/x-product/.

    <ED>/.venv/bin/python diag/h2h/product/hybrid_render.py bull [--crop name=fx0,fy0,fx1,fy1 --zoom 30]
"""
import argparse
import json
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common  # noqa: E402
import render_pair as rp  # noqa: E402  (label(), row(); adds the Digitizer package to the path)
from digitizer import render as ed_render  # noqa: E402
from digitizer import trueview  # noqa: E402

OUT = ROOT / "out" / "h2h" / "x-product"
NAMES = {"ours": "Studio", "theirs": "Digitizer (art colours)", "x-product/hybrid": "Studio colours > Digitizer engine",
         "x-product/hybrid2": "Studio exact colours > Digitizer engine", "x-product/dotfix": "Digitizer + thin-line fix",
         "x-product/hybrid_dotfix": "Studio colours > Digitizer + thin-line fix",
         "x-product/min03": "Digitizer, no stitch under 0.3 mm"}


def plan(case, side, fr, art_colours):
    f = common.OUT / side / (case + "_stitches.json")
    if not f.exists() or not fr:
        return None
    sc, (sx, sy) = fr["scale"], fr["shift"]
    out = []
    for c in json.loads(f.read_text())["colours"]:
        sews = [[(x * sc + sx, y * sc + sy) for x, y in b] for b in c["blocks"] if len(b) > 1]
        if sews:
            out.append((tuple(int(v) for v in (c.get("art_rgb", c["rgb"]) if art_colours else c["rgb"])), sews))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cases", nargs="+")
    ap.add_argument("--k", type=float, default=11.0)
    ap.add_argument("--zoom", type=float, default=30.0)
    ap.add_argument("--crop", action="append", default=[])
    ap.add_argument("--no-sheet", action="store_true")
    ap.add_argument("--mine", default="hybrid,hybrid2", help="my result folders under out/h2h/x-product to add, in order")
    ap.add_argument("--tag", default="hybrid", help="word used in the output file names")
    a = ap.parse_args()
    mine = json.loads((OUT / "hybrid_metrics.json").read_text())
    crops = {c.split("=")[0]: [float(v) for v in c.split("=")[1].split(",")] for c in a.crop}
    for name in a.cases:
        frame = json.loads((common.OUT / "frames" / (name + ".json")).read_text())
        ppm = frame["ppm"]
        Hmm, Wmm = frame["shape"][0] / ppm, frame["shape"][1] / ppm
        art = Image.open(common.OUT / "frames" / (name + "_art.png")).convert("RGB")
        extra = [s for s in a.mine.split(",") if s]
        sides = ["ours", "theirs"] + ["x-product/" + s for s in extra if s in mine.get(name, {})]
        frames = {"ours": frame["sides"].get("ours"), "theirs": frame["sides"].get("theirs")}
        for s in extra:
            if s in mine.get(name, {}):
                frames["x-product/" + s] = mine[name][s]["frame"]
        plans = {s: plan(name, s, frames[s], s != "ours") for s in sides}
        cloth = ed_render.fabric_for(plans["theirs"])
        if not a.no_sheet:
            k = min(a.k, 1500.0 / max(Hmm, Wmm))
            H, W = int(Hmm * k), int(Wmm * k)
            tiles = [rp.label(art.resize((W, H), Image.LANCZOS), "Artwork")]
            for s in sides:
                if plans[s]:
                    tiles.append(rp.label(Image.fromarray(trueview.render_blocks(plans[s], k, 0.0, 0.0, H, W, cloth, workers=1)), NAMES[s]))
            rp.row(tiles).save(OUT / ("%s_%s_sheet.png" % (name, a.tag)))
            print("sheet", name, flush=True)
        x0, y0, x1, y1 = frame["ink_box_mm"]
        for cname, (fx0, fy0, fx1, fy1) in crops.items():
            cx0, cy0 = x0 + fx0 * (x1 - x0), y0 + fy0 * (y1 - y0)
            cx1, cy1 = x0 + fx1 * (x1 - x0), y0 + fy1 * (y1 - y0)
            z = min(a.zoom, 1100.0 / max(cx1 - cx0, cy1 - cy0, 1.0))
            w, h = int((cx1 - cx0) * z), int((cy1 - cy0) * z)
            tiles = [rp.label(art.crop((int(cx0 * ppm), int(cy0 * ppm), int(cx1 * ppm), int(cy1 * ppm))).resize((w, h), Image.LANCZOS), "Artwork")]
            for s in sides:
                if plans[s]:
                    tiles.append(rp.label(Image.fromarray(trueview.render_blocks(plans[s], z, cx0, cy0, h, w, cloth, workers=1)), NAMES[s]))
            rp.row(tiles).save(OUT / ("%s_%s__%s.png" % (name, a.tag, cname)))
            print("crop", name, cname, flush=True)


if __name__ == "__main__":
    main()
