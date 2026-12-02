"""Reviewer: the whole engine on the reviewer's designs (80 mm, default fabric): threads from _stitches.json, time, crashes."""
import sys, time, json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT/"diag/p1b"))
from p1b_common import load
meta = json.loads((HERE/"synth/meta.json").read_text())
engs = sys.argv[1:]
print("%-20s %-6s %-11s" % ("design", "want", "copy") + "".join("%-34s" % e for e in engs))
for name, m in meta.items():
    for v, suf in (("full", ".png"), ("half", "_half.png"), ("jpg75", "_jpg75.jpg")):
        row = "%-20s %-6d %-11s" % (name, len(m["groups"]), v)
        for e in engs:
            dg = load(e); out = HERE/"e2e"/e.replace("/", "_"); out.mkdir(parents=True, exist_ok=True)
            t = time.time()
            try:
                dg.digitize(str(HERE/"synth"/(name + suf)), str(out/(name + "_" + v)), width_mm=80, height_mm=80, machine="Tajima", placement="left-chest")
                s = json.load(open(out/(name + "_" + v + "_stitches.json")))
                cols = []
                for c in s["colours"]:
                    if tuple(c["rgb"]) not in cols: cols.append(tuple(c["rgb"]))
                row += "%-34s" % ("%d threads, %d stops, %.1f s" % (len(cols), len(s["colours"]), time.time() - t))
            except BaseException as ex:
                row += "%-34s" % ("ERROR %s %.1f s" % (type(ex).__name__, time.time() - t))
        print(row, flush=True)
