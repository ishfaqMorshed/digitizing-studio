"""merge_fringe_colours: does a thin-only colour survive?  Recolour the frog's purple 'ATM' lettering to other inks and
see whether separate_colours still reports it as its own colour."""
import sys; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from common import *
dg = load(sys.argv[1] if len(sys.argv) > 1 else "engines/baseline")
im = np.asarray(Image.open(ROOT/"samples/frog_input.webp").convert("RGB")).astype(np.float32)
white, purple = np.array([254, 254, 254.]), np.array([91, 16, 117.])
ab = purple - white
t = np.clip(((im - white) @ ab) / (ab @ ab), 0, 1)
dist = np.linalg.norm(im - (white + t[..., None]*ab), axis=2)
sel = (dist < 45) & (t > 0.08)
# restrict to the pennant area so nothing else is touched
ys, xs = np.nonzero(sel & (t > 0.8)); box = (ys.min()-12, ys.max()+12, xs.min()-12, xs.max()+12)
region = np.zeros(sel.shape, bool); region[box[0]:box[1], box[2]:box[3]] = True
sel &= region
print("lettering pixels recoloured: %d (solid purple %d)" % (sel.sum(), (sel & (t > 0.8)).sum()))
for name, ink in (("purple (original)", (91, 16, 117)), ("navy", (20, 30, 90)), ("dark green", (10, 70, 30)), ("dark red", (120, 10, 15)), ("royal blue", (30, 70, 200)), ("dark grey", (70, 70, 70))):
    out = im.copy(); out[sel] = (white + t[sel][:, None]*(np.array(ink, float) - white))
    p = ROOT/"diag/vector/variants/_frog_ink.png"; Image.fromarray(out.astype(np.uint8)).save(p)
    rgb, alpha = dg.load_image(str(p))
    lo = ndi.minimum_filter(rgb, size=(3, 3, 1)).astype(np.int16); hi = ndi.maximum_filter(rgb, size=(3, 3, 1)).astype(np.int16)
    pal_raw = dg.detect_palette(rgb, (hi - lo).max(axis=2) <= 18)
    lab, pal = dg.separate_colours(rgb, alpha)
    found_raw = min(np.linalg.norm(pal_raw - np.array(ink, float), axis=1))
    k = int(np.argmin(np.linalg.norm(pal - np.array(ink, float), axis=1))); d = float(np.linalg.norm(pal[k] - np.array(ink, float)))
    dblack = float(np.linalg.norm(np.array(ink, float) - np.array([1, 1, 1.])))
    print("  lettering ink %-18s RGB distance to black %5.1f | in detect_palette: %s | after merge_fringe_colours: %s  (%d colours)" % (
        name, dblack, "yes" if found_raw < 25 else "NO", ("kept as its own thread, %d px" % (lab == k).sum()) if d < 25 else "MERGED AWAY into %s" % (tuple(int(v) for v in np.round(pal[k])),), len(pal)))
import os; os.remove(ROOT/"diag/vector/variants/_frog_ink.png")
