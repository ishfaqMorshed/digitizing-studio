"""Try letter_satin on the free-standing letters of the title: which ones does it cover, how do they look?"""
import sys, time
from pathlib import Path
import numpy as np, cv2
from PIL import Image
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "engines" / "paint-lettering"))
import digitize as eng
PPM = eng.PPM
lab, pal, size = eng.read_svg(ROOT / "out/paint/paint-lettering/muuu_127_vector.svg", 127, 127, set())
lab = eng.clean_tails(lab, len(pal), pal)
print(lab.shape, size, [("#%02x%02x%02x" % tuple(c)) for c in pal])
lums = [eng.luminance(c) for c in pal]
K = int(np.argmin(lums))
fab = dict(eng.FABRICS["cap"]); fab["pull"] *= eng.PULL_CAP_SCALE; fab["bold"] = 0.0
H = int(0.36 * lab.shape[0])
canvas = np.full((H, lab.shape[1], 3), 221, np.uint8)
rows = []
for ci in range(len(pal)):
    if lums[ci] < lums[K] + 40:
        continue
    cc, n = ndi.label(lab == ci, structure=np.ones((3, 3)))
    for k, sl in enumerate(ndi.find_objects(cc), 1):
        if sl[0].stop > H - 40:
            continue
        sl = eng.padded(sl, lab.shape)
        m = cc[sl] == k
        area = m.sum() / PPM ** 2
        if area < 3:
            continue
        rim = ndi.binary_dilation(m, iterations=int(0.3 * PPM)) & ~m
        share = float((lab[sl][rim] == K).mean())
        c = eng.measure(m)
        t = time.time()
        off = (sl[0].start, sl[1].start)
        blocks = None
        if share >= 0.6:
            eng.LETTER_LOG = []
            blocks = eng.letter_satin(m, fab, off, fab["spacing"])
            log = eng.LETTER_LOG[-1] if eng.LETTER_LOG else {}
        rows.append((ci, round(area, 1), round(share, 2), round(c["med"], 2), round(c["p90"], 2), blocks is not None,
                     round(log.get("miss", -1), 3) if share >= 0.6 else None, round(log.get("spill", -1), 3) if share >= 0.6 else None, round(time.time() - t, 1)))
        col = tuple(int(v) for v in pal[ci])
        if blocks:
            for b in blocks:
                cv2.polylines(canvas, [np.round(np.array(b) * PPM).astype(np.int32)], False, col, 1, cv2.LINE_AA)
        else:
            ys, xs = np.nonzero(m)
            canvas[ys + off[0], xs + off[1]] = (np.array(col) * 0.5 + 110).astype(np.uint8)
for r in rows:
    print("colour %2d area %6.1f mm2  dark rim %.2f  stroke med %.2f p90 %.2f  satin %s  miss %s spill %s  %.1fs" % r)
Image.fromarray(canvas).save(OUT / "letters_satin.png")
