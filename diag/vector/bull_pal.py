import sys; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from common import *
dg = load()
rgb, alpha = dg.load_image(str(ROOT/"samples/bull_input.png"))
lo = ndi.minimum_filter(rgb, size=(3,3,1)).astype(np.int16); hi = ndi.maximum_filter(rgb, size=(3,3,1)).astype(np.int16)
flat = (hi-lo).max(axis=2) <= 18
res = {}
for md in (30, 20):
    pal = dg.detect_palette(rgb, flat, merge_dist=md)
    d = np.stack([np.linalg.norm(rgb.astype(np.float32)-c.astype(np.float32),axis=2) for c in pal],axis=2)
    lab = d.argmin(axis=2); sure = flat | (d.min(axis=2) < 30)
    idx = ndi.distance_transform_edt(~sure, return_distances=False, return_indices=True)
    lab = lab[idx[0], idx[1]]
    print("merge_dist", md, "-> palette of", len(pal), "| unsure %.2f%%" % (100*(~sure).mean()))
    r = max(2, int(round(0.008*max(lab.shape))))
    count = [(lab == k).sum() for k in range(len(pal))]
    for k, c in enumerate(pal):
        core = ndi.binary_erosion(lab == k, iterations=r).sum()
        print("    %d %-16s n=%7d core/count %.3f" % (k, tuple(int(v) for v in np.round(c)), count[k], core/max(count[k],1)))
    lab2, pal2 = dg.merge_fringe_colours(lab, pal)
    print("   after merge_fringe:", [(tuple(int(v) for v in np.round(c)), int((lab2==k).sum())) for k, c in enumerate(pal2)])
    # canonical: 0 white,1 red,2 black by nearest
    canon = np.array([int(np.argmin([np.linalg.norm(c-np.array(t)) for t in ((255,255,255),(249,8,9),(7,3,5))])) for c in pal2])
    res[md] = canon[lab2]
a, b = res[30], res[20]
diff = a != b
print("label maps differ on %d px (%.2f%% of image)" % (diff.sum(), 100*diff.mean()))
names = ["white", "red", "black"]
for i in range(3):
    for j in range(3):
        if i != j and ((a == i) & (b == j)).sum():
            print("   %s -> %s : %d px" % (names[i], names[j], ((a == i) & (b == j)).sum()))
pic = rgb.copy(); pic[diff] = (0, 255, 255)
Image.fromarray(np.hstack([rgb, np.array([(255,255,255),(249,8,9),(7,3,5)], np.uint8)[a], np.array([(255,255,255),(249,8,9),(7,3,5)], np.uint8)[b], pic])).save(ROOT/"diag/vector/bull_pal_30_20.png")
