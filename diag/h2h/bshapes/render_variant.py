"""bshapes scratch: close-ups of trial variants with the SAME thread renderer and frame as h2h/render_pair.py.
    <ED python> diag/h2h/bshapes/render_variant.py fqs text=0.0,0.78,0.5,1.0 --sides ours,theirs,x-bshapes/fixC [--zoom 40]
Tiles: artwork | each side. A variant uses the frame fitted for Digitizer's own result (same coordinates).
Writes out/h2h/x-bshapes/<case>__v_<name>.png"""
import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(ROOT / "h2h"))
import common
sys.path.insert(0, str(common.ED))
from PIL import Image, ImageDraw, ImageFont
from digitizer import render as ed_render
from digitizer import trueview

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("case")
    ap.add_argument("crops", nargs="+")
    ap.add_argument("--sides", default="ours,theirs")
    ap.add_argument("--zoom", type=float, default=40.0)
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    frame = json.loads((common.OUT / "frames" / (a.case + ".json")).read_text())
    ppm = frame["ppm"]
    art = Image.open(common.OUT / "frames" / (a.case + "_art.png")).convert("RGB")
    NAMES = {"ours": "Studio", "theirs": "Digitizer 1.4.7"}


    def plan(side):
        f = common.OUT / side / (a.case + "_stitches.json")
        own = common.OUT / side / "frames.json"
        fr = frame["sides"].get(side) or (json.loads(own.read_text()).get(a.case) if own.exists() else None) or frame["sides"]["theirs"]
        sc, (sx, sy) = fr["scale"], fr["shift"]
        out = []
        for c in json.loads(f.read_text())["colours"]:
            sews = [[(x * sc + sx, y * sc + sy) for x, y in b] for b in c["blocks"] if len(b) > 1]
            if sews:
                out.append((tuple(int(v) for v in c["rgb"]), sews))
        return out


    def label(im, text):
        out = Image.new("RGB", (im.width, im.height + 30), "white")
        out.paste(im, (0, 30))
        ImageDraw.Draw(out).text((6, 4), text, fill="black", font=ImageFont.load_default(size=18))
        return out


    sides = a.sides.split(",")
    plans = {s: plan(s) for s in sides}
    cloth = ed_render.fabric_for(plans.get("theirs") or next(iter(plans.values())))
    x0, y0, x1, y1 = frame["ink_box_mm"]
    for spec in a.crops:
        name, box = spec.split("=")
        fx0, fy0, fx1, fy1 = [float(v) for v in box.split(",")]
        cx0, cy0, cx1, cy1 = x0 + fx0 * (x1 - x0), y0 + fy0 * (y1 - y0), x0 + fx1 * (x1 - x0), y0 + fy1 * (y1 - y0)
        z = min(a.zoom, 1500.0 / max(cx1 - cx0, cy1 - cy0, 1.0))
        w, h = int((cx1 - cx0) * z), int((cy1 - cy0) * z)
        tiles = [label(art.crop((int(cx0 * ppm), int(cy0 * ppm), int(cx1 * ppm), int(cy1 * ppm))).resize((w, h), Image.LANCZOS), "Artwork")]
        for s in sides:
            tiles.append(label(Image.fromarray(trueview.render_blocks(plans[s], z, cx0, cy0, h, w, cloth, workers=1)), NAMES.get(s, "Digitizer + trial " + s.split("/")[-1])))
        vertical = (cx1 - cx0) > 1.6 * (cy1 - cy0)
        if vertical:
            sheet = Image.new("RGB", (max(t.width for t in tiles), sum(t.height for t in tiles) + 6 * (len(tiles) - 1)), "white")
            y = 0
            for t in tiles:
                sheet.paste(t, (0, y))
                y += t.height + 6
        else:
            sheet = Image.new("RGB", (sum(t.width for t in tiles) + 8 * (len(tiles) - 1), max(t.height for t in tiles)), "white")
            x = 0
            for t in tiles:
                sheet.paste(t, (x, 0))
                x += t.width + 8
        p = common.OUT / "x-bshapes" / ("%s__v_%s%s.png" % (a.case, name, a.tag))
        sheet.save(p)
        print(p)


if __name__ == "__main__":      # the renderer may start helper processes: never run the work on import
    main()
