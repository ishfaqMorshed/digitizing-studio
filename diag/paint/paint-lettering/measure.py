"""Detector measurements on every test input: flat share, near-palette share, alpha stats."""
import sys, time
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "engines" / "satin"))
import digitize as eng

files = ["samples/saints_input.png", "samples/bull_input.png", "samples/frog_input.webp",
         "diag/scorer/holdout_inputs/saints_half.png", "diag/scorer/holdout_inputs/saints_jpg75.jpg",
         "samples/muuu_input.png", "samples/muuu_dog.png", "samples/muuu_title.png", "samples/muuu_onwhite.jpg"]
for f in files:
    t = time.time()
    rgb, alpha = eng.load_image(str(ROOT / f))
    lo = ndi.minimum_filter(rgb, size=(3, 3, 1)).astype(np.int16)
    hi = ndi.maximum_filter(rgb, size=(3, 3, 1)).astype(np.int16)
    flat = (hi - lo).max(axis=2) <= 18
    pal = eng.detect_palette(rgb, flat)
    d = np.stack([np.linalg.norm(rgb.astype(np.float32) - c.astype(np.float32), axis=2) for c in pal], axis=2)
    lab = d.argmin(axis=2)
    near = d.min(axis=2) < 30
    # design = what separate_colours would keep
    lab2, pal2 = eng.separate_colours(rgb, alpha)
    design = lab2 != eng.BG
    a = np.asarray(Image.open(ROOT / f).convert("RGBA"))[..., 3]
    semi = ((a > 0) & (a < 255)).sum() / max(1, (a > 0).sum())
    print("%-48s size %s  design %.2f  flat %.3f  near30 %.3f  pal %d->%d  semi-alpha %.3f  %.1fs" % (
        f, rgb.shape[:2], design.mean(), flat[design].mean(), near[design].mean(), len(pal), len(pal2), semi, time.time() - t))
