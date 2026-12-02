"""bshapes scratch: run Studio's stage 2 on a given SVG (here: Digitizer's shapes) with the case's own settings.
    .venv/bin/python diag/h2h/bshapes/studio_on_svg.py fqs      -> out/h2h/x-bshapes/studio_on_D/"""
import json
import sys
import time
from pathlib import Path
sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(ROOT / "h2h"))
sys.path.insert(0, str(ROOT))
import common
import bench
import digitize as eng

out = common.OUT / "x-bshapes" / "studio_on_D"
out.mkdir(parents=True, exist_ok=True)
for name in sys.argv[1:]:
    case = [c for c in common.cases() if c["name"] == name][0]
    args = dict(case["ours"])
    for k in ("width_mm", "height_mm"):
        if case.get(k):
            args[k] = case[k]
    t0 = time.time()
    eng.digitize(str(common.OUT / "x-bshapes" / (name + "_digitizer_shapes.svg")), str(out / name), **args)
    st = bench.dst_stats(out / (name + ".dst"))
    (out / (name + "_meta.json")).write_text(json.dumps(dict(seconds=round(time.time() - t0, 1), stats=st)))
    print("%-10s Studio stage 2 on Digitizer's shapes: %d stitches %d trims %d colour changes %.1fs" % (name, st["stitches"], st["trims"], st["colour_changes"], time.time() - t0))
