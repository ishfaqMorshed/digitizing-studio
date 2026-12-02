"""Run an engine on a benchmark case and record, for every piece, how it was classified and
what stitches it produced. Usage:
    python diag/outlines/harness.py <engine_dir> <case> <out_pickle>
"""
import importlib.util
import json
import pickle
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]


def load(engine):
    spec = importlib.util.spec_from_file_location("eng_" + Path(engine).name.replace("-", "_"), Path(engine) / "digitize.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run(engine, case_name, tmp_out):
    eng = load(engine)
    cases = {c["name"]: c for c in json.loads((ROOT / "bench_ref" / "cases.json").read_text())}
    case = cases[case_name]
    rec = dict(pieces=[], strokes=[], patches=[], passes=[], lab=None, pal=None)

    orig_stitch_colour = eng.stitch_colour
    orig_stroke = eng.stroke_stitches
    orig_patch = eng.uncovered_patches
    orig_branches = eng.skeleton_branches
    orig_clean = eng.clean_tails
    state = dict(cur=None)

    def clean_tails(lab, ncol):
        out = orig_clean(lab, ncol)
        rec["lab_raw"] = lab.copy()
        rec["lab"] = out.copy()
        return out

    def skeleton_branches(mask, dt, min_spur=0):
        br = orig_branches(mask, dt, min_spur)
        if state["cur"] is not None:
            state["cur"]["branches"] = br
        return br

    def stroke_stitches(mask, dt, fab, as_run, fine=False, min_hw=0.3, off=(0, 0)):
        s = dict(off=off, shape=mask.shape, as_run=as_run, fine=fine, min_hw=min_hw, mask=mask.copy(), dt=dt, fab=dict(fab))
        state["cur"] = s
        blocks = orig_stroke(mask, dt, fab, as_run, fine, min_hw, off)
        state["cur"] = None
        s["blocks"] = blocks
        rec["strokes"].append(s)
        return blocks

    def uncovered_patches(m, blocks, fab, off=(0, 0)):
        out = orig_patch(m, blocks, fab, off)
        rec["patches"].append(dict(off=off, blocks=out, n_stroke_blocks=len(blocks)))
        return out

    def stitch_colour(comps, later, fab, angle, warnings, name, text_reset=False):
        n0 = len(rec["strokes"])
        items = orig_stitch_colour(comps, later, fab, angle, warnings, name, text_reset)
        rec["passes"].append(dict(name=name, n_comps=len(comps), strokes=list(range(n0, len(rec["strokes"]))),
                                  comps=[dict(sl=(c["sl"][0].start, c["sl"][0].stop, c["sl"][1].start, c["sl"][1].stop),
                                              stroke=c["stroke"], area=c["area"], med=c["med"], p10=c["p10"], p90=c["p90"],
                                              length=c["length"], outer=c.get("outer"), m=c["m"] if c["dt"] is not None else None)
                                         for c in comps],
                                  items=items, fab=dict(fab)))
        return items

    orig_satin = eng.satin_along

    def satin_along(a, spacing, pull, width_scale=1.0, inset=0.0, mask=None, min_hw=0.45, off=(0, 0), **kw):
        pts = orig_satin(a, spacing, pull, width_scale, inset, mask, min_hw, off, **kw)
        if state["cur"] is not None:
            state["cur"].setdefault("satin", []).append(dict(a=np.array(a), spacing=spacing, pull=pull, top=mask is not None,
                                                              min_hw=min_hw, pts=pts, kw=kw))
        return pts

    eng.satin_along = satin_along
    orig_prep = eng.prep_branch

    def prep_branch(path, dt, end_a, end_b, fine=False, mask=None, off=(0, 0)):
        a = orig_prep(path, dt, end_a, end_b, fine, mask, off)
        if state["cur"] is not None:
            state["cur"].setdefault("prep", []).append(dict(path=path, end_a=end_a, end_b=end_b, a=a))
        return a

    eng.prep_branch = prep_branch
    orig_read = eng.read_svg

    def read_svg(path, width_mm, height_mm, warnings):
        lab, pal, size = orig_read(path, width_mm, height_mm, warnings)
        rec["pal_rgb_true"] = [tuple(int(v) for v in c) for c in pal]
        rec["pal_rgb"] = [tuple(int(0.4 * v + 0.6 * 255) for v in c) for c in pal]
        return lab, pal, size

    eng.read_svg = read_svg
    eng.clean_tails = clean_tails
    eng.skeleton_branches = skeleton_branches
    eng.stroke_stitches = stroke_stitches
    eng.uncovered_patches = uncovered_patches
    eng.stitch_colour = stitch_colour
    sheet = eng.digitize(str(ROOT / case["image"]), str(tmp_out), **case["args"])
    rec["sheet"] = sheet
    rec["stitches"] = json.loads(Path(str(tmp_out) + "_stitches.json").read_text())
    rec["PPM"] = eng.PPM
    return rec


if __name__ == "__main__":
    engine, case, out = sys.argv[1], sys.argv[2], sys.argv[3]
    tmp = Path(out).with_suffix("")
    rec = run(engine, case, str(tmp) + "_run")
    with open(out, "wb") as f:
        pickle.dump(rec, f)
    print("passes:")
    for p in rec["passes"]:
        ns = sum(1 for c in p["comps"] if c["stroke"])
        print("  %-12s comps %3d  strokes %3d  items %3d" % (p["name"], p["n_comps"], ns, len(p["items"])))
    print("stroke calls", len(rec["strokes"]), "patch calls", len(rec["patches"]),
          "patch blocks", sum(len(p["blocks"]) for p in rec["patches"]))
