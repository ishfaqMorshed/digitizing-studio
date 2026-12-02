"""Shared harness of the palette fix round (diag/fix-palette).

One corpus for every check, read in place (nothing is copied or edited outside this folder):
    author    diag/p1b/synth              14 designs of the original author, 4 required/extra copies each
    author*   diag/p1b/synth/_stress      the same designs at JPEG 50, JPEG 30, quarter size, quarter JPEG 75
    reviewer  diag/review-palette/synth   12 designs of the adversarial reviewer
    fix       diag/fix-palette/synth      designs added in this round (make_synth_fix.py), with stress copies
    real      samples/, diag/vector/variants/, diag/review-palette/real/, diag/review-palette/perf/

evaluate() is the original author's pass rule (diag/p1b/synth_test.py), unchanged:
  * the number of colours holding at least 0.05% of the design equals the number of threads wanted, and
  * every ink (or group of inks that is one thread) owns a label of its own: the commonest label inside the
    ink is not fabric, is not shared with another ink, and covers at least 80% of the ink's interior, and
  * that label does not spill: at least 85% of its pixels lie on the ink.
Results are cached per engine source (sha1) and image, so a second run of an unchanged engine is instant."""
import sys, os, json, hashlib, importlib.util, time
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
CACHE = HERE/"_cache"
VARIANTS = [("full", ".png"), ("half", "_half.png"), ("jpg75", "_jpg75.jpg"), ("half_jpg75", "_half_jpg75.jpg")]
REQUIRED = ("full", "half", "jpg75")                      # the three copies the brief asks for
STRESS = [("jpg50", "_jpg50.jpg"), ("jpg30", "_jpg30.jpg"), ("quarter", "_quarter.png"), ("quarter_jpg75", "_quarter_jpg75.jpg")]
_MODS = {}


def load(engine):
    """Engine module by folder (relative to the workspace root), loaded once per process."""
    if engine not in _MODS:
        spec = importlib.util.spec_from_file_location("dg_" + engine.replace("/", "_").replace("-", "_"), ROOT/engine/"digitize.py")
        m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); _MODS[engine] = m
    return _MODS[engine]


def flat_mask(rgb):
    lo = ndi.minimum_filter(rgb, size=(3, 3, 1)).astype(np.int16); hi = ndi.maximum_filter(rgb, size=(3, 3, 1)).astype(np.int16)
    return (hi - lo).max(axis=2) <= 18


def premerge(dg, path):
    """Label map and palette as they are just before merge_fringe_colours (separate_colours up to that call)."""
    rgb, alpha = dg.load_image(str(path)); flat = flat_mask(rgb)
    pal = dg.detect_palette(rgb, flat)
    d = np.stack([np.linalg.norm(rgb.astype(np.float32) - c.astype(np.float32), axis=2) for c in pal], axis=2)
    lab = d.argmin(axis=2); sure = flat | (d.min(axis=2) < 30)
    idx = ndi.distance_transform_edt(~sure, return_distances=False, return_indices=True)
    return lab[idx[0], idx[1]], pal


def used(lab, pal, share=0.0005):
    n = (lab != -1).sum()
    return [k for k in range(len(pal)) if (lab == k).sum() > share * n]


def fmt(c):
    return "(%d,%d,%d)" % tuple(int(round(v)) for v in c)


# ------------------------------------------------------------------ corpus
def _synth(tag, folder, meta_file, variants, truth_folder=None):
    folder = ROOT/folder
    meta = json.loads((ROOT/meta_file).read_text())
    out = []
    for name, m in meta.items():
        for v, suf in variants:
            p = folder/(name + suf)
            if p.exists():
                out.append(dict(set=tag, design=name, variant=v, path=str(p.relative_to(ROOT)),
                                truth=str(((ROOT/truth_folder) if truth_folder else folder).relative_to(ROOT)/(name + "_truth.npy")),
                                names=m["names"], groups=m["groups"], expected=len(m["groups"]), also_ok=m.get("also_ok")))
    return out


def synth(stress=False):
    """Synthetic designs with ground truth. stress=False: full, half, JPEG 75, half JPEG 75; True: the harsher copies."""
    v = STRESS if stress else VARIANTS
    out = _synth("author", "diag/p1b/synth/_stress" if stress else "diag/p1b/synth", "diag/p1b/synth/synth.json", v, "diag/p1b/synth")
    if not stress:
        out += _synth("reviewer", "diag/review-palette/synth", "diag/review-palette/synth/meta.json", v)
    if (HERE/"synth/synth.json").exists():
        out += _synth("fix", "diag/fix-palette/synth/_stress" if stress else "diag/fix-palette/synth", "diag/fix-palette/synth/synth.json", v, "diag/fix-palette/synth")
    return out


def real():
    """Real artwork and its degraded copies (no ground truth: compared engine against engine)."""
    out = [dict(set="real", design=n, variant="orig", path=p) for n, p in
           (("saints", "samples/saints_input.png"), ("bull", "samples/bull_input.png"), ("frog", "samples/frog_input.webp"))]
    for tag, folder in (("saints copy", "diag/vector/variants"), ("reviewer copy", "diag/review-palette/real"), ("reviewer perf", "diag/review-palette/perf")):
        for f in sorted(os.listdir(ROOT/folder)):
            if f.lower().endswith((".png", ".jpg", ".webp")) and not f.startswith("_"):
                out.append(dict(set=tag, design=f.split("_")[0], variant=os.path.splitext(f)[0], path=folder + "/" + f))
    return out


# ------------------------------------------------------------------ evaluation
def _score(lab, pal, e):
    truth = np.load(ROOT/e["truth"])
    if truth.shape != lab.shape:
        truth = np.asarray(Image.fromarray(truth).resize((lab.shape[1], lab.shape[0]), Image.NEAREST))
    use = used(lab, pal); owners, why = {}, []
    for g in e["groups"]:
        m = np.isin(truth, g)
        core = ndi.binary_erosion(m, iterations=2)
        if core.sum() < 0.3 * m.sum():
            core = m
        gname = "+".join(e["names"][i] for i in g)
        if core.sum() == 0:
            why.append("%s not drawn" % gname); continue
        vals, cnts = np.unique(lab[core], return_counts=True)
        k = int(vals[cnts.argmax()]); rec = cnts.max() / core.sum()
        if k == -1:
            why.append("%s became fabric" % gname)
        elif rec < 0.8:
            why.append("%s only %.0f%% in one label" % (gname, 100*rec))
        if k in owners and k != -1:
            why.append("%s MERGED with %s" % (gname, owners[k]))
        elif k != -1:
            grow = ndi.binary_dilation(m, iterations=max(2, round(0.004 * max(lab.shape)))) | (truth == -2)
            prec = (grow & (lab == k)).sum() / max(1, (lab == k).sum())
            if prec < 0.85:
                why.append("%s label spills: only %.0f%% of it is on the ink" % (gname, 100*prec))
        owners.setdefault(k, gname)
    for k in use:
        if k in owners:
            continue
        if e.get("also_ok") == len(use) and ((truth == -2) & (lab == k)).sum() > 0.7 * (lab == k).sum():
            continue                               # the optional extra thread, sitting on the 'either' pixels
        why.append("extra colour %s %.2f%%" % (fmt(pal[k]), 100*(lab == k).sum()/(lab != -1).sum()))
    if len(use) not in (e["expected"], e.get("also_ok")) and not why:
        why.append("count %d" % len(use))
    return why


def _one(job):
    engine, e = job
    dg = load(engine); t = time.time()
    rgb, alpha = dg.load_image(str(ROOT/e["path"])); lab, pal = dg.separate_colours(rgb, alpha)
    sec = time.time() - t; use = used(lab, pal)
    r = dict(n=len(use), cols=[fmt(pal[k]) for k in use], sec=round(sec, 2), npal=len(pal),
             sig=hashlib.sha1(lab.astype(np.int16).tobytes() + np.round(pal, 6).tobytes()).hexdigest()[:16])
    if "truth" in e:
        r["why"] = _score(lab, pal, e)
    return r


def _key(engine):
    return hashlib.sha1((ROOT/engine/"digitize.py").read_bytes()).hexdigest()[:16]


def run(engine, entries, workers=8, fresh=False):
    """Results (same order as entries) of separate_colours for one engine, from the cache where possible."""
    CACHE.mkdir(exist_ok=True); f = CACHE/(_key(engine) + ".json")
    cache = {} if fresh or not f.exists() else json.loads(f.read_text())
    todo = [e for e in entries if e["path"] not in cache]
    if todo:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            for e, r in zip(todo, ex.map(_one, [(engine, e) for e in todo], chunksize=1)):
                cache[e["path"]] = r
        f.write_text(json.dumps(cache))
    return [cache[e["path"]] for e in entries]
