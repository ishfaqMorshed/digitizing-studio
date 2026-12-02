"""Detector measurements on every test input: flat share and palette fit inside the design."""
import sys, time
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "engines" / "satin"))
import digitize as D

files = ["samples/saints_input.png", "samples/bull_input.png", "samples/frog_input.webp",
         "diag/scorer/holdout_inputs/saints_half.png", "diag/scorer/holdout_inputs/saints_jpg75.jpg",
         "diag/scorer/holdout_inputs/saints_rot90.png",
         "samples/muuu_input.png", "samples/muuu_dog.png", "samples/muuu_title.png", "samples/muuu_onwhite.jpg"]
for f in files:
    t0 = time.time()
    rgb, alpha = D.load_image(str(ROOT / f))
    lo = ndi.minimum_filter(rgb, size=(3, 3, 1)).astype(np.int16)
    hi = ndi.maximum_filter(rgb, size=(3, 3, 1)).astype(np.int16)
    flat = (hi - lo).max(axis=2) <= 18
    pal = D.detect_palette(rgb, flat)
    lab, pal2 = D.separate_colours(rgb, alpha)
    design = lab != D.BG
    d = np.stack([np.linalg.norm(rgb.astype(np.float32) - c.astype(np.float32), axis=2) for c in pal], axis=2).min(axis=2)
    semi = ((alpha > 0.02) & (alpha < 0.98)).sum() / max(1, (alpha > 0.02).sum())
    print("%-46s %5dx%-5d flat %.3f  fit30 %.3f  pal %2d -> %2d  semi %.3f  %.1fs" % (
        f, rgb.shape[1], rgb.shape[0], flat[design].mean(), (d[design] < 30).mean(), len(pal), len(pal2), semi, time.time() - t0))
