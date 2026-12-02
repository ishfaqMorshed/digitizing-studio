import sys; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from common import *
dg = load()
for name, img in (("saints","samples/saints_input.png"),("bull","samples/bull_input.png"),("frog","samples/frog_input.webp")):
    rgb, alpha = dg.load_image(str(ROOT/img))
    print("==", name, rgb.shape, "alpha<0.5 frac %.3f" % (alpha<0.5).mean())
    lo = ndi.minimum_filter(rgb, size=(3,3,1)).astype(np.int16); hi = ndi.maximum_filter(rgb, size=(3,3,1)).astype(np.int16)
    flat = (hi-lo).max(axis=2) <= 18
    print(" flat frac %.3f" % flat.mean())
    pal = dg.detect_palette(rgb, flat)
    d = np.stack([np.linalg.norm(rgb.astype(np.float32)-c.astype(np.float32),axis=2) for c in pal],axis=2)
    lab = d.argmin(axis=2)
    sure = flat | (d.min(axis=2) < 30)
    print(" unsure frac %.4f" % (~sure).mean())
    for k,c in enumerate(pal):
        m = lab==k
        r = max(2, int(round(0.008*max(lab.shape))))
        core = ndi.binary_erosion(m, iterations=r).sum()
        print("  pal %d rgb %s count %d (%.2f%%) core/count %.3f" % (k, np.round(c).astype(int), m.sum(), 100*m.mean(), core/max(m.sum(),1)))
    lab2, pal2 = dg.separate_colours(rgb, alpha)
    print(" after separate_colours:", len(pal2))
    for k,c in enumerate(pal2):
        print("  ", k, np.round(c).astype(int), (lab2==k).sum())
