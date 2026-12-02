"""Stage 1 of the paint path on its own: palette, shares, and pictures of the colour map."""
import sys, time
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "engines" / "paint-lettering"))
import digitize as eng

img = sys.argv[1] if len(sys.argv) > 1 else "samples/muuu_input.png"
w = float(sys.argv[2]) if len(sys.argv) > 2 else 127
h = float(sys.argv[3]) if len(sys.argv) > 3 else 127
tag = sys.argv[4] if len(sys.argv) > 4 else "muuu"
t = time.time()
lab, pal = eng.paint_separate(str(ROOT / img), w, h or None)
print("stage 1: %.1f s, map %s" % (time.time() - t, lab.shape))
design = lab != eng.BG
for k, c in enumerate(pal):
    m = lab == k
    n = ndi.label(m)[1]
    print("%2d  #%02x%02x%02x  %5.1f %%  %4d shapes  lum %3.0f" % ((k,) + tuple(int(v) for v in c) + (100 * m.sum() / design.sum(), n, eng.luminance(c))))
cols = np.array([(221, 221, 221)] + [tuple(int(v) for v in c) for c in pal], np.uint8)
vis = cols[lab + 1]
Image.fromarray(vis).save(OUT / ("stage1_%s.png" % tag))
H, W = lab.shape
Image.fromarray(vis[: int(0.36 * H)]).save(OUT / ("stage1_%s_title.png" % tag))
Image.fromarray(vis[int(0.05 * H): int(0.36 * H), : int(0.55 * W)]).resize((int(0.55 * W) * 2, (int(0.36 * H) - int(0.05 * H)) * 2), Image.NEAREST).save(OUT / ("stage1_%s_title_left.png" % tag))
