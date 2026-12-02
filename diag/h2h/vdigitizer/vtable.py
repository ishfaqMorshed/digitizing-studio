"""Print my metrics side by side:  python3 vtable.py side1,side2,... [--cases a,b] [--cols c1,c2]"""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent.parent.parent
M = json.loads((ROOT / "out/h2h/x-vdigitizer/metrics.json").read_text())
args = [a for a in sys.argv[1:] if not a.startswith("--")]
opt = dict(a[2:].split("=") for a in sys.argv[1:] if a.startswith("--"))
sides = args[0].split(",")
cols = opt.get("cols", "threads,stitches,trims,bare_pct,edge_lost_pct,edge_extra_pct,short_stitch_pct,short_n,edge_wobble_mm,edge_scatter_mm,edge_offset_mm,colour_err,colour_err_art,ssim_art,tiny_blocks,longest_stitch_mm").split(",")
cases = opt.get("cases", "").split(",") if opt.get("cases") else list(M)
print("%-12s %-11s" % ("design", "side") + "".join("%-9s" % c[:8] for c in cols))
for name in cases:
    for s in sides:
        m = M.get(name, {}).get(s)
        if not m:
            continue
        print("%-12s %-11s" % (name, s) + "".join("%-9s" % ("-" if m.get(c) is None else m.get(c)) for c in cols))
