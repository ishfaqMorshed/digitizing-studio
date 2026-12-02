#!/usr/bin/env python3
"""eye3 (scratch; Embroidery Digitizer imported read-only, patched in memory only): does the 'busy artwork'
fleck merging (prep.absorb_islands, prep.py:169, islands under 2 mm2 are merged into the colour around them)
close the counters of small letters?  Builds the case with a smaller island limit.
    PYTHONDONTWRITEBYTECODE=1 <ED>/.venv/bin/python diag/h2h/eye3/absorb_experiment.py <case> <min_mm2>
Writes out/h2h/x-eye3/variants/<case>_absorb<min>_stitches.json
"""
import json, sys, time
from pathlib import Path
sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common
sys.path.insert(0, str(common.ED))
from digitizer import prep, project, threads, pipeline

name, lim = sys.argv[1], float(sys.argv[2])
case = common.cases(name, "theirs")[0]
_absorb = prep.absorb_islands
def absorb(labels, n, min_mm2=2.0, busy_at=300, keep=None):
    out, merged = _absorb(labels, n, min_mm2=lim, busy_at=busy_at, keep=keep)
    print("absorb_islands with limit %.2f mm2: %d flecks merged" % (lim, merged))
    return out, merged
prep.absorb_islands = absorb
img = common.image_path(case)
rgb, transparent = prep.load(img)
_, _, (ink_w, ink_h) = prep.crop_to_content(rgb, transparent)
w, h = case.get("width_mm"), case.get("height_mm")
mm = min(w / ink_w, h / ink_h) if (w and h) else (w / ink_w if w else h / ink_h)
t = case["theirs"]
t0 = time.time()
an = pipeline.analyse(img, t["placement"], t["machine"], t.get("fabric"), ink_w * mm, int(t.get("max_colors", 8)))
charts = threads.Charts(ROOT / "out/h2h/x-eye3/thread-charts")
proj = project.from_analysis(an, img, charts)
job = project.build(proj, project.Cache())
art = {f"c{c}": [int(v) for v in an.palette[c]] for c in an.order}
thread_of = {tuple(c["rgb"]): c for c in proj["colors"]}
colours = []
for (rgb_, sews), th in zip(job.blocks, job.block_threads):
    c = thread_of.get(tuple(rgb_), {})
    colours.append(dict(rgb=[int(v) for v in rgb_], art_rgb=art.get(c.get("id"), [int(v) for v in rgb_]), name=(th or {}).get("name"),
                        blocks=[[[round(float(x), 3), round(float(y), 3)] for x, y in sw] for sw in sews]))
out = ROOT / "out/h2h/x-eye3/variants"
out.mkdir(parents=True, exist_ok=True)
(out / ("%s_absorb%s_stitches.json" % (name, sys.argv[2]))).write_text(json.dumps(dict(colours=colours)))
print("built: %s  kinds %s  text lines %d  in %.1fs" % (job.stats, {k: sum(1 for r in an.regions if r.kind == k) for k in sorted({r.kind for r in an.regions})}, len(an.text), time.time() - t0))
for w_ in job.warnings:
    if "speck" in w_ or "fleck" in w_ or "letters" in w_ or "running" in w_:
        print("   W:", w_)
