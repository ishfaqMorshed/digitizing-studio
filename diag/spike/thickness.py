"""Thread build-up where it matters: bench.py's own density() restricted to the letters, the keyline
and the rest of the design. usage: thickness.py out/bench/<name> ..."""
import sys, json, numpy as np, cv2
from pathlib import Path
sys.path.insert(0, "diag/spike")
_a = sys.argv[1:]; sys.argv = sys.argv[:1]
import letters_score as ls
P, lab = ls.P, ls.lab
design = lab != -1
k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * int(1.5 * P) + 1,) * 2)
panel = cv2.morphologyEx((ls.letter_mask | ls.keyline).astype(np.uint8), cv2.MORPH_CLOSE, k) > 0
zones = (("whole design", design), ("letters (drawn silver)", ls.letter_mask), ("keyline (thin gold by letters)", ls.keyline),
         ("ground showing between letters", panel & (lab == ls.BLK)), ("outside the lettering panel", design & ~panel))
for o in _a:
    data = json.loads((Path(o) / "saints_stitches.json").read_text())
    shift = np.array([lab.shape[1] / P / 2 - data["centre"][0], lab.shape[0] / P / 2 - data["centre"][1]])
    n = sum(len(b) for c in data["colours"] for b in c["blocks"])
    print("\n== %s  needle points %d; per pass: %s" % (o, n, ", ".join("%s %d" % (c["name"], sum(len(b) for b in c["blocks"])) for c in data["colours"])))
    for name, m in zones:
        d = ls.bench.density(lab.shape, data["colours"], shift, P, m)
        print("   %-32s %6.0f mm2  thread median %4.1f  p99 %4.1f mm/mm2  overbuilt(>16) %5.2f%%  needle p99 %4.1f /mm2  hot(>10) %5.2f%%" % (
            name, m.sum() / P ** 2, d["thread_mm_per_mm2_median"], d["thread_mm_per_mm2_p99"], d["overbuilt_pct"], d["needle_per_mm2_p99"], d["needle_hot_pct"]))
