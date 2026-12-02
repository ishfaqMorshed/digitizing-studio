#!/usr/bin/env python3
"""eye3: run the Embroidery Digitizer on one h2h case exactly as h2h/run_theirs.py does and
keep what the neutral stitch plan throws away: per stitch segment its kind (top / underlay /
walk / link), the object it belongs to and that object's stitch type (satin / fill / run).
Nothing is written into the Embroidery Digitizer folder (bytecode writing is switched off).

    PYTHONDONTWRITEBYTECODE=1 <ED>/.venv/bin/python diag/h2h/eye3/label_theirs.py tiger

Writes out/h2h/x-eye3/<case>_labelled.json
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common

sys.path.insert(0, str(common.ED))
from digitizer import prep, project, threads
from digitizer.pipeline import analyse
from digitizer import stitches as _st

NOROUTE = "noroute" in sys.argv
if NOROUTE:
    _st.ROUTE_SATIN = False      # in memory only: the one-go satin route switched off

OUT = ROOT / "out" / "h2h" / "x-eye3"


def main():
    name = sys.argv[1]
    case = [c for c in common.cases(name, "theirs")][0]
    img = common.image_path(case)
    rgb, transparent = prep.load(img)
    _, _, (ink_w, ink_h) = prep.crop_to_content(rgb, transparent)
    w, h = case.get("width_mm"), case.get("height_mm")
    mm = min(w / ink_w, h / ink_h) if (w and h) else (w / ink_w if w else h / ink_h)
    t = case["theirs"]
    an = analyse(img, t["placement"], t["machine"], t.get("fabric"), ink_w * mm, int(t.get("max_colors", 8)))
    charts = threads.Charts(OUT / "thread-charts")
    proj = project.from_analysis(an, img, charts)
    job = project.build(proj, project.Cache())
    objs = {o["id"]: o for o in proj["objects"]}
    cols = {c["id"]: c for c in proj["colors"]}
    art = {f"c{c}": [int(v) for v in an.palette[c]] for c in an.order}
    segs = []
    for oid in proj["sequence"]:
        if oid not in job.objects:
            continue
        info = job.objects[oid]
        sewn = info.get("sewn", [])
        kinds_all = info.get("sewn_kinds", [[]] * len(sewn))
        for (trim, pts, walks), kinds in zip(sewn, kinds_all):
            lab = ["link"] * len(pts)
            for i0, i1, k in kinds:
                for i in range(i0 + 1, i1 + 1):
                    if i < len(lab):
                        lab[i] = k
            for s0, e0 in walks:
                for i in range(s0 + 1, min(e0, len(pts) - 1) + 1):
                    lab[i] = "walk"
            segs.append(dict(oid=oid, trim=bool(trim), pts=[[round(float(x), 3), round(float(y), 3)] for x, y in pts], lab=lab))
    out = dict(
        case=name, stats=job.stats, warnings=job.warnings,
        colours={cid: dict(rgb=[int(v) for v in c["rgb"]], art=art.get(cid), thread=(c.get("thread") or {}).get("name")) for cid, c in cols.items()},
        objects=[dict(id=o["id"], color=o["color"], kind=o["kind"], width=o["width"], angle=o["angle"], text_line=o.get("text_line"),
                      notes=o.get("notes"), shell=o["shell"], holes=o["holes"],
                      stitches=int(job.objects.get(o["id"], {}).get("stitches", 0))) for o in proj["objects"]],
        runs=segs)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / (name + ("_noroute" if NOROUTE else "") + "_labelled.json")).write_text(json.dumps(out))
    kinds = {}
    for o in out["objects"]:
        k = kinds.setdefault(o["kind"], [0, 0])
        k[0] += 1
        k[1] += o["stitches"]
    print(name, job.stats, kinds, flush=True)


if __name__ == "__main__":
    main()
