#!/usr/bin/env python3
"""Digitizer with ONE function swapped in memory (its folder is never written): experiments for the transfer list.

    <ED>/.venv/bin/python diag/h2h/aself/run_theirs_patch.py <patch> <case,case> [out tag]

patch:
  none       the engine as it is (control)
  blendcore  prep.quantize keeps a 'blend' colour when it has a solid core of its own (Studio's fringe test:
             a colour is an edge artefact only if it never forms a solid area). Copy of prep.quantize with that one test added.
Writes out/h2h/x-aself/variants/<tag>/<case>_stitches.json, .dst, _meta.json (the layout h2h/score.py reads).
"""
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common

sys.path.insert(0, str(common.ED))
import pyembroidery as pe
from digitizer import export, prep, project, threads
from digitizer import pipeline
from sklearn.cluster import KMeans


def quantize_blendcore(rgb, transparent, max_colors=8, merge_de=22.0, min_share=0.0015):
    """prep.quantize, with one change: a colour lying between two kept colours is dropped as a blend only when it
    has no solid core (after eroding its area by 0.3 mm less than 12 % is left)."""
    if transparent.all():
        raise ValueError("the picture is completely transparent - there is no logo in it.")
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    grad = cv2.Sobel(lab[..., 0], cv2.CV_32F, 1, 0) ** 2 + cv2.Sobel(lab[..., 0], cv2.CV_32F, 0, 1) ** 2
    core = grad <= cv2.erode(grad, np.ones((5, 5), np.uint8)) + 1e-3
    flat = ((grad < np.percentile(grad, 85)) | core) & ~transparent
    sample = lab[flat] if flat.sum() > 500 else lab[~transparent].reshape(-1, 3)
    if len(sample) > 60000:
        sample = sample[np.random.default_rng(0).choice(len(sample), 60000, replace=False)]
    k = min(max_colors + 4, max(2, len(np.unique(sample.astype(np.int32), axis=0))))
    km = KMeans(n_clusters=k, n_init=4, random_state=0).fit(sample)
    centres = km.cluster_centers_
    share = np.bincount(km.labels_, minlength=k) / len(km.labels_)
    # --- added: how much of each colour is solid area
    first = prep.nearest_centre(lab, centres)
    first[transparent] = -1
    r = max(1, int(round(0.3 * prep.PX_PER_MM)))
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    solid = []
    for i in range(k):
        m = (first == i).astype(np.uint8)
        solid.append(float(cv2.erode(m, ker).sum()) / max(1.0, float(m.sum())))
    order = np.argsort(-share)
    kept = []
    for i in order:
        if share[i] < min_share:
            continue
        if any(np.linalg.norm(centres[i] - centres[j]) < merge_de for j in kept):
            continue
        if prep._is_blend(centres[i], [centres[j] for j in kept]) and solid[i] < 0.12:      # <- the one change
            continue
        kept.append(i)
    extra = 1 if transparent.mean() <= 0.05 else 0
    for n_keep in (max_colors + extra, max_colors):
        sel = kept[:max(1, n_keep)]
        centres_k = centres[sel]
        labels = prep.nearest_centre(lab, centres_k)
        labels = prep.majority_filter(labels, len(centres_k)).copy()
        labels[transparent] = -1
        background = prep.find_background(labels, transparent)
        threads_n = len(centres_k) - (background is not None)
        if threads_n <= max_colors or n_keep == max_colors:
            break
    centres = centres_k
    palette_lab = centres.astype(np.uint8).reshape(-1, 1, 3)
    palette = cv2.cvtColor(palette_lab, cv2.COLOR_LAB2RGB).reshape(-1, 3)
    if background is not None:
        n, comp = cv2.connectedComponents((labels == background).astype(np.uint8))
        edge = np.unique(np.concatenate([comp[0], comp[-1], comp[:, 0], comp[:, -1]]))
        outside = np.isin(comp, edge[edge > 0])
        labels[outside] = -1
    return labels, palette, background


def run(case, out, charts):
    img = common.image_path(case)
    rgb, transparent = prep.load(img)
    _, _, (ink_w, ink_h) = prep.crop_to_content(rgb, transparent)
    w, h = case.get("width_mm"), case.get("height_mm")
    mm = min(w / ink_w, h / ink_h) if (w and h) else (w / ink_w if w else h / ink_h)
    t = case["theirs"]
    t0 = time.time()
    an = pipeline.analyse(img, t["placement"], t["machine"], t.get("fabric"), ink_w * mm, int(t.get("max_colors", 8)))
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
                            blocks=[[[round(float(x), 3), round(float(y), 3)] for x, y in sw] for sw in sews]))
    (out / (case["name"] + "_stitches.json")).write_text(json.dumps(dict(colours=colours)))
    pe.write(export.to_pattern(job), str(out / (case["name"] + ".dst")), export.file_settings("dst", an.mach, 3))
    meta = dict(seconds=secs, stats=job.stats, warnings=job.warnings, palette=["#%02x%02x%02x" % tuple(v) for v in art.values()],
                threads=[c["name"] for c in colours], objects=len(proj["objects"]))
    (out / (case["name"] + "_meta.json")).write_text(json.dumps(meta, indent=1))
    return meta


def main():
    patch, names = sys.argv[1], sys.argv[2]
    tag = sys.argv[3] if len(sys.argv) > 3 else "theirs_" + patch
    if patch == "blendcore":
        prep.quantize = quantize_blendcore
    out = ROOT / "out" / "h2h" / "x-aself" / "variants" / tag
    out.mkdir(parents=True, exist_ok=True)
    charts = threads.Charts(out / "thread-charts")
    for case in common.cases(names, "theirs"):
        m = run(case, out, charts)
        st = m["stats"]
        print("%-10s %6d stitches %4d trims %2d colours %5.1fs  palette %s  threads %s" % (case["name"], st["stitches"], st["trims"], st["colors"],
                                                                                   m["seconds"], m["palette"], m["threads"]), flush=True)


if __name__ == "__main__":
    main()
