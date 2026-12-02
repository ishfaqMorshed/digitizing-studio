"""Run paint_detect of my engine on every test input (and degraded copies of the flat logos)."""
import sys, time, io
from pathlib import Path
import numpy as np
from PIL import Image
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "engines" / "paint-lettering"))
import digitize as eng

files = ["samples/saints_input.png", "samples/bull_input.png", "samples/frog_input.webp",
         "diag/scorer/holdout_inputs/saints_half.png", "diag/scorer/holdout_inputs/saints_jpg75.jpg",
         "diag/scorer/holdout_inputs/saints_rot90.png",
         "samples/muuu_input.png", "samples/muuu_dog.png", "samples/muuu_title.png", "samples/muuu_onwhite.jpg"]
for f in files:
    t = time.time()
    rgb, alpha = eng.load_image(str(ROOT / f))
    print("%-48s %s  flat %.3f  near %.3f   %.1fs" % ((f,) + eng.paint_detect(rgb, alpha) + (time.time() - t,)))
# degraded copies of the flat logos: small, blurred, JPEG at low quality
tmp = Path(__file__).resolve().parent / "tmp_degraded"
tmp.mkdir(exist_ok=True)
for f in files[:3]:
    im = Image.open(ROOT / f).convert("RGBA")
    white = Image.new("RGBA", im.size, "white"); white.alpha_composite(im)
    for name, make in [("quarter", lambda: im.resize((im.width // 4, im.height // 4), Image.LANCZOS)),
                       ("third_jpg40", lambda: white.convert("RGB").resize((im.width // 3, im.height // 3), Image.LANCZOS)),
                       ("jpg30", lambda: white.convert("RGB"))]:
        v = make()
        p = tmp / ("%s_%s.%s" % (Path(f).stem, name, "jpg" if "jpg" in name else "png"))
        if "jpg" in name:
            v.save(p, quality=40 if "40" in name else 30)
        else:
            v.save(p)
        rgb, alpha = eng.load_image(str(p))
        print("%-48s %s  flat %.3f  near %.3f" % ((p.name,) + eng.paint_detect(rgb, alpha)))
