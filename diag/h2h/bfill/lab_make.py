#!/usr/bin/env python3
"""Fill lab, Digitizer side. Test shapes -> artwork PNG -> top-layer tatami generated with Digitizer's own
fill generator in several row-turn variants (nothing else changes), plus the whole engine on the same artwork.

    <ED python> diag/h2h/bfill/lab_make.py [--angle 45]

Writes out/h2h/x-bfill/lab/: lab.png, shapes.json, case.json and one folder per variant holding
lab_stitches.json + lab.dst (the neutral form h2h/score.py reads):
    ed_asis, ed_shared, ed_shared_out, ed_shared_mid     top layer only, no underlay, no lock stitches
    edfull_asis, edfull_shared                           the whole engine (analyse -> project -> build)
"""
import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import edlib
from edlib import common, pe, stitches, threads

import numpy as np
from PIL import Image, ImageDraw
from shapely import affinity
from shapely.geometry import Point, Polygon

LAB = common.OUT / "x-bfill" / "lab"
PXMM = 20


def shapes():
    out = {}
    out["disc"] = Point(15, 15).buffer(11, 64)
    out["square"] = Polygon([(31, 6), (49, 6), (49, 24), (31, 24)])
    out["diamond"] = affinity.rotate(Polygon([(56, 7), (72, 7), (72, 23), (56, 23)]), 45, origin=(64, 15))
    out["letterF"] = Polygon([(80, 4), (96, 4), (96, 9), (85, 9), (85, 13.5), (93, 13.5), (93, 18.5), (85, 18.5), (85, 28), (80, 28)])
    out["bar"] = affinity.rotate(Polygon([(8, 44), (36, 44), (36, 47.2), (8, 47.2)]), -20, origin=(22, 45.6))
    out["triangle"] = Polygon([(46, 56), (70, 50), (48, 36)])
    ring = Point(88, 45).buffer(10, 64).difference(Point(88, 45).buffer(4.5, 48))
    out["ring"] = ring
    return out


def draw(shp, path):
    ss = 4
    xs = [c for g in shp.values() for c in g.bounds[::2]]
    ys = [c for g in shp.values() for c in g.bounds[1::2]]
    W, H = int((max(xs) + 6) * PXMM), int((max(ys) + 6) * PXMM)
    im = Image.new("RGB", (W * ss, H * ss), (255, 255, 255))
    d = ImageDraw.Draw(im)
    for g in shp.values():
        d.polygon([(x * PXMM * ss, y * PXMM * ss) for x, y in g.exterior.coords], fill=(20, 20, 20))
        for h in g.interiors:
            d.polygon([(x * PXMM * ss, y * PXMM * ss) for x, y in h.coords], fill=(255, 255, 255))
    im.resize((W, H), Image.LANCZOS).save(path)
    return min(xs), min(ys), max(xs), max(ys)


def write_raw(out, blocks, rgb=(20, 20, 20)):
    out.mkdir(parents=True, exist_ok=True)
    blocks = [[[round(float(x), 3), round(float(y), 3)] for x, y in b] for b in blocks if len(b) > 1]
    (out / "lab_stitches.json").write_text(json.dumps(dict(colours=[dict(rgb=list(rgb), blocks=blocks)])))
    pts = [p for b in blocks for p in b]
    cx = (min(p[0] for p in pts) + max(p[0] for p in pts)) / 2
    cy = (min(p[1] for p in pts) + max(p[1] for p in pts)) / 2
    pat = pe.EmbPattern()
    for i, b in enumerate(blocks):
        if i:
            pat.add_command(pe.TRIM)
        pat.add_stitch_absolute(pe.JUMP, (b[0][0] - cx) * 10, (b[0][1] - cy) * 10)
        for x, y in b:
            pat.add_stitch_absolute(pe.STITCH, (x - cx) * 10, (y - cy) * 10)
    pat.add_command(pe.TRIM)
    pat.add_command(pe.END)
    pe.write(pat, str(out / "lab.dst"), dict(edlib.export.COMMON, trim_at=3))
    (out / "lab_meta.json").write_text(json.dumps(dict(seconds=None, blocks=len(blocks), points=len(pts))))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--angle", type=float, default=45.0)
    a = ap.parse_args()
    LAB.mkdir(parents=True, exist_ok=True)
    shp = shapes()
    x0, y0, x1, y1 = draw(shp, LAB / "lab.png")
    (LAB / "shapes.json").write_text(json.dumps({k: g.wkt for k, g in shp.items()}))
    case = dict(name="lab", image="out/h2h/x-bfill/lab/lab.png", width_mm=round(x1 - x0, 3), angle=a.angle,
                ours=dict(machine="Tajima", placement="left-chest", fabric="twill"),
                theirs=dict(machine="tajima", placement="left-chest", fabric="twill"))
    (LAB / "case.json").write_text(json.dumps(case, indent=1))
    s = stitches.Settings.build("twill")
    print("settings: spacing %.2f stitch %.1f pull %.2f min_stitch %.2f" % (s.fill_spacing, s.fill_stitch, s.pull, s.min_stitch))
    for mode in ("asis", "shared", "shared_out", "shared_mid", "hybrid"):
        edlib.install(mode, record=(mode == "asis"))
        blocks = []
        for name, g in shp.items():
            for p in stitches.fill_paths(g, a.angle, s.fill_spacing, s.fill_stitch, pull=s.pull):
                blocks.append(stitches.clean(p, s.min_stitch))
        edlib.uninstall()
        write_raw(LAB / ("ed_" + mode), blocks)
        L = np.concatenate([np.hypot(*np.diff(np.round(np.array(b) * 10) / 10, axis=0).T) for b in blocks if len(b) > 1])
        print("ed_%-11s blocks %3d  stitches %6d  under 0.5 mm %5.2f %%  under 0.3 mm %5.2f %%" % (
            mode, len(blocks), len(L), 100 * (L < 0.5).mean(), 100 * (L < 0.3).mean()))
    charts = threads.Charts(common.OUT / "x-bfill" / "thread-charts")
    for mode in ("asis", "shared"):
        edlib.install(mode)
        an, proj, job, secs = edlib.run_case(case, charts)
        edlib.uninstall()
        edlib.write_plan(an, proj, job, LAB / ("edfull_" + mode), "lab", secs)
        L = np.array([v[3] for v in edlib.dst_lengths(job)])
        kinds = {}
        for o in proj["objects"]:
            kinds[o["kind"]] = kinds.get(o["kind"], 0) + 1
        print("edfull_%-7s stitches %6d trims %3d  under 0.5 mm %5.2f %%  objects %s  angles %s" % (
            mode, job.stats["stitches"], job.stats["trims"], 100 * (L < 0.5).mean(), kinds,
            sorted({round(float(r.angle), 0) for r in job._regions})))


if __name__ == "__main__":
    main()
