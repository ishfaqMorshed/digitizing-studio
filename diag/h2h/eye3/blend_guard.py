#!/usr/bin/env python3
"""eye3 (scratch; the Embroidery Digitizer package is imported read-only and patched in memory only):
 1. which real thread does its chart pick for a few artwork colours, alone (nearest) and in the one-thread-per-colour
    assignment it really uses;
 2. replay of prep.quantize with ONE change: a colour that owns at least GUARD of the sampled picture is never
    thrown away as 'a blend of two kept colours' (prep._is_blend, prep.py:135).
    PYTHONDONTWRITEBYTECODE=1 <ED>/.venv/bin/python diag/h2h/eye3/blend_guard.py <case> <max_colors> [guard=0.04] [build]
 With 'build' the design is built with that patch and written to out/h2h/x-eye3/variants/<case>_blendguard_stitches.json
"""
import json, sys, time
from pathlib import Path
sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common
sys.path.insert(0, str(common.ED))
import numpy as np
from digitizer import prep, project, threads, pipeline

name, max_colors = sys.argv[1], int(sys.argv[2])
GUARD = 0.04
for a in sys.argv[3:]:
    if a.startswith("guard="):
        GUARD = float(a[6:])
case = common.cases(name, "theirs")[0]
charts = threads.Charts(ROOT / "out/h2h/x-eye3/thread-charts")
chart = charts.pick([])
print("chart:", chart, "threads in it:", len(charts.get(chart)))
probe = [[85, 63, 45], [63, 51, 40], [130, 93, 60], [172, 118, 65], [205, 145, 78], [242, 166, 43], [42, 199, 194], [58, 121, 23], [231, 75, 68], [250, 113, 15], [116, 116, 109]]
for c in probe:
    th, rgb = charts.thread_for(chart, c)
    print("   nearest thread to %-16s -> %-22s %s" % (c, th["name"], rgb))

# --- patched blend rule: needs each centre's share, so wrap KMeans results through a module-level table
_orig_blend = prep._is_blend
state = {"share": None, "centres": None}
from sklearn.cluster import KMeans as _KM
class KM(_KM):
    def fit(self, X, *a, **k):
        r = super().fit(X, *a, **k)
        state["centres"] = self.cluster_centers_
        state["share"] = np.bincount(self.labels_, minlength=len(self.cluster_centers_)) / len(self.labels_)
        return r
prep.KMeans = KM
def is_blend(c, kept, tol=14.0):
    if state["centres"] is not None:
        i = int(np.argmin(np.linalg.norm(state["centres"] - c, axis=1)))
        if state["share"][i] >= GUARD:
            return False
    return _orig_blend(c, kept, tol)
prep._is_blend = is_blend

img = common.image_path(case)
rgb, transparent = prep.load(img)
_, _, (ink_w, ink_h) = prep.crop_to_content(rgb, transparent)
w, h = case.get("width_mm"), case.get("height_mm")
mm = min(w / ink_w, h / ink_h) if (w and h) else (w / ink_w if w else h / ink_h)
t = case["theirs"]
t0 = time.time()
an = pipeline.analyse(img, t["placement"], t["machine"], t.get("fabric"), ink_w * mm, max_colors)
pal = [[int(v) for v in an.palette[c]] for c in an.order]
print("blend guard %.0f%%, max_colors %d -> %d thread colours kept: %s" % (100 * GUARD, max_colors, len(pal), pal))
print("   regions:", {k: sum(1 for r in an.regions if r.kind == k) for k in sorted({r.kind for r in an.regions})}, "warnings:", [x for x in an.warnings if "fleck" in x or "speck" in x])
proj = project.from_analysis(an, img, charts)
print("   threads:", [(c["thread"] or {}).get("name") for c in proj["colors"]])
if "build" in sys.argv:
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
    (out / ("%s_blendguard_stitches.json" % name)).write_text(json.dumps(dict(colours=colours)))
    print("   built: %s in %.1fs" % (job.stats, time.time() - t0))
