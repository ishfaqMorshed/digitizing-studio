"""bshapes scratch: score a trial variant with the lead's own ruler (h2h/score.py), next to the baseline numbers.
    .venv/bin/python diag/h2h/bshapes/score_variant.py fixA saints tiger bull
Nothing is written into out/h2h/ except out/h2h/x-bshapes/<variant>/metrics.json."""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(ROOT / "h2h"))
import common
import score as S

variant, names = sys.argv[1], sys.argv[2:]
base = json.loads((common.OUT / "metrics.json").read_text())
side = "x-bshapes/" + variant
mf = common.OUT / side / "metrics.json"
res = json.loads(mf.read_text()) if mf.exists() else {}
COLS = ["threads", "colour_changes", "stitches", "trims", "bare_pct", "edge_lost_pct", "edge_extra_pct", "colour_err", "colour_err_art", "wrong_pct_art", "ssim_art",
        "edge_scatter_mm", "edge_rough_pct", "edge_offset_mm", "spill_pct", "satin_pct", "short_stitch_pct", "tiny_blocks"]
for name in names:
    case = [c for c in common.cases() if c["name"] == name][0]
    out = S.score(case, side)
    m = out[0]
    res[name] = m
    mf.write_text(json.dumps(res, indent=1))
    ff = common.OUT / side / "frames.json"
    fr = json.loads(ff.read_text()) if ff.exists() else {}
    if out[1]:
        fr[name] = out[1]
        ff.write_text(json.dumps(fr, indent=1))
    b = base.get(name, {}).get("theirs", {})
    o = base.get(name, {}).get("ours", {})
    print("%s  [%s]" % (name, variant))
    print("   %-18s %10s %10s %10s" % ("", "Studio", "Digitizer", variant))
    for c in COLS:
        print("   %-18s %10s %10s %10s" % (c, o.get(c, "-"), b.get(c, "-"), m.get(c, "-")))
