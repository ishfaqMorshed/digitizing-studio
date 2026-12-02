#!/usr/bin/env python3
"""Run the Embroidery Digitizer on ONE image the way its app does (analyse -> project -> build), like h2h/run_theirs.py,
and write the neutral stitch plan. Run with THAT project's Python. Nothing is written into its folder.

    <ED>/.venv/bin/python diag/h2h/aself/run_theirs_one.py <image> <width_mm> <out_stem> [fabric] [placement] [max_colors]
"""
import json
import sys
import time
from pathlib import Path

ED = Path("/Users/macbookair/Downloads/Embroidery-Digitizer-Handoff/Embroidery-Digitizer")
sys.path.insert(0, str(ED))
import pyembroidery as pe
from digitizer import export, prep, project, threads
from digitizer.pipeline import analyse


def main():
    img, width, out = Path(sys.argv[1]), float(sys.argv[2]), Path(sys.argv[3])
    fabric = sys.argv[4] if len(sys.argv) > 4 else "twill"
    placement = sys.argv[5] if len(sys.argv) > 5 else "left-chest"
    max_colors = int(sys.argv[6]) if len(sys.argv) > 6 else 8
    out.parent.mkdir(parents=True, exist_ok=True)
    charts = threads.Charts(out.parent / "thread-charts")
    t0 = time.time()
    an = analyse(img, placement, "tajima", fabric, width, max_colors)
    art = {f"c{c}": [int(v) for v in an.palette[c]] for c in an.order}
    proj = project.from_analysis(an, img, charts)
    job = project.build(proj, project.Cache())
    thread_of = {tuple(c["rgb"]): c for c in proj["colors"]}
    colours = []
    for (rgb_, sews), th in zip(job.blocks, job.block_threads):
        c = thread_of.get(tuple(rgb_), {})
        colours.append(dict(rgb=[int(v) for v in rgb_], art_rgb=art.get(c.get("id"), [int(v) for v in rgb_]),
                            blocks=[[[round(float(x), 3), round(float(y), 3)] for x, y in sw] for sw in sews]))
    Path(str(out) + "_stitches.json").write_text(json.dumps(dict(colours=colours)))
    pe.write(export.to_pattern(job), str(out) + ".dst", export.file_settings("dst", an.mach, 3))
    objs = [dict(kind=o["kind"], angle=o.get("angle"), stitches=int(job.objects.get(o["id"], {}).get("stitches", 0)),
                 bounds=[round(v, 2) for v in o.get("bounds", [])] if o.get("bounds") else None) for o in proj["objects"]]
    regs = [dict(kind=r.kind, angle=round(float(r.angle), 1), width=round(float(r.width), 2), area=round(float(r.poly.area), 1),
                 bounds=[round(float(v), 2) for v in r.poly.bounds], n_pts=len(r.poly.exterior.coords)) for r in an.regions]
    meta = dict(seconds=round(time.time() - t0, 1), stats=job.stats, warnings=job.warnings, size_mm=[an.w_mm, an.h_mm],
                regions=regs, settings=dict(fill_spacing=an.settings.fill_spacing, fill_stitch=an.settings.fill_stitch, pull=an.settings.pull,
                                            underlay_spacing=an.settings.underlay_spacing, overlap=an.settings.overlap))
    Path(str(out) + "_meta.json").write_text(json.dumps(meta, indent=1))
    print(json.dumps(dict(stats=job.stats, regions=len(regs), seconds=meta["seconds"])))


if __name__ == "__main__":
    main()
