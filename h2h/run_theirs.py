#!/usr/bin/env python3
"""Run the Embroidery Digitizer engine on the head-to-head cases, the way its app does
(analyse -> project with real thread colours -> build), and write each result in the neutral
form the scorer reads. Run with THAT project's Python, from anywhere:

    <ED>/.venv/bin/python h2h/run_theirs.py [--only tiger,fqs] [--out out/h2h/theirs]

Nothing is written into the Embroidery Digitizer folder.
Per case: <case>_stitches.json (thread colours and stitch runs in mm), <case>.dst, <case>_meta.json.
"""
import argparse
import json
import sys
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common

sys.path.insert(0, str(common.ED))
import pyembroidery as pe
from digitizer import export, prep, project, threads
from digitizer.pipeline import analyse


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
    secs = round(time.time() - t0, 1)
    thread_of = {tuple(c["rgb"]): c for c in proj["colors"]}
    colours = []
    for (rgb_, sews), th in zip(job.blocks, job.block_threads):
        c = thread_of.get(tuple(rgb_), {})
        name = " ".join(str(x) for x in ((th or {}).get("chart"), (th or {}).get("code"), (th or {}).get("name")) if x)
        colours.append(dict(rgb=[int(v) for v in rgb_], art_rgb=art.get(c.get("id"), [int(v) for v in rgb_]), name=name,
                            blocks=[[[round(float(x), 3), round(float(y), 3)] for x, y in sw] for sw in sews],
                            trim=[bool(getattr(sw, "trim", True)) for sw in sews]))
    (out / (case["name"] + "_stitches.json")).write_text(json.dumps(dict(colours=colours)))
    pe.write(export.to_pattern(job), str(out / (case["name"] + ".dst")), export.file_settings("dst", an.mach, 3))
    kinds = {}
    for o in proj["objects"]:
        k = kinds.setdefault(o["kind"], dict(objects=0, stitches=0))
        k["objects"] += 1
        k["stitches"] += int(job.objects.get(o["id"], {}).get("stitches", 0))
    meta = dict(seconds=secs, stats=job.stats, warnings=job.warnings, size_mm=[round(an.w_mm, 1), round(an.h_mm, 1)],
                ink_mm=[round(ink_w * mm, 1), round(ink_h * mm, 1)], objects=len(proj["objects"]), kinds=kinds,
                thread_chart=proj["settings"].get("thread_chart"), palette=["#%02x%02x%02x" % tuple(v) for v in art.values()],
                threads=[c["name"] for c in colours])
    (out / (case["name"] + "_meta.json")).write_text(json.dumps(meta, indent=1))
    return meta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--out", default=str(common.OUT / "theirs"))
    a = ap.parse_args()
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    charts = threads.Charts(out / "thread-charts")
    for case in common.cases(a.only, "theirs"):
        try:
            m = run(case, out, charts)
            st = m["stats"]
            print("%-12s %6d stitches %4d trims %2d colours  %5.1fs  kinds %s" % (
                case["name"], st["stitches"], st["trims"], st["colors"], m["seconds"],
                {k: v["objects"] for k, v in m["kinds"].items()}), flush=True)
        except BaseException as e:
            traceback.print_exc()
            (out / (case["name"] + "_meta.json")).write_text(json.dumps(dict(error="%s: %s" % (type(e).__name__, e))))
            print("%-12s ERROR %s: %s" % (case["name"], type(e).__name__, e), flush=True)


if __name__ == "__main__":
    main()
