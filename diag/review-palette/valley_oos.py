"""Reviewer: every valley-test decision detect_palette takes on images the author did not use for tuning
(57 degraded copies of the three real sources, and the reviewer's synthetic designs). Lists the ratios nearest
to the VALLEY_RATIO limit on both sides."""
import sys, glob
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]; HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT/"diag/p1b"))
from p1b_common import load, flat_mask
dg = load("engines/p1b-palette")
orig = dg._valley_ratio; log = []
def spy(px, a, b):
    r = orig(px, a, b); log.append((r, tuple(int(round(v)) for v in a), tuple(int(round(v)) for v in b))); return r
dg._valley_ratio = spy
files = sorted(glob.glob(str(HERE/"real/*"))) + sorted(glob.glob(str(HERE/"synth/*.png"))) + sorted(glob.glob(str(HERE/"synth/*.jpg")))
allrows = []
for f in files:
    log.clear(); rgb, alpha = dg.load_image(f); dg.detect_palette(rgb, flat_mask(rgb))
    allrows += [(r, a, b, Path(f).name) for r, a, b in log]
split = sorted([x for x in allrows if x[0] < dg.VALLEY_RATIO], key=lambda x: -x[0]); merged = sorted([x for x in allrows if x[0] >= dg.VALLEY_RATIO], key=lambda x: x[0])
print("%d files, %d valley tests: %d split (ratio < %.2f), %d merged" % (len(files), len(allrows), len(split), dg.VALLEY_RATIO, len(merged)))
print("splits nearest the limit:"); [print("   %.3f  %s | %s  %s" % x) for x in split[:12]]
print("merges nearest the limit:"); [print("   %.3f  %s | %s  %s" % x) for x in merged[:12]]
band = [x for x in allrows if 0.05 <= x[0] < 0.30]
print("decisions with ratio between 0.05 and 0.30: %d" % len(band))
