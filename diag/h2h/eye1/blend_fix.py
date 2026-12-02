#!/usr/bin/env python3
"""eye1 experiment (scratch only, nothing in the Embroidery Digitizer folder is changed):
prep.quantize drops every k-means colour that lies on the line between two kept colours as an anti-aliasing
"blend" (prep._is_blend), whatever its share of the artwork. On 'saints' that removes the dark grey of the cross
(4.4 % of the flat pixels) and the orange of the flames (7.3 %). Here quantize is copied and the blend test is
applied only to colours holding less than BLEND_MAX_SHARE of the flat pixels; the real package is imported
read-only and prep.quantize is replaced in memory.

    nice -n 10 <ED>/.venv/bin/python diag/h2h/eye1/blend_fix.py saints [frog bull ...] [--render]

Writes out/h2h/x-eye1/blendfix/<case>_stitches.json, <case>_meta.json and, with --render,
out/h2h/x-eye1/<case>__blendfix_sheet.png (artwork | Studio | Digitizer as is | Digitizer with the change).
"""
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common  # noqa: E402

sys.path.insert(0, str(common.ED))
from sklearn.cluster import KMeans  # noqa: E402
from digitizer import prep, project, threads  # noqa: E402
from digitizer import render as ed_render  # noqa: E402
from digitizer import trueview  # noqa: E402
from digitizer.pipeline import analyse  # noqa: E402

BLEND_MAX_SHARE = 0.02
OUT = ROOT / "out" / "h2h" / "x-eye1" / "blendfix"


def quantize(rgb, transparent, max_colors=8, merge_de=22.0, min_share=0.0015):
    """Copy of digitizer.prep.quantize (prep.py:78-133); the ONLY change is the share test on the blend rule."""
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
    order = np.argsort(-share)
    kept = []
    for i in order:
        if share[i] < min_share:
            continue
        if any(np.linalg.norm(centres[i] - centres[j]) < merge_de for j in kept):
            continue
        if share[i] < BLEND_MAX_SHARE and prep._is_blend(centres[i], [centres[j] for j in kept]):   # <-- the change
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


def run(case, charts):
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
                            blocks=[[[round(float(x), 3), round(float(y), 3)] for x, y in sw] for sw in sews]))
    (OUT / (case["name"] + "_stitches.json")).write_text(json.dumps(dict(colours=colours)))
    meta = dict(seconds=secs, stats=job.stats, warnings=job.warnings, palette=["#%02x%02x%02x" % tuple(v) for v in art.values()],
                threads=[c["name"] for c in colours])
    (OUT / (case["name"] + "_meta.json")).write_text(json.dumps(meta, indent=1))
    return meta


def label(im, text, sub=""):
    bar = 54
    out = Image.new("RGB", (im.width, im.height + bar), "white")
    out.paste(im, (0, bar))
    d = ImageDraw.Draw(out)
    d.text((8, 4), text, fill="black", font=ImageFont.load_default(size=22))
    d.text((8, 31), sub, fill=(70, 70, 70), font=ImageFont.load_default(size=16))
    return out


def sheet(name, k=11.0):
    frame = json.loads((common.OUT / "frames" / (name + ".json")).read_text())
    ppm = frame["ppm"]
    Hmm, Wmm = frame["shape"][0] / ppm, frame["shape"][1] / ppm
    H, W = int(Hmm * k), int(Wmm * k)
    art = Image.open(common.OUT / "frames" / (name + "_art.png")).convert("RGB")

    def blocks(f, side):
        sc, (sx, sy) = frame["sides"][side]["scale"], frame["sides"][side]["shift"]
        out = []
        for c in json.loads(f.read_text())["colours"]:
            sews = [[(x * sc + sx, y * sc + sy) for x, y in b] for b in c["blocks"] if len(b) > 1]
            if sews:
                out.append((tuple(int(v) for v in c["rgb"]), sews))
        return out
    plans = [("Digitizing Studio", blocks(common.OUT / "ours" / (name + "_stitches.json"), "ours")),
             ("Embroidery Digitizer (as is)", blocks(common.OUT / "theirs" / (name + "_stitches.json"), "theirs")),
             ("Embroidery Digitizer, blend rule limited to colours under 2 %", blocks(OUT / (name + "_stitches.json"), "theirs"))]
    cloth = ed_render.fabric_for(plans[1][1])
    tiles = [label(art.resize((W, H), Image.LANCZOS), "Artwork")]
    for title, pl in plans:
        n = sum(len(b) - 1 for _, bl in pl for b in bl)
        tiles.append(label(Image.fromarray(trueview.render_blocks(pl, k, 0.0, 0.0, H, W, cloth)), title,
                           "%d thread colours, %d stitches, %d runs" % (len({rgb for rgb, _ in pl}), n, sum(len(bl) for _, bl in pl))))
    gap = 10
    out = Image.new("RGB", (sum(t.width for t in tiles) + gap * (len(tiles) - 1), max(t.height for t in tiles)), "white")
    x = 0
    for t in tiles:
        out.paste(t, (x, 0))
        x += t.width + gap
    out.save(ROOT / "out" / "h2h" / "x-eye1" / (name + "__blendfix_sheet.png"))


def main():
    names = [a for a in sys.argv[1:] if not a.startswith("--")]
    OUT.mkdir(parents=True, exist_ok=True)
    prep.quantize = quantize                       # in memory only
    charts = threads.Charts(OUT / "thread-charts")
    for case in common.cases(",".join(names), "theirs"):
        m = run(case, charts)
        before = json.loads((common.OUT / "theirs" / (case["name"] + "_meta.json")).read_text())
        print("%-9s as is : %5d stitches %3d trims %d colours %s" % (case["name"], before["stats"]["stitches"], before["stats"]["trims"],
                                                                     before["stats"]["colors"], before["threads"]))
        print("%-9s change: %5d stitches %3d trims %d colours %s  palette %s" % (case["name"], m["stats"]["stitches"], m["stats"]["trims"],
                                                                                  m["stats"]["colors"], m["threads"], m["palette"]))
        if "--render" in sys.argv:
            sheet(case["name"])


if __name__ == "__main__":
    main()
