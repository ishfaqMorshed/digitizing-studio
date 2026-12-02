#!/usr/bin/env python3
"""Checker's own runner for the Embroidery Digitizer engine (package imported read-only, nothing written in its folder).
Built the way h2h/run_theirs.py builds a design (analyse -> project -> build), with a few read-only probes.

    PYTHONDONTWRITEBYTECODE=1 nice -n 10 <ED>/.venv/bin/python diag/h2h/vcritic/run_digitizer.py --only tiger [--inner thread]
        [--width 60] [--image file] [--name tiger_w60] [--tag sizes] [--formats pes,jef]

Probes printed: object kinds before and after shapes.satinize, shapes that satinize drops, 'small dot' shapes over 3 mm.
Output: out/h2h/x-vcritic/<tag>/<name>_stitches.json, .dst, _meta.json (+ other formats when asked).
"""
import argparse
import json
import resource
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common

sys.path.insert(0, str(common.ED))
import pyembroidery as pe
from digitizer import export, pipeline, prep, project, shapes, threads
from digitizer.pipeline import analyse

PROBE = {}
_orig_satinize = shapes.satinize


def satinize_probe(regions):
    before = [(r.kind, round(r.poly.area, 1), round(r.width, 2), list(r.notes), r.color) for r in regions]
    out = _orig_satinize(regions)
    after = [(r.kind, round(r.poly.area, 1), round(r.width, 2), list(r.notes), r.color) for r in out]
    kinds = lambda rows: {k: (sum(1 for r in rows if r[0] == k), round(sum(r[1] for r in rows if r[0] == k), 1)) for k in ("satin", "fill", "run")}
    lost = []
    kept_ids = {id(r) for r in out}
    area_out = sum(r.poly.area for r in out)
    for r in regions:
        if id(r) in kept_ids:
            continue
        # a region that was replaced: does anything of its colour still cover its inside point?
        p = r.poly.representative_point()
        if not any(o.color == r.color and o.poly.buffer(0.05).contains(p) for o in out):
            lost.append(dict(kind=r.kind, area=round(r.poly.area, 1), width=round(r.width, 2), notes=list(r.notes), colour=int(r.color),
                             box=[round(v, 1) for v in r.poly.bounds]))
    PROBE.update(before=kinds(before), after=kinds(after), n_before=len(before), n_after=len(after), dropped_by_satinize=lost,
                 small_dots_over_3mm=[dict(area=b[1], width=b[2], colour=int(b[4])) for b, r in zip(before, regions)
                                      if "small dot" in b[3] and max(r.poly.bounds[2] - r.poly.bounds[0], r.poly.bounds[3] - r.poly.bounds[1]) > 3.0],
                 satin_by_classify=[dict(area=b[1], width=b[2]) for b in before if b[0] == "satin" and b[1] >= 150],
                 area_before=round(sum(b[1] for b in before), 1), area_after=round(area_out, 1))
    return out


shapes.satinize = satinize_probe


def run(case, out, charts, a):
    name = a.name or case["name"]
    img = Path(a.image) if a.image else common.image_path(case)
    rgb, transparent = prep.load(img)
    _, _, (ink_w, ink_h) = prep.crop_to_content(rgb, transparent)
    w, h = case.get("width_mm"), case.get("height_mm")
    if a.width or a.height:
        w, h = a.width, a.height
    mm = min(w / ink_w, h / ink_h) if (w and h) else (w / ink_w if w else h / ink_h)
    t = case["theirs"]
    t0 = time.time()
    kw = {}
    if a.inner:
        kw["inner_background"] = a.inner
    an = analyse(img, t["placement"], a.machine or t["machine"], a.fabric or t.get("fabric"), ink_w * mm, int(t.get("max_colors", 8)), **kw)
    t1 = time.time()
    art = {f"c{c}": [int(v) for v in an.palette[c]] for c in an.order}
    proj = project.from_analysis(an, img, charts)
    job = project.build(proj, project.Cache())
    secs = round(time.time() - t0, 1)
    thread_of = {tuple(c["rgb"]): c for c in proj["colors"]}
    colours = []
    for (rgb_, sews), th in zip(job.blocks, job.block_threads):
        c = thread_of.get(tuple(rgb_), {})
        nm = " ".join(str(x) for x in ((th or {}).get("chart"), (th or {}).get("code"), (th or {}).get("name")) if x)
        colours.append(dict(rgb=[int(v) for v in rgb_], art_rgb=art.get(c.get("id"), [int(v) for v in rgb_]), name=nm,
                            blocks=[[[round(float(x), 3), round(float(y), 3)] for x, y in sw] for sw in sews],
                            trim=[bool(getattr(sw, "trim", True)) for sw in sews]))
    (out / (name + "_stitches.json")).write_text(json.dumps(dict(colours=colours)))
    pat = export.to_pattern(job)
    pe.write(pat, str(out / (name + ".dst")), export.file_settings("dst", an.mach, 3))
    for fmt in [f for f in (a.formats or "").split(",") if f]:
        pe.write(export.to_pattern(job), str(out / (name + "." + fmt)), export.file_settings(fmt, an.mach, 3))
    kinds = {}
    for o in proj["objects"]:
        k = kinds.setdefault(o["kind"], dict(objects=0, stitches=0))
        k["objects"] += 1
        k["stitches"] += int(job.objects.get(o["id"], {}).get("stitches", 0))
    meta = dict(seconds=secs, analyse_seconds=round(t1 - t0, 1), stats=job.stats, warnings=job.warnings, analysis_warnings=list(getattr(an, "warnings", [])),
                size_mm=[round(an.w_mm, 1), round(an.h_mm, 1)], ink_mm=[round(ink_w * mm, 1), round(ink_h * mm, 1)], objects=len(proj["objects"]), kinds=kinds,
                threads=[c["name"] for c in colours], probe=dict(PROBE), inner_left_as_fabric=str(getattr(an, "inner", None))[:200],
                peak_rss_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6, 0), text=str(getattr(an, "text", ""))[:300])
    (out / (name + "_meta.json")).write_text(json.dumps(meta, indent=1, default=str))
    return name, meta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--tag", default="theirs_check")
    ap.add_argument("--inner")
    ap.add_argument("--width", type=float)
    ap.add_argument("--height", type=float)
    ap.add_argument("--image")
    ap.add_argument("--name")
    ap.add_argument("--machine")
    ap.add_argument("--fabric")
    ap.add_argument("--formats")
    a = ap.parse_args()
    out = ROOT / "out" / "h2h" / "x-vcritic" / a.tag
    out.mkdir(parents=True, exist_ok=True)
    charts = threads.Charts(out / "thread-charts")
    for case in common.cases(a.only, "theirs"):
        try:
            name, m = run(case, out, charts, a)
            st, p = m["stats"], m["probe"]
            print("%-14s %6d stitches %4d trims %2d colours %5.1fs (analyse %.1fs) rss %d MB  kinds %s" % (
                name, st["stitches"], st["trims"], st["colors"], m["seconds"], m["analyse_seconds"], m["peak_rss_mb"],
                {k: (v["objects"], v["stitches"]) for k, v in m["kinds"].items()}), flush=True)
            print("     before satinize %s -> after %s (count, mm2); satin regions of 150 mm2+ made by classify: %s" % (p.get("before"), p.get("after"), p.get("satin_by_classify")))
            print("     dropped by satinize: %s" % p.get("dropped_by_satinize"))
            print("     'small dot' shapes over 3 mm: %s ; left as fabric (inner): %s ; threads %s" % (p.get("small_dots_over_3mm"), m["inner_left_as_fabric"], m["threads"]))
            for wmsg in (m["warnings"] + m["analysis_warnings"])[:6]:
                print("     warning:", str(wmsg)[:160])
        except BaseException as e:
            traceback.print_exc()
            print("%-12s ERROR %s: %s" % (case["name"], type(e).__name__, e), flush=True)


if __name__ == "__main__":
    main()
