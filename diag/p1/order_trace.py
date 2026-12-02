"""Print the nearest-neighbour ordering decisions of order_items.  python diag/p1/order_trace.py <engine> <case>"""
import sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from tagger import load, CASES, ROOT
eng = load(sys.argv[1]); case = sys.argv[2]
npass = [0]
def order_items(items, pos):
    npass[0] += 1
    get = (lambda it: it["blocks"]) if items and isinstance(items[0], dict) else (lambda it: it)
    out, left = [], list(items)
    print("pass %d: %d items, start pos %s" % (npass[0], len(items), None if pos is None else "(%.2f, %.2f)" % tuple(pos)))
    while left:
        ds = sorted((eng.dist(pos, get(left[j])[0][0]) if pos else 0, j) for j in range(len(left)))
        i = min(range(len(left)), key=lambda j: eng.dist(pos, get(left[j])[0][0]) if pos else 0)
        blocks = get(left.pop(i))
        print("   -> item starting (%.2f, %.2f) ending (%.2f, %.2f), %d blocks, %4d pts; nearest %.2f mm, runner-up %s"
              % (*blocks[0][0], *blocks[-1][-1], len(blocks), sum(len(b) for b in blocks), ds[0][0], "%.2f" % ds[1][0] if len(ds) > 1 else "-"))
        out.extend(blocks)
        pos = blocks[-1][-1]
    return out, pos
eng.order_items = order_items
with tempfile.TemporaryDirectory() as tmp:
    sheet = eng.digitize(str(ROOT / CASES[case]["image"]), str(Path(tmp) / case), **CASES[case]["args"])
print("trims", sheet["trims"])
