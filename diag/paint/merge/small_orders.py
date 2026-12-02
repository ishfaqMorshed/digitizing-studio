#!/usr/bin/env python3
"""Merge step 1: orders around the 'too small' limit of the painted path, beyond the reviewer's tiny_sizes.py list.

    python diag/paint/merge/small_orders.py engines/paint [case,case,...]

The 5 x 5 mm order must be refused with the engine's own message; an order that is accepted must come back as a
real stitch plan (not a handful of stitches) and must never end in a traceback. Output: diag/paint/merge/small/."""
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
import bench  # noqa: E402

M = dict(machine="Happy", placement="cap-front", fabric="pique")
CASES = {
    "muuu_5x5": ("samples/muuu_input.png", dict(width_mm=5, height_mm=5)),          # the classic: 5 typed for 5 inches
    "muuu_9x9": ("samples/muuu_input.png", dict(width_mm=9, height_mm=9)),          # just under the limit (about 39 mm2 of design)
    "muuu_10x10": ("samples/muuu_input.png", dict(width_mm=10, height_mm=10)),      # just over it (48.7 mm2)
    "muuu_12p7": ("samples/muuu_input.png", dict(width_mm=12.7, height_mm=12.7)),   # 12.7 typed for 12.7 cm
    "muuu_15x15": ("samples/muuu_input.png", dict(width_mm=15, height_mm=15)),
    "dog_w8": ("samples/muuu_dog.png", dict(width_mm=8)),                           # 58.8 mm2: accepted
    "dog_h10": ("samples/muuu_dog.png", dict(height_mm=10)),                        # 44.8 mm2: refused
    "title_w15": ("samples/muuu_title.png", dict(width_mm=15)),                     # 47.8 mm2: accepted
    "jpg_10x10": ("samples/muuu_onwhite.jpg", dict(width_mm=10, height_mm=10)),
}

engine = sys.argv[1]
eng = bench.load_module(((ROOT / engine) if "/" in engine else (ROOT / "engines" / engine)) / "digitize.py", "digitize")
out = HERE / "small" / Path(engine).name
out.mkdir(parents=True, exist_ok=True)
for name in (sys.argv[2].split(",") if len(sys.argv) > 2 else CASES):
    image, size = CASES[name]
    try:
        s = eng.digitize(str(ROOT / image), str(out / name), **size, **M)
        res = "ok: %sx%s mm, %s stitches, %s trims, %d threads, %d warnings" % (
            s["width_mm"], s["height_mm"], s["stitches"], s["trims"], len({c["hex"] for c in s["colours"]}), len(s["warnings"]))
    except SystemExit as e:
        res = "SystemExit: %s" % e
    except BaseException as e:  # noqa: BLE001
        res = "EXCEPTION %s: %s\n%s" % (type(e).__name__, e, traceback.format_exc()[-1200:])
    print("%-12s %s" % (name, res))
    sys.stdout.flush()
