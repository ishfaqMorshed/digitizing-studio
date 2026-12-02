#!/usr/bin/env python3
"""vdigitizer hybrid (b), step 1: Studio's colours and shapes as a flat picture.

    PYTHONDONTWRITEBYTECODE=1 nice -n 10 .venv/bin/python diag/h2h/vdigitizer/hyb_b_prep.py tiger,frog,...

Studio's own vector master (out/h2h/ours/<case>_vector.svg, written by its stage 1) is read with Studio's own read_svg at
the ordered size: that is the label map its stitch stage works from (16 px per mm). It is saved as a flat RGBA PNG
(transparent where Studio has no thread) plus the palette, in out/h2h/x-vdigitizer/d_on_s_in/."""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(ROOT / "h2h"))
sys.path.insert(0, str(ROOT))
import common  # noqa: E402
import bench  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

eng = bench.load_module(ROOT / "digitize.py", "digitize")
out = common.OUT / "x-vdigitizer" / "d_on_s_in"
out.mkdir(parents=True, exist_ok=True)
for name in sys.argv[1].split(","):
    case = common.cases(name)[0]
    lab, pal, (w, h) = eng.read_svg(common.OUT / "ours" / (name + "_vector.svg"), case.get("width_mm"), case.get("height_mm"), set())
    used = [i for i in range(len(pal)) if (lab == i).any()]
    rgba = np.zeros(lab.shape + (4,), np.uint8)
    rgba[..., :3] = 255
    for i in used:
        rgba[lab == i, :3] = pal[i]
        rgba[lab == i, 3] = 255
    Image.fromarray(rgba, "RGBA").save(out / (name + ".png"))
    (out / (name + ".json")).write_text(json.dumps(dict(ppm=eng.PPM, size_mm=[w, h], palette=[list(map(int, pal[i])) for i in used],
                                                        area_mm2=[round(float((lab == i).sum()) / eng.PPM ** 2, 1) for i in used])))
    print("%-10s %d x %d px at %d px/mm, design %.1f x %.1f mm, %d colours %s" % (name, lab.shape[1], lab.shape[0], eng.PPM, w, h, len(used),
          ["#%02x%02x%02x" % tuple(pal[i]) for i in used]), flush=True)
