#!/usr/bin/env python3
"""Review-break: is the stitched background (church_bg, bee) only a matter of PAINT_BG_DE? engines/paint is loaded
unchanged and the constant is set in memory (nothing on disk changes); python bgtest.py <PAINT_BG_DE> case[,case]
Prints the design size at the ordered size, stitches, trims, threads and the largest thread's share."""
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
ED = "/Users/macbookair/Downloads/Embroidery-Digitizer-Handoff/Embroidery-Digitizer"
spec = importlib.util.spec_from_file_location("digitize_paint", ROOT / "engines/paint/digitize.py")
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)
de = float(sys.argv[1])
p.PAINT_BG_DE = de
cases = {c["name"]: c for c in json.loads((ROOT / "h2h/cases.json").read_text())}
cases.update({c["name"]: c for c in json.loads((ROOT / "diag/paint/review-break/extra_cases.json").read_text())})
cases["muuu_jpg"] = dict(name="muuu_jpg", image="samples/muuu_onwhite.jpg", width_mm=127, height_mm=127, ours=dict(machine="Happy", placement="cap-front", fabric="pique"))
for name in sys.argv[2].split(","):
    c = cases[name]
    image = c["image"].replace("@ED", ED)
    image = image if image.startswith("/") else str(ROOT / image)
    args = dict(c["ours"], **{k: c[k] for k in ("width_mm", "height_mm") if c.get(k)})
    out = ROOT / "out/paint/review-break/bgtest" / ("de%g" % de) / name
    out.parent.mkdir(parents=True, exist_ok=True)
    rgb, design = p.paint_load(image, args.get("width_mm"), args.get("height_mm"))
    try:
        s = p.digitize(image, str(out), **args)
        top = max(s["colours"], key=lambda x: x["stitches"])
        print("PAINT_BG_DE %g %-12s design %.0f mm2 (%.0f %% of its frame) -> %.1f x %.1f mm, %d stitches, %d trims, %d threads, largest pass %s %d stitches" % (
            de, name, design.sum() / 256, 100 * design.mean(), s["width_mm"], s["height_mm"], s["stitches"], s["trims"], len({x["hex"] for x in s["colours"]}), top["hex"], top["stitches"]), flush=True)
    except BaseException as e:
        print("PAINT_BG_DE %g %-12s %s: %s" % (de, name, type(e).__name__, e), flush=True)
