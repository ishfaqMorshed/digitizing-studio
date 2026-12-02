import sys, os; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from common import *
dg = load()
V = ROOT/"diag/vector/variants"
for f in ["../../../samples/saints_input.png", "saints_half.png", "saints_jpg85.jpg", "saints_jpg95.jpg", "saints_quarter.png", "saints_half_jpg75.jpg"]:
    rgb, alpha = dg.load_image(str(V/f))
    lo = ndi.minimum_filter(rgb, size=(3,3,1)).astype(np.int16); hi = ndi.maximum_filter(rgb, size=(3,3,1)).astype(np.int16)
    flat = (hi-lo).max(axis=2) <= 18
    print("==", os.path.basename(f), rgb.shape, "flat %.3f" % flat.mean())
    # replicate detect_palette with tracing
    px = rgb[flat].astype(np.int64)
    key = (px[:,0]>>4)*256 + (px[:,1]>>4)*16 + (px[:,2]>>4)
    uniq, inv, cnt = np.unique(key, return_inverse=True, return_counts=True)
    cents = np.stack([np.bincount(inv, weights=px[:,i]) for i in range(3)], axis=1)/cnt[:,None]
    min_count = max(40, int(1e-4*rgb.shape[0]*rgb.shape[1]))
    pal = []
    for i in np.argsort(-cnt):
        if cnt[i] < min_count: break
        c = cents[i]
        for p in pal:
            dd = np.linalg.norm(p[0]-c)
            if dd < 30:
                if c[0] > 200 and 120 < c[1] < 215 and c[2] < 80:
                    print("    bin %s n=%d merged into %s (dist %.1f)" % (np.round(c).astype(int), cnt[i], np.round(p[0]).astype(int), dd))
                p[0] = (p[0]*p[1] + c*cnt[i])/(p[1]+cnt[i]); p[1] += cnt[i]; break
        else:
            pal.append([c, cnt[i]])
            print("    NEW palette entry %s n=%d" % (np.round(c).astype(int), cnt[i]))
    pal2 = dg.detect_palette(rgb, flat)
    print("  detect_palette ->", [tuple(int(v) for v in np.round(c)) for c in pal2])
    lab2, pal3 = dg.separate_colours(rgb, alpha)
    print("  separate_colours ->", [(tuple(int(v) for v in np.round(c)), int((lab2==k).sum())) for k, c in enumerate(pal3)])
