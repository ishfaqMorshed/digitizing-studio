"""Reviewer: is qa.py's 'exposed connector mm' a visible line length or a thread length?
Re-collects the samples qa.connectors() calls exposed (same rule, copied) and measures the length of
the LINE they draw: samples binned to 0.1 mm cells along each stretch are counted once however many
times the needle passes (a there-and-back double run or a bean run is one visible line)."""
import json, sys
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi
from skimage.morphology import skeletonize
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import qa, bench
ref = bench.load_module(bench.REF / "digitize.py", "digitize_ref")
P = ref.PPM
cases = qa.load_cases()
def run(folder, name):
    case = cases[name]
    lab, pal, _ = ref.read_svg(bench.REF / (case.get("vector", name) + "_vector.svg"), case.get("width_mm"), case.get("height_mm"), set())
    data = json.loads((Path(folder) / (name + "_stitches.json")).read_text())
    shift = np.array([lab.shape[1] / P / 2 - data["centre"][0], lab.shape[0] / P / 2 - data["centre"][1]])
    plan = qa.Plan(data["colours"], shift, pal)
    sm = qa.stitch_sim(lab.shape, plan, P)
    h, w = lab.shape
    col_of = np.concatenate([plan.col, [-1]]); under = col_of[sm]
    far = {}
    mask = {}
    total = 0.0
    kinds = {}
    for i in np.nonzero(plan.kind == 0)[0]:
        L = plan.len[i]
        if L < 1e-6: continue
        k = int(plan.col[i])
        if k not in far:
            far[k] = ndi.distance_transform_edt(lab != k) / P > qa.TOL
            mask[k] = np.zeros(lab.shape, bool)
        n = max(1, int(round(L / qa.RUN_SAMPLE_MM)))
        t = (np.arange(n) + 0.5) / n
        x = plan.a[i, 0] + (plan.b[i, 0] - plan.a[i, 0]) * t; y = plan.a[i, 1] + (plan.b[i, 1] - plan.a[i, 1]) * t
        ix = np.clip(np.round(x * P).astype(int), 0, w - 1); iy = np.clip(np.round(y * P).astype(int), 0, h - 1)
        ex = (sm[iy, ix] < i) & (under[iy, ix] != k) & far[k][iy, ix]
        total += ex.sum() * L / n
        mask[k][iy[ex], ix[ex]] = True
    vis = 0.0
    for k, m in mask.items():
        if not m.any(): continue
        m2 = ndi.binary_dilation(m, iterations=2)          # 0.125 mm: joins the passes of one line
        sk = skeletonize(m2)
        # skeleton length: 4-neighbour steps 1 px, diagonal steps sqrt(2) px
        ys, xs = np.nonzero(sk)
        s = set(zip(ys.tolist(), xs.tolist()))
        ln = 0.0
        for (yy, xx) in s:
            for dy, dx, wgt in ((0, 1, 1.0), (1, 0, 1.0), (1, 1, 2 ** 0.5), (1, -1, 2 ** 0.5)):
                if (yy + dy, xx + dx) in s:
                    if wgt > 1 and ((yy + dy, xx) in s or (yy, xx + dx) in s): continue
                    ln += wgt
        vis += ln / P
    print("%-44s %-8s qa exposed (thread) %6.1f mm   visible line about %6.1f mm   ratio %.2f" % (folder, name, total, vis, total / max(vis, 1e-9)))
for f in ("diag/review-scorer/min_baseline", "diag/review-scorer/min_x-keylines", "diag/review-scorer/min_x-sequencing", "diag/review-scorer/min_x-outlines"):
    run(f, "saints")
