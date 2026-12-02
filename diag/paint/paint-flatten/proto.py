"""Stage-1 prototype check: flatten the artwork, score the FLAT label map against the benchmark target
(an upper bound for what stage 2 can reach) and save pictures.   python proto.py [case] [tag]"""
import json, sys, time
from pathlib import Path
import cv2, numpy as np
from PIL import Image
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import bench, paint_bench as pb
eng = bench.load_module(ROOT / "engines/paint-flatten/digitize.py", "digitize")
name = sys.argv[1] if len(sys.argv) > 1 else "muuu_127"
tag = sys.argv[2] if len(sys.argv) > 2 else "proto"
case = [c for c in json.loads((ROOT / "bench_ref/cases_paint.json").read_text()) if c["name"] == name][0]
eng.PAINT_LOG = {}
for kv in sys.argv[3:]:
    k, v = kv.split("=")
    setattr(eng, k, type(getattr(eng, k))(float(v)))
t0 = time.time()
info = {}
out, pal = eng.flatten_painting(str(ROOT / case["image"]), case["args"].get("width_mm"), case["args"].get("height_mm"), info)
secs = time.time() - t0
print("   bbox before/after line work:", eng.PAINT_LOG.get("box_before"), eng.PAINT_LOG.get("box_after"), "canvas", out.shape)
L = eng.PAINT_LOG
rgb, design = pb.target(case)
pad = int(pb.PAD * pb.PPM)
H, W = out.shape
sim = np.empty(rgb.shape, np.uint8); sim[:] = pb.FABRIC
h2, w2 = min(H, rgb.shape[0] - pad), min(W, rgb.shape[1] - pad)
cols = np.vstack([pal, [pb.FABRIC]]).astype(np.uint8)
sim[pad:pad + h2, pad:pad + w2] = cols[out[:h2, :w2]]
cover = np.zeros(design.shape, bool); cover[pad:pad + h2, pad:pad + w2] = out[:h2, :w2] >= 0
s = pb.VIEW * pb.PPM
dE = np.linalg.norm(pb.to_lab(cv2.GaussianBlur(rgb, (0, 0), s)) - pb.to_lab(cv2.GaussianBlur(sim, (0, 0), s)), axis=2)
cen = pb.art_colours(case, rgb, design)
sharp = pb.to_lab(cv2.GaussianBlur(rgb, (0, 0), 0.15 * pb.PPM))
lab_of = np.argmin(((sharp[design][:, None, :] - cen[None]) ** 2).sum(axis=2), axis=1)
share = np.bincount(lab_of, minlength=len(cen)) / len(lab_of)
err = np.array([dE[design][lab_of == k].mean() if (lab_of == k).any() else 0 for k in range(len(cen))])
chroma = np.hypot(cen[:, 1], cen[:, 2])
main = share >= 0.02; acc = (share >= 0.0015) & (share < 0.02) & (chroma >= 20)
acc_px = np.isin(lab_of, np.nonzero(acc)[0])
from skimage.measure import label as cc_label
comp = cc_label(out, background=-1, connectivity=1)
area = np.bincount(comp.ravel())[1:] / 256.0
klab = np.array([out[comp == 0].min()] * 0)
print("%s: %.1fs threads %d tones %d regions %d shapes %d | flat-map colour_err %.2f wrong %.1f%% main_lost %d accent_kept %.1f%% bare %.2f%%"
      % (name, secs, info["threads"], info["tones"], info["regions"], info["shapes"], dE[design].mean(), 100 * (dE[design] > 20).mean(),
         int((main & (err > 25)).sum()), 100 * (dE[design][acc_px] <= 25).mean(), 100 * (design & ~cover).sum() / design.sum()))
print("   shapes <1mm2 %d, 1-4 %d, 4-20 %d, >20 %d" % ((area < 1).sum(), ((area >= 1) & (area < 4)).sum(), ((area >= 4) & (area < 20)).sum(), (area >= 20).sum()))
objs = ndi.find_objects(comp)
per = {}
for i, sl in enumerate(objs, 1):
    k = int(out[sl][comp[sl] == i][0]); per.setdefault(k, []).append(area[i - 1])
for k in sorted(per, key=lambda k: -sum(per[k])):
    print("   thread %2d #%02x%02x%02x  %6.0f mm2 (%4.1f%%)  shapes %3d  under 4mm2: %3d" % ((k,) + tuple(int(v) for v in pal[k]) + (sum(per[k]), 100 * sum(per[k]) / area.sum(), len(per[k]), sum(1 for a in per[k] if a < 4))))
d = ROOT / "diag/paint/paint-flatten"
Image.fromarray(sim).save(d / ("%s_%s_flat.png" % (name, tag)))
big = np.hstack([rgb, sim])
Image.fromarray(big).resize((big.shape[1] // 2, big.shape[0] // 2), Image.LANCZOS).save(d / ("%s_%s_pair.png" % (name, tag)))
for cname, (fx0, fy0, fx1, fy1) in case.get("crops", {}).items():
    ys, xs = np.nonzero(design)
    bx0, by0, bx1, by1 = xs.min(), ys.min(), xs.max(), ys.max()
    bb = (int(bx0 + fx0 * (bx1 - bx0)), int(by0 + fy0 * (by1 - by0)), int(bx0 + fx1 * (bx1 - bx0)), int(by0 + fy1 * (by1 - by0)))
    a, b = rgb[bb[1]:bb[3], bb[0]:bb[2]], sim[bb[1]:bb[3], bb[0]:bb[2]]
    Image.fromarray(np.vstack([a, b])).save(d / ("%s_%s__%s.png" % (name, tag, cname)))
