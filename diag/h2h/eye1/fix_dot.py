#!/usr/bin/env python3
"""eye1 experiment (scratch only; the Embroidery Digitizer package is imported read-only and patched IN MEMORY):
shapes.classify (shapes.py:208-227) calls every shape thinner than 1.0 mm a "small dot" (-> fill) when the box around
it is roughly square. That box test is also true for a thin RING round the whole design (the bull's outer band) and for
thin capital letters (8 of the 17 small letters of FQS), so the band gets no stitches and the whole text line falls
back to fill. Two variants of a copied classify():
  A  a dot must also be small: longest side of its box <= DOT_MAX mm           (thin long shapes -> running stitch)
  B  A + strokes from 0.6 mm wide are satin instead of running stitch           (RUN_MAX 0.6)

    nice -n 10 <ED>/.venv/bin/python diag/h2h/eye1/fix_dot.py <A|B> case[,case] [name=fx0,fy0,fx1,fy1 ...] [--zoom 40]

Writes out/h2h/x-eye1/dot<A|B>/<case>_stitches.json, _meta.json and close-ups
out/h2h/x-eye1/<case>__dot<A|B>_<name>.png   (artwork | Studio | Digitizer as is | Digitizer with the change).
"""
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common  # noqa: E402

sys.path.insert(0, str(common.ED))
from digitizer import prep, project, shapes, threads  # noqa: E402
from digitizer import render as ed_render  # noqa: E402
from digitizer import trueview  # noqa: E402
from digitizer.pipeline import analyse  # noqa: E402

DOT_MAX = 2.5
VARIANT = sys.argv[1]
RUN_MAX = 0.6 if VARIANT == "B" else shapes.RUN_MAX_WIDTH


def classify(regions):
    """Copy of digitizer.shapes.classify with the two marked changes."""
    for r in regions:
        r.width = shapes.max_width(r.poly)
        rect = r.poly.minimum_rotated_rectangle
        xs, ys = rect.exterior.coords.xy
        sides = sorted(math.dist((xs[i], ys[i]), (xs[i + 1], ys[i + 1])) for i in range(2))
        dot = sides[1] < 2.5 * max(sides[0], 0.1) and sides[1] <= DOT_MAX            # <-- change 1: a dot is small
        if r.width < shapes.RUN_MAX_WIDTH and dot and r.width >= 0.6:
            r.kind = "fill"
            r.notes.append("small dot")
        elif r.width < RUN_MAX:                                                      # <-- change 2 (variant B): 0.6
            r.kind = "run"
            r.notes.append(f"only {r.width:.1f}mm wide - sewn as running stitch")
        elif r.width <= shapes.SATIN_MAX_WIDTH:
            r.kind = "satin"
            r.angle = shapes.long_axis_angle(r.poly) + 90.0
        else:
            r.kind = "fill"
    return regions


def run(case, out, charts):
    img = common.image_path(case)
    rgb, transparent = prep.load(img)
    _, _, (ink_w, ink_h) = prep.crop_to_content(rgb, transparent)
    w, h = case.get("width_mm"), case.get("height_mm")
    mm = min(w / ink_w, h / ink_h) if (w and h) else (w / ink_w if w else h / ink_h)
    t = case["theirs"]
    t0 = time.time()
    an = analyse(img, t["placement"], t["machine"], t.get("fabric"), ink_w * mm, int(t.get("max_colors", 8)))
    art = {f"c{c}": [int(v) for v in an.palette[c]] for c in an.order}
    proj = project.from_analysis(an, img, charts)
    job = project.build(proj, project.Cache())
    thread_of = {tuple(c["rgb"]): c for c in proj["colors"]}
    colours = []
    for (rgb_, sews), th in zip(job.blocks, job.block_threads):
        c = thread_of.get(tuple(rgb_), {})
        name = " ".join(str(x) for x in ((th or {}).get("chart"), (th or {}).get("code"), (th or {}).get("name")) if x)
        colours.append(dict(rgb=[int(v) for v in rgb_], art_rgb=art.get(c.get("id"), [int(v) for v in rgb_]), name=name,
                            blocks=[[[round(float(x), 3), round(float(y), 3)] for x, y in sw] for sw in sews]))
    (out / (case["name"] + "_stitches.json")).write_text(json.dumps(dict(colours=colours)))
    kinds = {}
    for o in proj["objects"]:
        k = kinds.setdefault(o["kind"], dict(objects=0, stitches=0))
        k["objects"] += 1
        k["stitches"] += int(job.objects.get(o["id"], {}).get("stitches", 0))
    L = np.concatenate([np.hypot(*np.diff(np.array(b, float), axis=0).T) for c in colours for b in c["blocks"] if len(b) > 1])
    meta = dict(seconds=round(time.time() - t0, 1), stats=job.stats, warnings=job.warnings, kinds=kinds, threads=[c["name"] for c in colours],
                short_stitch_pct=round(100 * float((L < 0.5).mean()), 2), size_mm=job.stats.get("size_mm"))
    (out / (case["name"] + "_meta.json")).write_text(json.dumps(meta, indent=1))
    return meta


def blocks(f, frame, side):
    sc, (sx, sy) = frame["sides"][side]["scale"], frame["sides"][side]["shift"]
    out = []
    for c in json.loads(Path(f).read_text())["colours"]:
        sews = [[(x * sc + sx, y * sc + sy) for x, y in b] for b in c["blocks"] if len(b) > 1]
        if sews:
            out.append((tuple(int(v) for v in c["rgb"]), sews))
    return out


def crops(name, out, specs, zoom):
    frame = json.loads((common.OUT / "frames" / (name + ".json")).read_text())
    ppm = frame["ppm"]
    art = Image.open(common.OUT / "frames" / (name + "_art.png")).convert("RGB")
    plans = [("Digitizing Studio", blocks(common.OUT / "ours" / (name + "_stitches.json"), frame, "ours")),
             ("Embroidery Digitizer (as is)", blocks(common.OUT / "theirs" / (name + "_stitches.json"), frame, "theirs")),
             ("Digitizer, variant %s (scratch)" % VARIANT, blocks(out / (name + "_stitches.json"), frame, "theirs"))]
    cloth = ed_render.fabric_for(plans[1][1])
    x0, y0, x1, y1 = frame["ink_box_mm"]
    font = ImageFont.load_default(size=20)
    for spec in specs:
        cname, vals = spec.split("=")
        fx0, fy0, fx1, fy1 = [float(v) for v in vals.split(",")]
        cx0, cy0 = x0 + fx0 * (x1 - x0), y0 + fy0 * (y1 - y0)
        cx1, cy1 = x0 + fx1 * (x1 - x0), y0 + fy1 * (y1 - y0)
        z = min(zoom, 1500.0 / max(cx1 - cx0, cy1 - cy0, 1.0))
        w, h = int((cx1 - cx0) * z), int((cy1 - cy0) * z)
        tiles = [("Artwork", art.crop((int(cx0 * ppm), int(cy0 * ppm), int(cx1 * ppm), int(cy1 * ppm))).resize((w, h), Image.LANCZOS))]
        for title, pl in plans:
            tiles.append((title, Image.fromarray(trueview.render_blocks(pl, z, cx0, cy0, h, w, cloth))))
        gap = 10
        sheet = Image.new("RGB", (sum(t.width for _, t in tiles) + gap * (len(tiles) - 1), h + 30), "white")
        x = 0
        for title, t in tiles:
            sheet.paste(t, (x, 30))
            ImageDraw.Draw(sheet).text((x + 6, 4), title, fill="black", font=font)
            x += t.width + gap
        f = ROOT / "out" / "h2h" / "x-eye1" / ("%s__dot%s_%s.png" % (name, VARIANT, cname))
        sheet.save(f)
        print("   picture", f.name)


def main():
    args = sys.argv[2:]
    zoom = 40.0
    if "--zoom" in args:
        i = args.index("--zoom")
        zoom = float(args[i + 1])
        del args[i:i + 2]
    names, specs = args[0], args[1:]
    out = ROOT / "out" / "h2h" / "x-eye1" / ("dot" + VARIANT)
    out.mkdir(parents=True, exist_ok=True)
    shapes.classify = classify                      # in memory only
    charts = threads.Charts(out / "thread-charts")
    for case in common.cases(names, "theirs"):
        m = run(case, out, charts)
        b = json.loads((common.OUT / "theirs" / (case["name"] + "_meta.json")).read_text())
        mt = json.loads((common.OUT / "metrics.json").read_text())[case["name"]]["theirs"]
        print("%-9s as is    : %5d stitches %3d trims  kinds %s  short<0.5mm %.1f%%  size %s" % (
            case["name"], b["stats"]["stitches"], b["stats"]["trims"], {k: (v["objects"], v["stitches"]) for k, v in b["kinds"].items()},
            mt["short_stitch_pct"], b["stats"]["size_mm"]))
        print("%-9s variant %s: %5d stitches %3d trims  kinds %s  short<0.5mm %.1f%%  size %s" % (
            case["name"], VARIANT, m["stats"]["stitches"], m["stats"]["trims"], {k: (v["objects"], v["stitches"]) for k, v in m["kinds"].items()},
            m["short_stitch_pct"], m["size_mm"]))
        if specs:
            crops(case["name"], out, specs, zoom)


if __name__ == "__main__":
    main()
