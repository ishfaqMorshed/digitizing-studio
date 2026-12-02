"""Stage-1 robustness: run separate_colours + vectorize + read_svg on degraded copies of saints and compare
the resulting label map with the benchmark's reference vector. robust.py [engine] [variant ...]"""
import sys, os; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from common import *
args = sys.argv[1:]
engine = args[0] if args and args[0].startswith("engines/") else "engines/baseline"
only = [a for a in args if not a.startswith("engines/")]
dg = load(engine); P = dg.PPM
ref = load("bench_ref") if False else dg
V = ROOT/"diag/vector/variants"; O = ROOT/"diag/vector/variants_out"/engine.split("/")[-1]; O.mkdir(parents=True, exist_ok=True)
labr, palr, _ = dg.read_svg(ROOT/"bench_ref/saints_vector.svg", 88, 88, set())
palr_a = np.array(palr, float)
e = np.zeros(labr.shape, bool); e[:, 1:] |= labr[:, 1:] != labr[:, :-1]; e[1:] |= labr[1:] != labr[:-1]
depth = ndi.distance_transform_edt(~e)/P
n = float((labr != -1).sum())
files = ["../../../samples/saints_input.png"] + sorted(os.listdir(V))
print("%-22s %4s %-9s %7s %7s %7s %7s %8s  palette / notes" % ("variant", "cols", "white?", "diff%", ">0.15", ">0.3mm", "shift", "gold mm2"))
for f in files:
    tag = os.path.splitext(os.path.basename(f))[0]
    if only and tag not in only: continue
    rgb, alpha = dg.load_image(str(V/f))
    lab0, pal0 = dg.separate_colours(rgb, alpha)
    vec = O/(tag + "_vector.svg")
    dg.vectorize(lab0, pal0, vec, 88, 88)
    lab, pal, size = dg.read_svg(vec, 88, 88, set())
    # same canvas? pad/crop to the reference canvas by centring
    H, W = labr.shape
    if lab.shape != labr.shape:
        out = np.full(labr.shape, -1, np.int32)
        h, w = lab.shape; oy, ox = (H-h)//2, (W-w)//2
        sy, sx = max(0, -oy), max(0, -ox)
        out[max(0, oy):max(0, oy)+h-sy, max(0, ox):max(0, ox)+w-sx][...] = lab[sy:sy+min(h-sy, H-max(0, oy)), sx:sx+min(w-sx, W-max(0, ox))][:H-max(0,oy), :W-max(0,ox)]
        lab = out
    # map this palette onto the reference palette; colours with no near reference colour are 'extra'
    lut, extra = [], []
    for i, c in enumerate(pal):
        d = np.linalg.norm(palr_a - np.array(c, float), axis=1)
        if d.min() < 40: lut.append(int(d.argmin()))
        else: lut.append(100 + i); extra.append((tuple(c), round((lab == i).sum()/P**2, 1)))
    labm = np.array([-1] + lut)[lab + 1]
    missing = [palr[j] for j in range(len(palr)) if j not in lut]
    dup = [palr[j] for j in set(lut) if lut.count(j) > 1 and j < 100]
    diff = labm != labr
    np.save(O/(tag + "_lab.npy"), labm.astype(np.int16))
    print("%-22s %4d %-9s %7.3f %7.3f %7.3f %7.4f %8.1f  extra %s missing %s split %s  size %.1fx%.1f" % (
        tag, len(pal), "yes" if any(min(c) > 240 for c in pal) else "no", 100*diff.sum()/n, 100*(diff & (depth > 0.15)).sum()/n,
        100*(diff & (depth > 0.3)).sum()/n, diff.sum()/e.sum()/P, (labm == 3).sum()/P**2, extra, missing, dup, size[0], size[1]))
