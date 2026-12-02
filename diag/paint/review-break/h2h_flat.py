#!/usr/bin/env python3
"""Review-break step 2: the head-to-head flat cases through engines/satin and engines/paint.
One process, one case after the other. Writes out/paint/review-break/h2h/<engine>/<case>_* and
diag/paint/review-break/h2h_flat.json. For each case: the three paint measures, both plan hashes,
stitches / trims / threads of both."""
import hashlib
import importlib.util
import json
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
ED = "/Users/macbookair/Downloads/Embroidery-Digitizer-Handoff/Embroidery-Digitizer"
OUT = ROOT / "out/paint/review-break/h2h"
NAMES = ["fqs", "badge", "patch", "mountains", "text_lowres", "thin_lines", "brew", "monogram", "tiger", "church"]


def load(name):
    spec = importlib.util.spec_from_file_location("digitize_" + name.replace("-", "_"), ROOT / "engines" / name / "digitize.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def main():
    only = set(sys.argv[1].split(",")) if len(sys.argv) > 1 else set(NAMES)
    cases = {c["name"]: c for c in json.loads((ROOT / "h2h/cases.json").read_text())}
    extra = ROOT / "diag/paint/review-break/extra_cases.json"      # my own extra inputs (stitch-preview screenshots, a photo on paper)
    if extra.exists():
        cases.update({c["name"]: c for c in json.loads(extra.read_text())})
    engines = {"satin": load("satin"), "paint": load("paint")}
    res_file = ROOT / "diag/paint/review-break/h2h_flat.json"
    res = json.loads(res_file.read_text()) if res_file.exists() else {}
    for name in (NAMES if len(sys.argv) < 2 else sys.argv[1].split(",")):      # extra h2h cases (church_bg, muuu ...) can be named
        c = cases[name]
        image = c["image"].replace("@ED", ED)
        if not image.startswith("/"):
            image = str(ROOT / image)
        args = dict(c["ours"])
        for k in ("width_mm", "height_mm"):
            if c.get(k):
                args[k] = c[k]
        row = dict(image=image, args=args)
        p = engines["paint"]
        rgb, alpha = p.load_image(image)
        pm = p.paint_measure(rgb, alpha)
        row["measure"] = {k: (round(v, 4) if isinstance(v, float) else v) for k, v in pm.items()}
        for en, eng in engines.items():
            out = OUT / en / name
            out.parent.mkdir(parents=True, exist_ok=True)
            t0 = time.time()
            try:
                sheet = eng.digitize(image, str(out), **args)
                plan = Path(str(out) + "_stitches.json")
                row[en] = dict(status="ok", sha=hashlib.sha256(plan.read_bytes()).hexdigest(), stitches=sheet["stitches"],
                               trims=sheet["trims"], colour_changes=sheet["colour_changes"],
                               threads=len({x["hex"] for x in sheet["colours"]}),
                               sheet_sha=hashlib.sha256(json.dumps({k: v for k, v in sheet.items() if k != "source"}, sort_keys=True, default=str).encode()).hexdigest(),
                               dst_sha=hashlib.sha256(Path(str(out) + ".dst").read_bytes()).hexdigest(),
                               seconds=round(time.time() - t0, 1))
            except SystemExit as e:
                row[en] = dict(status="SystemExit", message=str(e), seconds=round(time.time() - t0, 1))
            except BaseException as e:
                row[en] = dict(status="EXCEPTION", message="%s: %s" % (type(e).__name__, e), tb=traceback.format_exc()[-2500:],
                               seconds=round(time.time() - t0, 1))
        a, b = row["satin"], row["paint"]
        row["same_plan"] = a.get("sha") == b.get("sha") and a["status"] == b["status"] and a.get("message") == b.get("message")
        row["same_sheet"] = a.get("sheet_sha") == b.get("sheet_sha")
        res[name] = row
        res_file.write_text(json.dumps(res, indent=1))
        print("%-12s painted=%s flat %.3f fit %.3f kept %.3f | satin %s %s st %s tr %s th | paint %s %s st %s tr %s th | plan %s sheet %s | %.0fs %.0fs" % (
            name, pm["painted"], pm["flat"], pm["fit"], pm["kept"], a["status"], a.get("stitches"), a.get("trims"), a.get("threads"),
            b["status"], b.get("stitches"), b.get("trims"), b.get("threads"),
            "SAME" if row["same_plan"] else "DIFFERENT", "same" if row["same_sheet"] else "different", a["seconds"], b["seconds"]), flush=True)


if __name__ == "__main__":
    main()
