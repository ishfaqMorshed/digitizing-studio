"""How far is the stitched silver edge from the drawn silver edge, along the letter|ground boundary?
Signed: + = letter fatter than drawn. Split by the angle between the edge and the letter's rows (0 deg).
Independent of the engine (bench simulation only)."""
import sys, json, numpy as np, cv2
from pathlib import Path
from scipy import ndimage as ndi
sys.path.insert(0, "diag/spike")
_a = sys.argv[1:]; sys.argv = sys.argv[:1]
import letters_score as ls
P = ls.P
lab = ls.lab
sil = ls.letter_mask
blk = lab == ls.BLK
edge = sil & (ndi.binary_dilation(blk, structure=np.ones((3, 3))))          # letter pixels touching black
gy, gx = np.gradient(ndi.gaussian_filter(sil.astype(float), 0.25 * P))
ang = np.degrees(np.arctan2(np.abs(gx), np.abs(gy)))                          # 0 = horizontal edge (parallel to rows), 90 = vertical edge
for o in _a:
    data = json.loads((Path(o) / "saints_stitches.json").read_text())
    shift = np.array([lab.shape[1] / P / 2 - data["centre"][0], lab.shape[0] / P / 2 - data["centre"][1]])
    top = ls.bench.simulate(lab.shape, data["colours"], shift, ls.pal, P)
    s = top == ls.SIL
    d_out = ndi.distance_transform_edt(s) / P            # inside stitched silver: distance to its edge
    d_in = ndi.distance_transform_edt(~s) / P
    signed = np.where(s, d_out, -d_in)[edge]             # at the drawn edge pixel: + if stitched silver extends beyond
    a = ang[edge]
    print("\n== %s  (letter|ground edge, %d mm)" % (o, edge.sum() / P))
    for name, m in (("all", np.ones(len(a), bool)), ("edges along the rows (<25 deg)", a < 25), ("diagonal (25-65)", (a >= 25) & (a < 65)), ("across the rows (>65 deg)", a >= 65)):
        v = signed[m]
        print("   %-32s share %4.0f%%  median %+.2f mm  p10 %+.2f  p90 %+.2f  |dev| over 0.3 mm: %4.1f%%  roughness (p90-p10) %.2f mm" % (
            name, 100 * m.mean(), np.median(v), *np.percentile(v, [10, 90]), 100 * (np.abs(v) > 0.3).mean(), np.percentile(v, 90) - np.percentile(v, 10)))
