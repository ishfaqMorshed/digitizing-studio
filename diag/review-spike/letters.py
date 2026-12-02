"""Reviewer's own lettering check (no author code): per drawn silver letter, how many silver blocks
stitch it, the share of its silver thread within 15 degrees of one direction, the edge offset
between drawn and stitched silver along the letter|black boundary, and what draws that edge."""
import sys
from pathlib import Path
import numpy as np, cv2
from scipy import ndimage as ndi
sys.path.insert(0, str(Path(__file__).parent))
import rv

def main(run, case="saints"):
    d = rv.load(run, case)
    lab, pal, seq, shift, ppm, top = d["lab"], d["pal"], d["seq"], d["shift"], d["ppm"], d["top"]
    si = min(range(len(pal)), key=lambda i: sum((a - b) ** 2 for a, b in zip(pal[i], (206, 206, 206))))
    bi = min(range(len(pal)), key=lambda i: sum(pal[i]))
    L, n = ndi.label(lab == si, structure=np.ones((3, 3)))
    sizes = ndi.sum(lab == si, L, range(1, n + 1)) / ppm ** 2
    letters = [k + 1 for k in range(n) if sizes[k] >= 15]
    print("== %s: %d drawn silver shapes of 15 mm2 or more" % (run, len(letters)))
    silver_passes = [c for c in seq if tuple(c["rgb"]) == tuple(pal[si])]
    blocks = [np.array(b) + shift for c in silver_passes for b in c["blocks"]]
    print("   silver passes: %s" % ", ".join("%d blocks" % len(c["blocks"]) for c in silver_passes))
    coh, nblk = [], []
    for k in letters:
        m = L == k
        mm = ndi.binary_dilation(m, iterations=int(0.5 * ppm))
        ang, w, nb = [], [], 0
        for a in blocks:
            iy = np.clip((a[:, 1] * ppm).astype(int), 0, lab.shape[0] - 1); ix = np.clip((a[:, 0] * ppm).astype(int), 0, lab.shape[1] - 1)
            inside = mm[iy, ix]
            if inside.mean() < 0.02 or inside.sum() < 8:
                continue
            if inside.sum() >= 30: nb += 1
            seg = np.diff(a, axis=0); Ls = np.hypot(seg[:, 0], seg[:, 1])
            mid = (a[:-1] + a[1:]) / 2
            jy = np.clip((mid[:, 1] * ppm).astype(int), 0, lab.shape[0] - 1); jx = np.clip((mid[:, 0] * ppm).astype(int), 0, lab.shape[1] - 1)
            # only thread that is on top (not covered later) counts
            ok = (Ls > 2.5) & m[jy, jx] & (top[jy, jx] == si)
            ang.extend((np.degrees(np.arctan2(seg[ok, 1], seg[ok, 0])) % 180).tolist()); w.extend(Ls[ok].tolist())
        ang, w = np.array(ang), np.array(w)
        if w.size == 0:
            coh.append(0); nblk.append(nb); continue
        h, _ = np.histogram(ang, bins=36, range=(0, 180), weights=w)
        main_a = (np.argmax(h) + 0.5) * 5
        dd = np.abs(ang - main_a); dd = np.minimum(dd, 180 - dd)
        coh.append(float(w[dd <= 15].sum() / w.sum())); nblk.append(nb)
    print("   blocks of 30+ points per letter: %s" % nblk)
    print("   share of visible silver thread within 15 deg of the letter's main direction: min %.2f median %.2f; letters under 0.9: %d" % (
        min(coh), float(np.median(coh)), sum(c < 0.9 for c in coh)))
    # edge offset along the drawn silver|black boundary
    A = np.isin(L, letters)
    S = top == si
    blk = lab == bi
    edge = A & ndi.binary_dilation(blk, structure=np.ones((3, 3)))       # silver pixels touching drawn black
    din = ndi.distance_transform_edt(S)        # >0 inside stitched silver: distance to nearest non-silver
    dout = ndi.distance_transform_edt(~S)
    signed = np.where(S, din, -dout)[edge] / ppm       # + = stitched silver reaches beyond the drawn edge
    off = np.abs(signed) > 0.3
    print("   drawn silver|black edge: %.0f mm; stitched silver edge median %+.2f mm, p10 %+.2f, p90 %+.2f; more than 0.3 mm off: %.1f %%" % (
        edge.sum() / ppm, np.median(signed), np.percentile(signed, 10), np.percentile(signed, 90), 100 * off.mean()))
    # who draws the edge: at each edge pixel look 0.25 mm to both sides on the top-thread map
    out_side = ndi.binary_dilation(edge, iterations=int(0.35 * ppm)) & blk
    own = (top[edge] == si).mean()
    print("   top thread on the drawn letter rim: silver %.1f %%, black %.1f %%, gold/other %.1f %%" % (
        100 * own, 100 * (top[edge] == bi).mean(), 100 * (1 - own - (top[edge] == bi).mean())))
    cover = 100 * (top[A] == si).mean()
    print("   letter area with silver on top %.1f %%; silver thread on drawn black %.1f mm2" % (cover, (S & blk).sum() / ppm ** 2))

if __name__ == "__main__":
    for r in sys.argv[1:]:
        main(r)
