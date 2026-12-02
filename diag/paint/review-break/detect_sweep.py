#!/usr/bin/env python3
"""Review-break: the detector (paint_measure of engines/paint) on every real logo file I can find that the
reviewers did not use, plus a few made copies of muuu. Measure only, no digitize(). Reads only.
Writes diag/paint/review-break/detect_sweep.json and prints one line per file."""
import importlib.util
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
ED = Path("/Users/macbookair/Downloads/Embroidery-Digitizer-Handoff/Embroidery-Digitizer")
spec = importlib.util.spec_from_file_location("digitize_paint", ROOT / "engines/paint/digitize.py")
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)

files = []
for d in ("showcase/ismail-logos/artwork", "showcase/ismail-logos/drive-download-20261026T145155Z-1-001", "samples",
          "output/app/projects/.library", "output/app/2026-12-01_135226/uploads"):
    files += sorted(x for x in (ED / d).glob("*") if x.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"))
files += sorted((ROOT / "samples").glob("*.*"))
files += sorted((ROOT / "diag/paint/review-break/inputs").glob("*.*"))
res = {}
for f in files:
    if f.is_dir():
        continue
    t0 = time.time()
    try:
        rgb, alpha = p.load_image(str(f))
        t1 = time.time()
        m = p.paint_measure(rgb, alpha)
        row = dict(size=list(rgb.shape[:2]), load_s=round(t1 - t0, 2), measure_s=round(time.time() - t1, 2),
                   **{k: (round(v, 4) if isinstance(v, float) else v) for k, v in m.items()})
    except BaseException as e:
        row = dict(error="%s: %s" % (type(e).__name__, e))
    res[str(f)] = row
    print("%-9s %s  %s" % ("PAINTED" if row.get("painted") else ("error" if "error" in row else "flat"),
                           {k: v for k, v in row.items() if k != "painted"}, str(f).replace(str(ED), "@ED").replace(str(ROOT) + "/", "")), flush=True)
(ROOT / "diag/paint/review-break/detect_sweep.json").write_text(json.dumps(res, indent=1))
