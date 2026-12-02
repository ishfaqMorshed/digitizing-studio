#!/usr/bin/env python3
"""Judge B: where does each engine stop giving a clean answer for orders that are too small?

    python diag/paint/judgeB/tiny_sizes.py <engine>

An order too small to stitch must end in SystemExit with a clear message, never in another exception.
"""
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
import bench  # noqa: E402

engine = sys.argv[1]
eng = bench.load_module(((ROOT / engine) if "/" in engine else (ROOT / "engines" / engine)) / "digitize.py", "digitize")
engine = Path(engine).name
out = HERE / "tiny" / engine
out.mkdir(parents=True, exist_ok=True)
for image, key, sizes in (("samples/muuu_input.png", "width_mm", (1.0, 2.0, 2.5, 3.0, 5.0, 8.0)),
                          ("samples/muuu_title.png", "width_mm", (2.0, 4.0, 8.0)),
                          ("samples/muuu_dog.png", "height_mm", (1.0, 2.0, 3.0, 5.0)),
                          ("samples/muuu_onwhite.jpg", "width_mm", (2.0, 4.0))):
    for v in sizes:
        name = "%s_%s" % (Path(image).stem, str(v).replace(".", "p"))
        try:
            s = eng.digitize(str(ROOT / image), str(out / name), machine="Happy", placement="cap-front", fabric="pique", **{key: v})
            res = "ok: %sx%s mm, %s stitches, %s trims, %d passes" % (s["width_mm"], s["height_mm"], s["stitches"], s["trims"], len(s["colours"]))
        except SystemExit as e:
            res = "SystemExit: %s" % e
        except BaseException as e:  # noqa: BLE001
            tb = traceback.extract_tb(sys.exc_info()[2])
            where = [(Path(f.filename).parent.name, f.lineno, f.name) for f in tb if "engines" in f.filename][-1]
            res = "EXCEPTION %s: %s  (at %s line %d in %s)" % (type(e).__name__, str(e).strip().splitlines()[-1][:110], where[0], where[1], where[2])
        print("%-16s %-22s %s=%-4s %s" % (engine, Path(image).name, key, v, res))
        sys.stdout.flush()
