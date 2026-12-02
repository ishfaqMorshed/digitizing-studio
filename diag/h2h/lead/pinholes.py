import sys, json
sys.path.insert(0, 'h2h')
import numpy as np, cv2
from PIL import Image
import common, score as S
from scipy import ndimage as ndi
case_name, side = sys.argv[1], sys.argv[2]
case = common.cases(case_name)[0]
rgb, ink, foot, fabric = S.target(case)
fr = json.load(open('out/h2h/frames/%s.json' % case_name))
seq = [c for c in json.load(open('out/h2h/%s/%s_stitches.json' % (side, case_name)))["colours"] if c["blocks"]]
sc, sh = fr["sides"][side]["scale"], np.array(fr["sides"][side]["shift"])
top = S.paint(ink.shape, seq, sc, sh)
cover = top >= 0
lab, n = ndi.label(~cover)
size = np.bincount(lab.ravel())
small = size < int(0.5 * S.PPM ** 2)
small[0] = False
small[np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))] = False
holes = small[lab]
print(case_name, side, "pinholes:", int(small.sum()), "area mm2: %.2f" % (holes.sum() / S.PPM ** 2), "median size mm2: %.3f" % (np.median(size[small]) / S.PPM ** 2 if small.any() else 0))
# which colour surrounds each hole
ring = cv2.dilate(holes.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool) & cover
names = {}
for i, c in enumerate(seq):
    names[i] = "%s %s" % (c["rgb"], c.get("name", ""))
vals, counts = np.unique(top[ring], return_counts=True)
for v, cnt in sorted(zip(vals, counts), key=lambda t: -t[1])[:6]:
    print("   around holes: pass %d %s  %d px" % (v, names[v], cnt))
th = np.array([c["rgb"] for c in seq], np.uint8)
sim = np.empty(rgb.shape, np.uint8); sim[:] = fabric
sim[cover] = th[top[cover]]
sim[holes] = (0, 255, 255)
Image.fromarray(sim).resize((sim.shape[1] * 2, sim.shape[0] * 2), Image.NEAREST).save('diag/h2h/lead/pinholes_%s_%s.png' % (case_name, side))
