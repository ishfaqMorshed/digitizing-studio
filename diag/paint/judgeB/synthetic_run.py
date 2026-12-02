#!/usr/bin/env python3
"""Judge B: synthetic flat artwork with fine texture through one engine (which path, how many threads, trims)."""
import sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
import bench  # noqa: E402
engine = sys.argv[1]
eng = bench.load_module(ROOT / "engines" / engine / "digitize.py", "digitize")
out = HERE / "synthetic" / engine
out.mkdir(parents=True, exist_ok=True)
for f in ("synthetic__lineart_hatch.png", "synthetic__small_text.png", "synthetic__halftone.png"):
    name = Path(f).stem.replace("synthetic__", "")
    try:
        s = eng.digitize(str(HERE / "degraded" / f), str(out / name), width_mm=80, machine="Tajima", placement="left-chest")
        mode = "PAINT" if any("omplex artwork" in n or "Painted artwork" in n for n in s["notes"]) else "flat "
        print("%-16s %-14s %s %sx%s mm  stitches %s  trims %s  colour changes %s  threads %d %s" % (
            engine, name, mode, s["width_mm"], s["height_mm"], s["stitches"], s["trims"], s["colour_changes"],
            len({c["hex"] for c in s["colours"]}), sorted({c["hex"] for c in s["colours"]})))
    except SystemExit as e:
        print("%-16s %-14s SystemExit: %s" % (engine, name, e))
    except BaseException as e:  # noqa: BLE001
        print("%-16s %-14s EXCEPTION %s: %s" % (engine, name, type(e).__name__, str(e)[:160]))
