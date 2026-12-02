"""Reviewer: attribution of the saints numbers, scored with bench.score (bench.py is imported, not edited).
Variants are made IN MEMORY from engines/p1-foundation (not deliverables):
  as delivered | bold ignored (bold=0) | old fabric caps | uncovered_patches counted | empty-core blobs counted."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from rev_common import ROOT, HERE, load_engine, CASES
sys.path.insert(0, str(ROOT))
import bench
ref = bench.load_module(bench.REF / "digitize.py", "digitize_ref_attr")
OLD = dict(twill=0.15, pique=0.25, cap=0.30, fleece=0.35, towel=0.40)

def run(tag, case="saints", old_caps=False, **override):
    eng = load_engine(ROOT / "engines/p1-foundation", "attr_" + tag)
    if old_caps:
        for k, v in OLD.items():
            eng.FABRICS[k]["pull"] = v
    cnt = dict(patch_blocks=0, empty_core=0, empty_core_stitches=0, blob_calls=0)
    o_up, o_bs = eng.uncovered_patches, eng.blob_satin
    def up(*a, **k):
        r = o_up(*a, **k); cnt["patch_blocks"] += len(r); return r
    def bs(poly, fab, core=None):
        r = o_bs(poly, fab, core)
        cnt["blob_calls"] += 1
        if core is not None and core.is_empty and r:
            cnt["empty_core"] += 1; cnt["empty_core_stitches"] += len(r[0])
        return r
    eng.uncovered_patches, eng.blob_satin = up, bs
    out = HERE / "attr" / tag
    out.mkdir(parents=True, exist_ok=True)
    c = dict(CASES[case]); args = dict(c["args"]); args.update(override)
    eng.digitize(str(ROOT / c["image"]), str(out / case), **args)
    m = bench.score(c, out, ref)
    return m, cnt

rows = [("saints as delivered", run("saints")), ("saints bold ignored (bold=0)", run("saints_bold0", bold=0.0)),
        ("saints old fabric caps", run("saints_oldcaps", old_caps=True)),
        ("bull as delivered", run("bull", case="bull")), ("frog as delivered", run("frog", case="frog")), ("bull_cap as delivered", run("bull_cap", case="bull_cap")),
        ("bull_cap old fabric caps", run("bull_cap_oldcaps", case="bull_cap", old_caps=True))]
print("%-30s within  exact   bare  edge   trims over7 short  overbuilt | patch blocks, pure under-lap blobs (stitches)" % "variant")
for name, (m, cnt) in rows:
    print("%-30s %5.2f  %5.2f  %4.2f  %.3f  %4d  %3d  %4.2f   %4.2f     | %d, %d (%d)" % (name, m["match_within_tol_pct"], m["exact_match_pct"], m["bare_fabric_pct"],
          m["mean_edge_shift_mm"], m["trims"], m["stitches_over_7mm"], m["short_stitch_pct"], m["overbuilt_pct"], cnt["patch_blocks"], cnt["empty_core"], cnt["empty_core_stitches"]))
