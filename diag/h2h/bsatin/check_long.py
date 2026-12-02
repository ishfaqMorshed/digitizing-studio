import json, sys, math
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
import satinlib as S
ROOT = Path(__file__).resolve().parents[3]
for case in ["tiger", "saints", "frog"]:
    plan = S.load_plan(ROOT / "out/h2h/theirs" / (case + "_stitches.json"))
    L = np.concatenate([np.hypot(*np.diff(np.array(b), axis=0).T) for _r, _n, bl in plan for b in bl])
    print(case, "plan: stitches", len(L), ">7:", int((L > 7).sum()), "max", round(float(L.max()), 2), "<0.5: %.2f%%" % (100 * (L < 0.5).mean()), "<0.3: %.2f%%" % (100 * (L < 0.3).mean()))
    t = json.loads((ROOT / "out/h2h/x-bsatin" / (case + "_trace.json")).read_text())
    for r in t["regions"]:
        for k, p in r["paths"]:
            a = np.array(p)
            if len(a) < 2:
                continue
            l = np.hypot(*np.diff(a, axis=0).T)
            if (l > 7).any():
                i = int(np.argmax(l))
                print("   ", r["id"], r["path"], k, "w=%.2f" % r["width"], "n>7:", int((l > 7).sum()), "max %.2f" % l.max(), "at", [round(v, 1) for v in a[i]])
