"""Where Studio's seconds go: time spent in the parts the Digitizer's timed section does not have
(vector master, preview picture, match report, file writing). In-memory timers only."""
import sys, time, json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h")); sys.path.insert(0, str(ROOT))
import common, bench
eng = bench.load_module(ROOT / "digitize.py", "digitize")
T = {}
def timed(name):
    f = getattr(eng, name)
    def g(*a, **k):
        t = time.time(); r = f(*a, **k); T[name] = T.get(name, 0) + time.time() - t; return r
    setattr(eng, name, g)
for n in ("load_image", "separate_colours", "vectorize", "read_svg", "render_preview", "match_report", "build_pattern"):
    timed(n)
out = ROOT / "out" / "h2h" / "x-vcritic" / "timing"; out.mkdir(parents=True, exist_ok=True)
for name in sys.argv[1:]:
    case = common.cases(name)[0]; T.clear()
    args = dict(case["ours"]); args.update({k: case[k] for k in ("width_mm", "height_mm") if case.get(k)})
    t0 = time.time(); eng.digitize(str(common.image_path(case)), str(out / name), **args); tot = time.time() - t0
    extra = sum(T.get(k, 0) for k in ("vectorize", "render_preview", "match_report"))
    print("%-12s total %.1fs | %s | vector master + preview + match report = %.1fs (%.0f %%); rest %.1fs" % (name, tot, {k: round(v, 1) for k, v in T.items()}, extra, 100 * extra / tot, tot - extra))
