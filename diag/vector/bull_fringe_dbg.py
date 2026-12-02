import sys; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from common import *
dg = load("engines/x-vector-fringemix")
rgb, alpha = dg.load_image(str(ROOT/"samples/bull_input.png"))
lo = ndi.minimum_filter(rgb, size=(3,3,1)).astype(np.int16); hi = ndi.maximum_filter(rgb, size=(3,3,1)).astype(np.int16)
flat = (hi-lo).max(axis=2) <= 18
pal = dg.detect_palette(rgb, flat)
d = np.stack([np.linalg.norm(rgb.astype(np.float32)-c.astype(np.float32),axis=2) for c in pal],axis=2)
lab = d.argmin(axis=2); sure = flat | (d.min(axis=2) < 30)
idx = ndi.distance_transform_edt(~sure, return_distances=False, return_indices=True); lab = lab[idx[0], idx[1]]
count = [(lab == k).sum() for k in range(len(pal))]
for k in range(len(pal)):
    m = lab == k
    nb = lab[ndi.binary_dilation(m, iterations=2) & ~m]
    vals, cnts = np.unique(nb, return_counts=True)
    print(k, tuple(int(v) for v in np.round(pal[k])), count[k], "neighbours:", {int(v): round(float(c)/cnts.sum(), 2) for v, c in zip(vals, cnts)})
lab2, pal2 = dg.merge_fringe_colours(lab, pal)
print([(tuple(int(v) for v in np.round(c)), int((lab2 == k).sum())) for k, c in enumerate(pal2)])
