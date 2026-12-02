#!/usr/bin/env python3
"""Judge A, feasibility trial of the main graft of my merge plan (NOT a fifth prototype, not tuned):
paint-layers' stitch plan fed with paint-colour's thread palette.

    python diag/paint/judgeA/merge-trial/make_trial.py      writes diag/paint/judgeA/merge-trial/digitize.py

The trial engine is engines/paint-layers/digitize.py with two changes, both in stage 1:
  1. the stand-in k-means palette of paint_colours() is replaced by paint-colour's paint_palette()
     (hue-weighted merge, colours under 15 mm2 dropped), called from the paint-colour engine file as it is;
     everything else in paint_colours() (loading, 0.2 mm median, nearest-colour labels) stays;
  2. after paint_simplify(), a colour left with under 15 mm2 goes to its nearest neighbour (paint-colour's rule).
Nothing else is touched, no constant is changed. The source engines are only read."""
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
src = (ROOT / "engines" / "paint-layers" / "digitize.py").read_text()

def swap(text, old, new, count=1):
    assert text.count(old) == count, (old[:60], text.count(old))
    return text.replace(old, new)

# 1. the palette
old = """    cv2.setRNGSeed(7)                                 # the same picture always gives the same colours
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 40, 0.2)
    sample = px[::max(1, len(px) // 150000)]
    _, _, cen = cv2.kmeans(sample, min(PAINT_COLOURS, len(sample)), None, crit, 3, cv2.KMEANS_PP_CENTERS)
    cen, wgt = [c for c in cen], [1.0] * len(cen)
    while len(cen) > 2:                               # two clusters nearer than PAINT_COLOUR_MERGE are one thread
        D = np.linalg.norm(np.array(cen)[:, None] - np.array(cen)[None], axis=2) + np.eye(len(cen)) * 1e6
        i, j = np.unravel_index(D.argmin(), D.shape)
        if D[i, j] >= PAINT_COLOUR_MERGE:
            break
        cen[i] = (cen[i] * wgt[i] + cen[j] * wgt[j]) / (wgt[i] + wgt[j])
        wgt[i] += wgt[j]
        del cen[j], wgt[j]
    cen = np.array(cen, np.float32)
"""
new = """    # JUDGE-A TRIAL 1: paint-colour's thread palette instead of the stand-in k-means
    col = _trial_colour_engine()
    wd = design.astype(np.float32)
    full = rgb[idx[0], idx[1]].astype(np.float32)
    view = cv2.GaussianBlur(full * wd[..., None], (0, 0), col.PAINT_VIEW * PPM) / np.maximum(cv2.GaussianBlur(wd, (0, 0), col.PAINT_VIEW * PPM), 1e-3)[..., None]
    pv = col.paint_lab(view)[design]                 # every pixel's colour at viewing distance, as paint-colour reads it
    step = max(1, len(pv) // 150000)
    cen = np.array(col.paint_palette(pv[::step], step / PPM ** 2), np.float32)
"""
src = swap(src, old, new)

helper = '''
_TRIAL = {}


def _trial_colour_engine():
    """JUDGE-A TRIAL: the paint-colour engine file, loaded as it is, for its palette function."""
    if "col" not in _TRIAL:
        import importlib.util
        p = Path(__file__).resolve().parents[4] / "engines" / "paint-colour" / "digitize.py"
        spec = importlib.util.spec_from_file_location("judge_trial_paint_colour", p)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        _TRIAL["col"] = m
    return _TRIAL["col"]


def _trial_min_colour(lab, pal):
    """JUDGE-A TRIAL 2: a colour left with under paint-colour's PAINT_MIN_COLOUR mm2 after the simplification
    is not worth a thread change and goes to its nearest neighbour (hue counted more than lightness)."""
    col = _trial_colour_engine()
    lab = lab.copy()
    plab = col.paint_lab(np.asarray(pal, np.float32).reshape(-1, 1, 3).astype(np.uint8)).reshape(-1, 3)
    while True:
        area = np.bincount(lab[lab != BG], minlength=len(pal)) / PPM ** 2
        live = np.nonzero(area > 0)[0]
        if len(live) < 2:
            break
        k = int(live[np.argmin(area[live])])
        if area[k] >= col.PAINT_MIN_COLOUR:
            break
        others = [j for j in live if j != k]
        lab[lab == k] = others[int(np.argmin([np.linalg.norm((plab[k] - plab[j]) * [col.PAINT_L_WEIGHT, 1, 1]) for j in others]))]
    return lab


def paint_colours('''
src = swap(src, "\ndef paint_colours(", helper)

# 2. the hook
old = """            lab0 = paint_simplify(lab0, pal0)
"""
new = """            lab0 = paint_simplify(lab0, pal0)
            lab0 = _trial_min_colour(lab0, pal0)         # JUDGE-A TRIAL 2
"""
src = swap(src, old, new)
# 3. trial knobs, read from the environment so one file serves several runs (defaults = the engines' own values)
old = """def _trial_colour_engine():
    \"\"\"JUDGE-A TRIAL: the paint-colour engine file, loaded as it is, for its palette function.\"\"\"
    if "col" not in _TRIAL:"""
new = """def _trial_colour_engine():
    \"\"\"JUDGE-A TRIAL: the paint-colour engine file, loaded as it is, for its palette function.\"\"\"
    global PAINT_RAMP_STEP, PAINT_NEAR_TONE
    import os
    PAINT_RAMP_STEP = float(os.environ.get("JUDGE_RAMP_STEP", PAINT_RAMP_STEP))       # Lab step between two shades of one ramp
    PAINT_NEAR_TONE = float(os.environ.get("JUDGE_NEAR_TONE", PAINT_NEAR_TONE))       # Lab distance of 'near shades'
    if "col" not in _TRIAL:"""
src = swap(src, old, new)
old = """        _TRIAL["col"] = m
"""
new = """        m.PAINT_MERGE_DE = float(os.environ.get("JUDGE_MERGE_DE", m.PAINT_MERGE_DE))  # paint-colour: distance under which two colours are one thread
        m.PAINT_L_WEIGHT = float(os.environ.get("JUDGE_L_WEIGHT", m.PAINT_L_WEIGHT))
        _TRIAL["col"] = m
"""
src = swap(src, old, new)
(HERE / "digitize.py").write_text(src)
print("written", HERE / "digitize.py", len(src.splitlines()), "lines")
