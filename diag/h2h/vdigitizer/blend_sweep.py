#!/usr/bin/env python3
"""vdigitizer: how robust is 'drop a blend only when it has no solid core'? Colour step only (prep.quantize), all 17 runs.

    PYTHONDONTWRITEBYTECODE=1 nice -n 10 <ED python> diag/h2h/vdigitizer/blend_sweep.py

For every case the picture is prepared exactly as pipeline.analyse does (load, crop, size, resample) and prep.quantize is
called with my blend rule at several depths and shares, and with the other proposal (a share guard). k-means is fitted once
per case and reused (same input, same seed), so only the rule differs. Output: out/h2h/x-vdigitizer/blend_sweep.json.
"""
import hashlib
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import vd  # noqa: E402
import numpy as np  # noqa: E402
from vd import common, prep, pipeline  # noqa: E402
from digitizer import machines, placements  # noqa: E402

CACHE = {}


class CachedKMeans(vd.RecKMeans):
    def fit(self, X, y=None, sample_weight=None):
        key = (hashlib.sha1(np.ascontiguousarray(X).tobytes()).hexdigest(), self.n_clusters)
        if key in CACHE:
            self.cluster_centers_, self.labels_ = CACHE[key]
            vd.CTX["centres"] = self.cluster_centers_
            vd.CTX["share"] = np.bincount(self.labels_, minlength=self.n_clusters) / len(self.labels_)
            return self
        r = super().fit(X, y, sample_weight)
        CACHE[key] = (self.cluster_centers_, self.labels_)
        return r


RULES = [("shipped", []), ("core 0.5mm 10%", ["blend=0.5,0.10"]), ("core 0.5mm 5%", ["blend=0.5,0.05"]), ("core 0.5mm 20%", ["blend=0.5,0.20"]),
         ("core 0.3mm 10%", ["blend=0.3,0.10"]), ("core 0.3mm 5%", ["blend=0.3,0.05"]), ("core 0.3mm 20%", ["blend=0.3,0.20"]),
         ("core 0.8mm 10%", ["blend=0.8,0.10"]), ("core 0.8mm 5%", ["blend=0.8,0.05"]), ("core 0.8mm 20%", ["blend=0.8,0.20"]),
         ("share 2%", ["blend_share=0.02"]), ("share 4%", ["blend_share=0.04"])]


def prepare(case):
    img = common.image_path(case)
    rgb, transparent = prep.load(img)
    rgb, transparent, (ink_w, ink_h) = prep.crop_to_content(rgb, transparent)
    w, h = case.get("width_mm"), case.get("height_mm")
    mm = min(w / ink_w, h / ink_h) if (w and h) else (w / ink_w if w else h / ink_h)
    src_h, src_w = rgb.shape[:2]
    return prep.resample(rgb, transparent, src_w * mm, src_h * mm), mm


def main():
    out = {}
    for case in common.cases("", "theirs"):
        name = case["name"]
        (work, tmask), mm = prepare(case)
        CACHE.clear()
        res = {}
        for label, fixes in RULES:
            vd.install(fixes)
            prep.KMeans = CachedKMeans
            vd.LOG.clear()
            vd.CTX.clear()
            labels, palette, background = prep.quantize(work, tmask, max_colors=int(case["theirs"].get("max_colors", 8)))
            used = [i for i in range(len(palette)) if (labels == i).any() and i != background]
            # enclosed background may still be thread; count thread colours the way the palette is used later
            res[label] = dict(threads_max=len(palette) - (background is not None), palette=[vd.hexof(p) for p in palette],
                              blend=[dict(b) for b in vd.LOG.get("blend", [])])
        out[name] = dict(mm_per_px=round(mm, 4), rules=res)
        base = res["shipped"]["palette"]
        print("%-12s shipped %d colours %s" % (name, len(base), base), flush=True)
        for label, _ in RULES[1:]:
            pal = res[label]["palette"]
            add, gone = [c for c in pal if c not in base], [c for c in base if c not in pal]
            if add or gone:
                print("     %-16s %d colours  added %s  gone %s" % (label, len(pal), add, gone))
        cand = [b for b in res["core 0.5mm 10%"]["blend"]]
        for b in cand:
            print("     candidate %s share %.2f%%  area %.0f mm2  solid %.1f%% (0.5 mm)  widest %.2f mm  -> %s" % (
                b["colour"], b["flat_share_pct"], b["area_mm2"], b["core_share_pct"], b["widest_mm"], b["decision"]))
    (vd.OUT / "blend_sweep.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
