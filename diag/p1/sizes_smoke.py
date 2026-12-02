"""Hold-out smoke test: other sizes and fabrics than the benchmark uses. No scoring beyond the
engine's own report; the point is: no crash, no stitch over 6.8 mm in the plan, run time.
    python diag/p1/sizes_smoke.py [engine folder]"""
import json, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from tagger import load, ROOT
eng = load(ROOT / (sys.argv[1] if len(sys.argv) > 1 else "engines/p1-foundation"))
runs = [("saints 70 mm fleece bold .05", "samples/saints_input.png", dict(width_mm=70, height_mm=70, fabric="fleece", bold=0.05)),
        ("saints 80 mm fleece bold .05", "samples/saints_input.png", dict(width_mm=80, height_mm=80, fabric="fleece", bold=0.05)),
        ("saints 100 mm fleece bold .05", "samples/saints_input.png", dict(width_mm=100, height_mm=100, fabric="fleece", bold=0.05)),
        ("saints 88 mm pique no bold", "samples/saints_input.png", dict(width_mm=88, height_mm=88, fabric="pique")),
        ("saints 88 mm towel bold .3", "samples/saints_input.png", dict(width_mm=88, height_mm=88, fabric="towel", bold=0.3)),
        ("bull 55 mm pique", "samples/bull_input.png", dict(width_mm=55, placement="left-chest")),
        ("bull 80 mm pique", "samples/bull_input.png", dict(width_mm=80, placement="left-chest")),
        ("frog 50 mm twill", "samples/frog_input.webp", dict(height_mm=50, placement="patch")),
        ("frog 100 mm towel", "samples/frog_input.webp", dict(height_mm=100, placement="towel"))]
ok = True
with tempfile.TemporaryDirectory() as tmp:
    for i, (name, image, kw) in enumerate(runs):
        t0 = time.time()
        try:
            s = eng.digitize(str(ROOT / image), str(Path(tmp) / ("r%d" % i)), **kw)
            plan = json.loads((Path(tmp) / ("r%d_stitches.json" % i)).read_text())
            L = [((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5 for c in plan["colours"] for blk in c["blocks"] for a, b in zip(blk, blk[1:])]
            good = max(L) <= 6.81 and all(len(b) > 1 for c in plan["colours"] for b in c["blocks"])
            ok &= good
            print("%-4s %-30s %5d stitches, %3d trims, %d colour changes, longest %.2f mm, under 0.5 mm %.2f%%, within-0.3 (engine's own report) %.2f, %.1f s"
                  % ("ok" if good else "FAIL", name, s["stitches"], s["trims"], s["colour_changes"], max(L), 100 * sum(1 for v in L if v < 0.5) / len(L),
                     s["edge_match"]["match_within_tolerance_pct"], time.time() - t0))
        except BaseException as e:
            ok = False
            print("FAIL %-30s %s: %s" % (name, type(e).__name__, e))
print("=> %s" % ("ALL OK" if ok else "SOMETHING FAILED"))
