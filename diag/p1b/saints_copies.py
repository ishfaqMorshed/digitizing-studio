"""Stage-1 check on the eleven degraded copies of saints (diag/vector/variants): are all seven inks present
as their own colour, and how many colours come out?  saints_copies.py <engine> [<engine> ...]"""
import sys, os; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from p1b_common import *
INKS = {"black": (0, 0, 0), "silver": (206, 206, 206), "red": (234, 1, 12), "gold": (253, 190, 12), "orange": (254, 160, 11), "grey": (101, 101, 100), "cream": (255, 233, 179)}
V = ROOT/"diag/vector/variants"
engines = [(e, load(e)) for e in sys.argv[1:]]
print("%-24s" % "copy" + "".join("%-50s" % e.split("/")[-1] for e, _ in engines))
tot = {e: 0 for e, _ in engines}
for f in ["../../../samples/saints_input.png"] + sorted(os.listdir(V)):
    row = "%-24s" % os.path.basename(f)
    for e, dg in engines:
        rgb, alpha = dg.load_image(str(V/f)); lab, pal = dg.separate_colours(rgb, alpha)
        u = used(lab, pal)
        owner = {n: min(u, key=lambda k: np.linalg.norm(pal[k] - np.array(c, float))) for n, c in INKS.items()}
        missing = [n for n, c in INKS.items() if np.linalg.norm(pal[owner[n]] - np.array(c, float)) > 14 or list(owner.values()).count(owner[n]) > 1]
        extra = [fmt(pal[k]) for k in u if k not in owner.values()]
        ok = not missing; tot[e] += ok
        row += "%-50s" % ("%d colours, %s%s" % (len(u), "7 inks ok" if ok else "MISSING " + "+".join(missing), (" +" + ",".join(extra)) if extra else ""))
    print(row, flush=True)
print("%-24s" % "copies with all 7 inks" + "".join("%-50s" % ("%d of 12" % tot[e]) for e, _ in engines))
