"""bshapes scratch: thread colours kept by quantize() as shipped vs with the trial colour rules, every design.
(front end only: load, resample, quantize - no stitches)"""
import sys
sys.dont_write_bytecode = True
import bfront as bf
import run_variant as rv
import numpy as np

names = sys.argv[1:] or [c["name"] for c in bf.common.cases()]
for name in names:
    case = bf.case_by_name(name)
    t = case["theirs"]
    img, ink_w, ink_h, mm = bf.case_scale(case)
    rgb0, tr0 = bf.prep.load(img)
    rgb, tr, _ = bf.prep.crop_to_content(rgb0, tr0)
    work, tmask = bf.prep.resample(rgb, tr, rgb.shape[1] * mm, rgb.shape[0] * mm)
    mc = int(t.get("max_colors", 8))
    out = []
    for label, kw in (("shipped", {}), ("core_blend", dict(is_blend=rv.make_is_blend(True, False))), ("core_blend+thin_shade", dict(is_blend=rv.make_is_blend(True, True)))):
        rv.STATE["log"] = []
        log = {}
        labels, pal, bg = bf.quantize_traced(work, tmask, max_colors=mc, log=log, **kw)
        threads = [bf.hexof(c) for i, c in enumerate(pal) if i != bg]
        out.append((label, threads, list(rv.STATE["log"])))
    base = out[0][1]
    print("%-12s shipped %d: %s" % (name, len(base), " ".join(base)))
    for label, threads, lg in out[1:]:
        add = [c for c in threads if c not in base]
        gone = [c for c in base if c not in threads]
        print("   %-22s %d  %s%s" % (label, len(threads), ("+ " + " ".join(add) + "  ") if add else "", ("- " + " ".join(gone)) if gone else ("same" if not add else "")))
        for l in lg:
            print("        ", l)
