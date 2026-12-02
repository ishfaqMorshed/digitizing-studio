#!/usr/bin/env python3
"""vdigitizer hybrid (b), step 2: Digitizer's stitch engine fed with Studio's colours and shapes. My own adapter.

    PYTHONDONTWRITEBYTECODE=1 nice -n 10 <ED python> diag/h2h/vdigitizer/hyb_b.py --cases tiger,frog [--fixes "dot"] [--variant d_on_s]

The flat picture from hyb_b_prep.py goes through Digitizer's own analyse -> project -> build (as h2h/run_theirs.py does).
ONE thing is replaced in memory: prep.quantize. Instead of finding colours it gives every pixel Studio's nearest colour
(then Digitizer's own majority vote on the labels), so no colour is merged or dropped; transparent = no thread. Everything
after that (tracing, classify, halos, lettering, satinize, stitches, sequencing) is Digitizer's. --fixes takes vd.py switches.
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import vd  # noqa: E402
import cv2  # noqa: E402
import numpy as np  # noqa: E402
import pyembroidery as pe  # noqa: E402
from vd import common, prep, pipeline, threads  # noqa: E402
from digitizer import export, project  # noqa: E402

IN = vd.OUT / "d_on_s_in"
PAL = {}


def quantize_studio(rgb, transparent, max_colors=8, merge_de=22.0, min_share=0.0015):
    pal = np.array(PAL["palette"], np.uint8)
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    centres = cv2.cvtColor(pal.reshape(-1, 1, 3), cv2.COLOR_RGB2LAB).reshape(-1, 3).astype(np.float32)
    labels = prep.nearest_centre(lab, centres)
    labels = prep.majority_filter(labels, len(centres)).copy()
    labels[transparent] = -1
    vd.CTX.update(lab=lab, transparent=transparent, work=rgb, labels=labels, palette=pal, background=None)
    vd.LOG["palette"] = [vd.hexof(p) for p in pal]
    vd.LOG["label_area_mm2"] = [round(float((labels == i).sum()) / vd.PX ** 2, 1) for i in range(len(pal))]
    return labels, pal, None


def run(name, out, charts):
    case = common.cases(name)[0]
    info = json.loads((IN / (name + ".json")).read_text())
    PAL["palette"] = info["palette"]
    img = IN / (name + ".png")
    rgb, transparent = prep.load(img)
    _, _, (ink_w, ink_h) = prep.crop_to_content(rgb, transparent)
    t = case["theirs"]
    t0 = time.time()
    an = pipeline.analyse(img, t["placement"], t["machine"], t.get("fabric"), ink_w / info["ppm"], max(8, len(info["palette"])))
    art = {f"c{c}": [int(v) for v in an.palette[c]] for c in an.order}
    proj = project.from_analysis(an, img, charts)
    job = project.build(proj, project.Cache())
    secs = round(time.time() - t0, 1)
    thread_of = {tuple(c["rgb"]): c for c in proj["colors"]}
    colours = []
    for (rgb_, sews), th in zip(job.blocks, job.block_threads):
        c = thread_of.get(tuple(rgb_), {})
        nm = " ".join(str(x) for x in ((th or {}).get("chart"), (th or {}).get("code"), (th or {}).get("name")) if x)
        colours.append(dict(rgb=[int(v) for v in rgb_], art_rgb=art.get(c.get("id"), [int(v) for v in rgb_]), name=nm,
                            blocks=[[[round(float(x), 3), round(float(y), 3)] for x, y in sw] for sw in sews]))
    (out / (name + "_stitches.json")).write_text(json.dumps(dict(colours=colours)))
    pe.write(export.to_pattern(job), str(out / (name + ".dst")), export.file_settings("dst", an.mach, 3))
    kinds = {}
    for o in proj["objects"]:
        kinds[o["kind"]] = kinds.get(o["kind"], 0) + 1
    meta = dict(seconds=secs, stats=job.stats, warnings=job.warnings, size_mm=[round(an.w_mm, 1), round(an.h_mm, 1)], kinds=kinds,
                palette=["#%02x%02x%02x" % tuple(v) for v in art.values()], threads=[c["name"] for c in colours])
    (out / (name + "_meta.json")).write_text(json.dumps(meta, indent=1))
    vd.LOG.update(threads=meta["threads"], kinds=kinds, dropped=an.dropped)
    (out / (name + "_log.json")).write_text(json.dumps(vd.LOG, indent=1))
    st = job.stats
    print("%-10s Digitizer stitch engine on Studio's %d colours: %d stitches, %d trims, %d thread colours, %.1fs, kinds %s" % (
        name, len(info["palette"]), st["stitches"], st["trims"], st["colors"], secs, kinds), flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", required=True)
    ap.add_argument("--fixes", default="")
    ap.add_argument("--variant", default="d_on_s")
    a = ap.parse_args()
    vd.install([f for f in a.fixes.split(";") if f])
    prep.quantize = quantize_studio
    out = vd.OUT / a.variant
    out.mkdir(parents=True, exist_ok=True)
    charts = threads.Charts(out / "thread-charts")
    for name in a.cases.split(","):
        vd.LOG.clear()
        vd.CTX.clear()
        try:
            run(name, out, charts)
        except BaseException as e:
            import traceback
            traceback.print_exc()
            print("%-10s ERROR %s: %s" % (name, type(e).__name__, e), flush=True)


if __name__ == "__main__":
    main()
