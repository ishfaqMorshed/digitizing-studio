"""Why does a link get refused?  python diag/p1/link_trace.py <engine> <case>
Wraps Linker.route in process and prints every refused link of every pass with the reason."""
import sys, tempfile
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
from tagger import load, CASES, ROOT

eng = load(sys.argv[1]); case = sys.argv[2]
orig = eng.Linker.route
npass = [0]
o_init = eng.Linker.__init__
def init(self, own, cover):
    npass[0] += 1
    o_init(self, own, cover)
def route(self, a, b):
    res = orig(self, a, b)
    if res is None:
        R = eng.RPPM
        h, w = self.cost.shape
        cell = lambda q: (int(np.clip(q[1] * R, 0, h - 1)), int(np.clip(q[0] * R, 0, w - 1)))
        ca, cb = cell(a), cell(b)
        from skimage.graph import route_through_array
        path, _ = route_through_array(self.cost, ca, cb, fully_connected=True, geometric=True)
        path = np.array(path); c = self.cost[path[:, 0], path[:, 1]]
        bad = np.nonzero(c >= 1e4)[0]
        why = "forbidden cells %d (at start %s, at end %s, inside %d), own cells %d, straight %.1f mm" % (
            len(bad), 0 in bad, len(c) - 1 in bad, sum(1 for i in bad if 0 < i < len(c) - 1),
            int(self.own[path[:, 0], path[:, 1]].sum()), eng.dist(a, b))
        print("  linker %d: refused (%.2f, %.2f) -> (%.2f, %.2f): %s" % (npass[0], a[0], a[1], b[0], b[1], why))
    return res
eng.Linker.__init__, eng.Linker.route = init, route
with tempfile.TemporaryDirectory() as tmp:
    sheet = eng.digitize(str(ROOT / CASES[case]["image"]), str(Path(tmp) / case), **CASES[case]["args"])
print("trims", sheet["trims"])
