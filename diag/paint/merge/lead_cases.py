#!/usr/bin/env python3
"""Lead check: run one engine on the pictures behind the reviewers' blocking defects, one after the other.

    .venv/bin/python diag/paint/merge/lead_cases.py <engine folder> <out tag> [case,case,...]

Writes out/paint/lead/<tag>/<case>* and prints size, stitches, trims, threads, the largest pass and its share,
whether the paint path ran, and the worksheet's thread names and warnings."""
import importlib.util
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
ED = "/Users/macbookair/Downloads/Embroidery-Digitizer-Handoff/Embroidery-Digitizer"
cases = {c["name"]: c for c in json.loads((ROOT / "h2h/cases.json").read_text())}
cases.update({c["name"]: c for c in json.loads((ROOT / "diag/paint/review-break/extra_cases.json").read_text())})
MUUU = dict(machine="Happy", placement="cap-front", fabric="pique")
for s in (90, 127, 150):
    cases["muuu_%d" % s] = dict(name="muuu_%d" % s, image="samples/muuu_input.png", width_mm=s, height_mm=s, ours=MUUU)
cases["muuu_jpg"] = dict(name="muuu_jpg", image="samples/muuu_onwhite.jpg", width_mm=127, height_mm=127, ours=MUUU)
DEFAULT = "church,church_bg,x_bee,x_brewshot,x_stjohn,x_surf,muuu_90,muuu_127,muuu_jpg"

engine, tag = sys.argv[1], sys.argv[2]
spec = importlib.util.spec_from_file_location("eng", ROOT / "engines" / engine / "digitize.py")
eng = importlib.util.module_from_spec(spec)
spec.loader.exec_module(eng)
out_dir = ROOT / "out/paint/lead" / tag
out_dir.mkdir(parents=True, exist_ok=True)
for name in (sys.argv[3] if len(sys.argv) > 3 else DEFAULT).split(","):
    c = cases[name]
    image = c["image"].replace("@ED", ED)
    image = image if image.startswith("/") else str(ROOT / image)
    args = dict(c["ours"], **{k: c[k] for k in ("width_mm", "height_mm") if c.get(k)})
    t0 = time.time()
    try:
        s = eng.digitize(image, str(out_dir / name), **args)
    except BaseException as e:
        print("%-11s %s: %s" % (name, type(e).__name__, str(e)[:200]), flush=True)
        continue
    sheet = json.loads((out_dir / (name + "_worksheet.json")).read_text())
    cols = sheet.get("colours", [])
    tot = max(1, sum(x.get("stitches", 0) for x in cols))
    top = max(cols, key=lambda x: x.get("stitches", 0)) if cols else {}
    painted = any(d.get("kind", "").startswith("paint") for d in sheet.get("decisions", []))
    print("%-11s %5.1fs %5.1f x %5.1f mm %6d st %4d trims %2d threads | largest pass %s %s %d st (%.0f %%) | paint=%s" % (
        name, time.time() - t0, sheet.get("width_mm", 0), sheet.get("height_mm", 0), sheet.get("stitches", 0), sheet.get("trims", 0),
        len({x.get("hex") for x in cols}), top.get("name"), top.get("hex"), top.get("stitches", 0), 100.0 * top.get("stitches", 0) / tot, painted), flush=True)
    names = []
    for x in cols:
        if x.get("name") not in names:
            names.append(x.get("name"))
    print("            threads: %s" % "; ".join(str(n) for n in names), flush=True)
    for w in sheet.get("warnings", []):
        print("            WARN: %s" % w[:230], flush=True)
