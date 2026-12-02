"""Scratch: why do joins fail? Wraps PaintLinker.route and tallies the reasons per pass; saves the class map of one pass."""
import sys, json, time, collections
from pathlib import Path
import numpy as np
from PIL import Image
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import bench
eng = bench.load_module(ROOT / "engines/paint-layers/digitize.py", "digitize")
case = sys.argv[1] if len(sys.argv) > 1 else "muuu_127"
c = {c["name"]: c for c in json.loads((ROOT / "bench_ref/cases_paint.json").read_text())}[case]
tally = collections.OrderedDict()
orig_route, orig_init = eng.PaintLinker.route, eng.PaintLinker.__init__
n = [0]
def init(self, cls, rgb=None):
    orig_init(self, cls, rgb)
    n[0] += 1
    tally[n[0]] = collections.Counter()
    share = np.bincount(cls.ravel(), minlength=4) / max(1, (cls > 0).sum() + 0)
    tally[n[0]]["cls mm2 0/1/2/3"] = tuple(int(v / eng.PPM ** 2) for v in np.bincount(cls.ravel(), minlength=4))
    if n[0] in (3, 8, 12):
        vis = np.array([(221, 221, 221), (120, 200, 120), (60, 60, 200), (230, 120, 230)], np.uint8)[cls]
        Image.fromarray(vis[::2, ::2]).save(ROOT / ("diag/paint/paint-layers/cls_%d.png" % n[0]))
def route(self, a, b):
    d = eng.dist(a, b)
    out = orig_route(self, a, b)
    t = tally[n[0]]
    if out is not None:
        t["ok"] += 1
    elif d > eng.PAINT_JOIN_REACH:
        t["too far"] += 1
    else:
        bare, tone = self.shown(eng.run_points([a, b], 2.2))
        t["fail (straight: bare %.0f tone %.0f)" % (min(bare, 9), min(tone, 9))] += 1
    return out
eng.PaintLinker.__init__, eng.PaintLinker.route = init, route
out = ROOT / "diag/paint/paint-layers/run" / (case + "_dbg")
eng.digitize(str(ROOT / c["image"]), str(out), **c["args"])
for k, t in tally.items():
    print(k, dict(t))
