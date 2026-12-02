"""How much of each later colour pass lies on top of thread from earlier passes (layering), per tool.
Also: how much of each pass is later covered by other passes (hidden thread)."""
import sys
import numpy as np, cv2
sys.path.insert(0, __file__.rsplit("/", 1)[0])
import plan as P
PPM = 16


def mask(shape, blocks):
    m = np.zeros(shape, np.uint8)
    for b in blocks:
        cv2.polylines(m, [np.round(b * PPM).astype(np.int32)], False, 1, thickness=2)
    r = int(0.2 * PPM)
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    return cv2.morphologyEx(m, cv2.MORPH_CLOSE, ker) > 0


for name in sys.argv[1:]:
    fr = P.frame(name)
    shape = tuple(fr["shape"])
    for side in ("ours", "theirs"):
        plan = P.load(name, side)
        ms = [mask(shape, c["blocks"]) for c in plan]
        print("== %s / %s" % (name, side))
        for i, c in enumerate(plan):
            a = ms[i].sum() / PPM ** 2
            before = np.zeros(shape, bool)
            for j in range(i):
                before |= ms[j]
            after = np.zeros(shape, bool)
            for j in range(i + 1, len(plan)):
                after |= ms[j]
            print("  pass %d %-26s area %7.1f mm2   sits on earlier thread: %5.1f%%   covered by later thread: %5.1f%%" % (
                i, (c["name"] or "")[:26], a, 100.0 * (ms[i] & before).sum() / max(1, ms[i].sum()), 100.0 * (ms[i] & after).sum() / max(1, ms[i].sum())))
