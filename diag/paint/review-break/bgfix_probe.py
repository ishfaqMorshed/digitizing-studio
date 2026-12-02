#!/usr/bin/env python3
"""Review-break feasibility probe for the background defect: give the paint path the background the FLAT path finds
(separate_colours: nearest palette colour of the border, 60 % rule, connected to the border) by making that
background transparent in a copy of the picture, then run engines/paint unchanged on the copy.
Writes copies to diag/paint/review-break/inputs/bgfix_*.png and results to out/paint/review-break/bgfix/."""
import importlib.util
import json
import sys
from pathlib import Path
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
ED = "/Users/macbookair/Downloads/Embroidery-Digitizer-Handoff/Embroidery-Digitizer"
spec = importlib.util.spec_from_file_location("digitize_paint", ROOT / "engines/paint/digitize.py")
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)
cases = {c["name"]: c for c in json.loads((ROOT / "h2h/cases.json").read_text())}
cases.update({c["name"]: c for c in json.loads((ROOT / "diag/paint/review-break/extra_cases.json").read_text())})
cases["muuu_jpg"] = dict(name="muuu_jpg", image="samples/muuu_onwhite.jpg", width_mm=127, height_mm=127, ours=dict(machine="Happy", placement="cap-front", fabric="pique"))
for name in sys.argv[1].split(","):
    c = cases[name]
    image = c["image"].replace("@ED", ED)
    image = image if image.startswith("/") else str(ROOT / image)
    rgb, alpha = p.load_image(image)
    lab, _ = p.separate_colours(rgb, alpha)
    a = np.dstack([rgb, np.where(lab == p.BG, 0, 255).astype(np.uint8)])
    copy = ROOT / "diag/paint/review-break/inputs" / ("bgfix_%s.png" % name)
    Image.fromarray(a, "RGBA").save(copy)
    args = dict(c["ours"], **{k: c[k] for k in ("width_mm", "height_mm") if c.get(k)})
    out = ROOT / "out/paint/review-break/bgfix" / name
    out.parent.mkdir(parents=True, exist_ok=True)
    m = p.paint_measure(*p.load_image(str(copy)))
    try:
        s = p.digitize(str(copy), str(out), **args)
        top = max(s["colours"], key=lambda x: x["stitches"])
        print("%-12s background %.0f %% of the picture; painted=%s; %.1f x %.1f mm, %d stitches, %d trims, %d threads, paint path %s, largest pass %s %d" % (
            name, 100 * (lab == p.BG).mean(), m["painted"], s["width_mm"], s["height_mm"], s["stitches"], s["trims"], len({x["hex"] for x in s["colours"]}),
            any(r.get("kind") == "paint" for r in s["decisions"]), top["hex"], top["stitches"]), flush=True)
    except BaseException as e:
        print("%-12s %s: %s" % (name, type(e).__name__, e), flush=True)
