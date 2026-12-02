#!/usr/bin/env python3
"""eye1: close-ups of a case with an EXTRA Studio variant beside the two engines, same renderer, same frame.

    nice -n 10 <ED>/.venv/bin/python diag/h2h/eye1/render_alt.py <case> <alt dir under out/h2h/x-eye1> "<alt title>" name=fx0,fy0,fx1,fy1 [...] [--zoom 40]

Writes out/h2h/x-eye1/<case>__alt_<name>.png  (artwork | Studio as is | Studio variant | Digitizer).
"""
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common  # noqa: E402

sys.path.insert(0, str(common.ED))
from digitizer import render as ed_render  # noqa: E402
from digitizer import trueview  # noqa: E402


def blocks(f, frame, side):
    sc, (sx, sy) = frame["sides"][side]["scale"], frame["sides"][side]["shift"]
    out = []
    for c in json.loads(Path(f).read_text())["colours"]:
        sews = [[(x * sc + sx, y * sc + sy) for x, y in b] for b in c["blocks"] if len(b) > 1]
        if sews:
            out.append((tuple(int(v) for v in c["rgb"]), sews))
    return out


def main():
    args = [a for a in sys.argv[1:]]
    zoom = 40.0
    if "--zoom" in args:
        i = args.index("--zoom")
        zoom = float(args[i + 1])
        del args[i:i + 2]
    case, alt_dir, alt_title = args[0], args[1], args[2]
    X = ROOT / "out" / "h2h" / "x-eye1"
    frame = json.loads((common.OUT / "frames" / (case + ".json")).read_text())
    ppm = frame["ppm"]
    art = Image.open(common.OUT / "frames" / (case + "_art.png")).convert("RGB")
    plans = [("Digitizing Studio (as is)", blocks(common.OUT / "ours" / (case + "_stitches.json"), frame, "ours")),
             (alt_title, blocks(X / alt_dir / (case + "_stitches.json"), frame, "ours")),
             ("Embroidery Digitizer", blocks(common.OUT / "theirs" / (case + "_stitches.json"), frame, "theirs"))]
    cloth = ed_render.fabric_for(plans[2][1])
    x0, y0, x1, y1 = frame["ink_box_mm"]
    font = ImageFont.load_default(size=20)
    for spec in args[3:]:
        name, vals = spec.split("=")
        fx0, fy0, fx1, fy1 = [float(v) for v in vals.split(",")]
        cx0, cy0 = x0 + fx0 * (x1 - x0), y0 + fy0 * (y1 - y0)
        cx1, cy1 = x0 + fx1 * (x1 - x0), y0 + fy1 * (y1 - y0)
        w, h = int((cx1 - cx0) * zoom), int((cy1 - cy0) * zoom)
        tiles = [("Artwork", art.crop((int(cx0 * ppm), int(cy0 * ppm), int(cx1 * ppm), int(cy1 * ppm))).resize((w, h), Image.LANCZOS))]
        for title, pl in plans:
            tiles.append((title, Image.fromarray(trueview.render_blocks(pl, zoom, cx0, cy0, h, w, cloth))))
        gap = 10
        sheet = Image.new("RGB", (sum(t.width for _, t in tiles) + gap * (len(tiles) - 1), h + 30), "white")
        x = 0
        for title, t in tiles:
            sheet.paste(t, (x, 30))
            ImageDraw.Draw(sheet).text((x + 6, 4), title, fill="black", font=font)
            x += t.width + gap
        out = X / ("%s__alt_%s.png" % (case, name))
        sheet.save(out)
        print(out.name, "%.1f x %.1f mm" % (cx1 - cx0, cy1 - cy0))


if __name__ == "__main__":
    main()
