#!/usr/bin/env python3
"""eye3: score any stitch-plan JSON with the lead's ruler (h2h/score.py functions, nothing rewritten, nothing saved):
bare_pct, colour_err, colour_err_art, wrong_pct_art, edge numbers.  Frame placement is taken from an existing side.
  .venv/bin/python diag/h2h/eye3/variant_score.py <case> <frame_side> <label>=<stitches.json> [...]
"""
import json, sys
from pathlib import Path
import numpy as np, cv2
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common, score
PPM, VIEW = score.PPM, score.VIEW
name, side = sys.argv[1], sys.argv[2]
case = common.cases(name)[0]
rgb, ink, foot, fabric = score.target(case)
fr = json.loads((ROOT / "out/h2h/frames" / (name + ".json")).read_text())["sides"][side]
scale, shift = fr["scale"], np.array(fr["shift"])
s = VIEW * PPM
lt = score.to_lab(cv2.GaussianBlur(rgb, (0, 0), s))
for spec in sys.argv[3:]:
    label, path = spec.split("=", 1)
    p = Path(path) if Path(path).is_absolute() else ROOT / path
    seq = [c for c in json.loads(p.read_text())["colours"] if c["blocks"]]
    top = score.paint(ink.shape, seq, scale, shift)
    cover = top >= 0
    n = float(ink.sum())
    m = dict(stitches=sum(len(b) for c in seq for b in c["blocks"]), blocks=sum(len(c["blocks"]) for c in seq),
             threads=len({tuple(c["rgb"]) for c in seq}), bare_pct=round(100 * float((ink & ~cover).sum()) / n, 2))
    region = foot | cover
    for key, field in (("colour_err", "rgb"), ("colour_err_art", "art_rgb")):
        sim = np.empty(rgb.shape, np.uint8)
        sim[:] = fabric
        th = np.array([c.get(field, c["rgb"]) for c in seq], np.uint8)
        sim[cover] = th[top[cover]]
        dE = np.linalg.norm(lt - score.to_lab(cv2.GaussianBlur(sim, (0, 0), s)), axis=2)
        m[key] = round(float(dE[region].mean()), 2)
        m["wrong_pct" + ("" if field == "rgb" else "_art")] = round(100 * float((dE[region] > 20).mean()), 2)
    e, ideal, T = score.edges(rgb, foot, fabric, seq, top)
    m.update({k: e[k] for k in ("edge_scatter_mm", "edge_rough_pct", "edge_lost_pct", "edge_extra_pct") if k in e})
    print("%-34s %s" % (label, json.dumps(m)), flush=True)
