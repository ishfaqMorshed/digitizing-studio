#!/usr/bin/env python3
"""eye3: draw artwork | stitch plan A | stitch plan B [| C ...] with the same thread renderer and frame as
h2h/render_pair.py, for any stitch-plan JSON files (used for scratch variants). One process only
(workers=1), so it never starts a process pool.
  <ED>/.venv/bin/python diag/h2h/eye3/render_variant.py <case> <out.jpg> fx0,fy0,fx1,fy1 <zoom> <dark|light|auto> <label>=<json>:<side> [...]
<side> = whose frame placement to use (ours / theirs).
"""
import json, sys
from pathlib import Path


def main():
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont
    sys.dont_write_bytecode = True
    ROOT = Path(__file__).resolve().parents[3]
    sys.path.insert(0, str(ROOT / "h2h"))
    import common
    sys.path.insert(0, str(common.ED))
    from digitizer import render as ed_render
    from digitizer import trueview

    case, out, box, zoom, cloth_arg = sys.argv[1:6]
    specs = sys.argv[6:]
    zoom = float(zoom)
    fr = json.loads((ROOT / "out/h2h/frames" / (case + ".json")).read_text())
    ppm = fr["ppm"]
    x0, y0, x1, y1 = fr["ink_box_mm"]
    fx0, fy0, fx1, fy1 = [float(v) for v in box.split(",")]
    cx0, cy0 = x0 + fx0 * (x1 - x0), y0 + fy0 * (y1 - y0)
    cx1, cy1 = x0 + fx1 * (x1 - x0), y0 + fy1 * (y1 - y0)
    z = min(zoom, 1500.0 / max(cx1 - cx0, cy1 - cy0, 1.0))
    w, h = int((cx1 - cx0) * z), int((cy1 - cy0) * z)
    art = Image.open(ROOT / "out/h2h/frames" / (case + "_art.png")).convert("RGB")

    def plan(spec):
        label, rest = spec.split("=", 1)
        path, side = rest.rsplit(":", 1)
        p = Path(path)
        if not p.is_absolute():
            p = ROOT / p
        sc, (sx, sy) = fr["sides"][side]["scale"], fr["sides"][side]["shift"]
        blocks = []
        for c in json.loads(p.read_text())["colours"]:
            sews = [[(x * sc + sx, y * sc + sy) for x, y in b] for b in c["blocks"] if len(b) > 1]
            if sews:
                blocks.append((tuple(int(v) for v in c["rgb"]), sews))
        return label, blocks

    def lab(im, text):
        o = Image.new("RGB", (im.width, im.height + 30), "white")
        o.paste(im, (0, 30))
        ImageDraw.Draw(o).text((6, 3), text, fill="black", font=ImageFont.load_default(size=20))
        return o

    plans = [plan(s) for s in specs]
    cloth = ed_render.fabric_for(plans[-1][1])
    if cloth_arg == "dark":
        cloth = ed_render.DARK_FABRIC
    elif cloth_arg == "light":
        cloth = ed_render.FABRIC
    tiles = [lab(art.crop((int(cx0 * ppm), int(cy0 * ppm), int(cx1 * ppm), int(cy1 * ppm))).resize((w, h), Image.LANCZOS), "Artwork")]
    for label, blocks in plans:
        tiles.append(lab(Image.fromarray(trueview.render_blocks(blocks, z, cx0, cy0, h, w, cloth, workers=1)), label))
    W = sum(t.width for t in tiles) + 10 * (len(tiles) - 1)
    o = Image.new("RGB", (W, tiles[0].height), "white")
    x = 0
    for t in tiles:
        o.paste(t, (x, 0)); x += t.width + 10
    if o.width > 2000:
        o = o.resize((2000, int(o.height * 2000 / o.width)), Image.LANCZOS)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    o.save(out, quality=88)
    print(out, o.size)


if __name__ == "__main__":
    main()
