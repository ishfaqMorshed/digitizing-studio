"""How much of the gold keyline (reference vector) ends up with gold thread on top?  gold_cover.py <out/bench/dir> ..."""
import sys, json; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from common import *
from skimage.morphology import skeletonize
sys.path.insert(0, str(ROOT))
import bench
ref = bench.load_module(ROOT/"bench_ref/digitize.py", "digitize_ref"); P = ref.PPM
lab, pal, _ = ref.read_svg(ROOT/"bench_ref/saints_vector.svg", 88, 88, set())
gi = bench.nearest(pal, (253, 190, 12))
gold = lab == gi
dt = ndi.distance_transform_edt(gold); sk = skeletonize(gold)
wid = 2*dt/P
bands = [("<0.35mm", sk & (wid < 0.35)), ("0.35-0.6", sk & (wid >= 0.35) & (wid < 0.6)), ("0.6-1.1", sk & (wid >= 0.6) & (wid < 1.1)), (">=1.1", sk & (wid >= 1.1))]
print("reference gold centreline length by width band (mm):", {n: round(m.sum()/P, 1) for n, m in bands})
for d in sys.argv[1:]:
    data = json.loads((ROOT/d/"saints_stitches.json").read_text())
    shift = np.array([lab.shape[1]/P/2 - data["centre"][0], lab.shape[0]/P/2 - data["centre"][1]])
    top = bench.simulate(lab.shape, data["colours"], shift, pal, P)
    near = ndi.binary_dilation(top == gi, iterations=3)           # gold thread on top within ~0.19 mm of the centreline
    gold_len = sum(float(np.hypot(*np.diff(np.array(b), axis=0).T).sum()) for c in data["colours"] if bench.nearest(pal, c["rgb"]) == gi for b in c["blocks"])
    print("%-36s gold on top along centreline: %s | gold top area %.1f mm2 (ref %.1f) | gold thread %.0f mm" % (
        d.split("/")[-1], "  ".join("%s %5.1f%%" % (n, 100*near[m].mean()) for n, m in bands), (top == gi).sum()/P**2, gold.sum()/P**2, gold_len))
