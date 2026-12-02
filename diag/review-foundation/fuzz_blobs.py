"""Reviewer fuzz 2: overlapping blobs, rings and bars in three colours (exercises blob_satin with a
core, under-lap between colours, satin 5-8 mm wide and split_long). p1 and baseline, 30 cards, a
different fabric / bold per card. Reports exceptions, NaN, one-point blocks, plan stitches over
6.83 mm, DST stitches over 7.0 mm."""
import json, math, random, sys, traceback
from pathlib import Path
import numpy as np
import pyembroidery as pe
sys.path.insert(0, str(Path(__file__).parent))
from rev_common import ROOT, HERE, load_engine
OUT = HERE / "fuzz2"; OUT.mkdir(exist_ok=True)
rnd = random.Random(11)
cards = []
FAB = ["twill", "pique", "cap", "fleece", "towel"]
for i in range(30):
    els = []
    for _ in range(rnd.randint(4, 9)):
        col = rnd.choice(["#101010", "#e01818", "#f0f0f0", "#1840c0"])
        x, y = rnd.uniform(8, 42), rnd.uniform(8, 42)
        t = rnd.random()
        if t < 0.4:
            els.append('<ellipse cx="%.2f" cy="%.2f" rx="%.2f" ry="%.2f" fill="%s" transform="rotate(%d %.2f %.2f)"/>' % (x, y, rnd.uniform(1.5, 9), rnd.uniform(1.0, 4.2), col, rnd.randint(0, 179), x, y))
        elif t < 0.7:
            w, h = rnd.uniform(3, 22), rnd.uniform(2.5, 7.8)
            els.append('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" fill="%s" transform="rotate(%d %.2f %.2f)"/>' % (x - w / 2, y - h / 2, w, h, col, rnd.randint(0, 179), x, y))
        else:
            els.append('<circle cx="%.2f" cy="%.2f" r="%.2f" fill="none" stroke="%s" stroke-width="%.2f"/>' % (x, y, rnd.uniform(2, 9), col, rnd.uniform(0.6, 3.4)))
    p = OUT / ("blob_%02d.svg" % i)
    p.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="50mm" height="50mm" viewBox="0 0 50 50">\n%s\n</svg>' % "\n".join(els))
    cards.append((p, FAB[i % 5], [0.0, 0.05, 0.3][i % 3]))
for name, path in (("baseline", ROOT / "engines/baseline"), ("p1", ROOT / "engines/p1-foundation")):
    eng = load_engine(path, "fz2_" + name)
    bad, one, over, nan, dst7, n_long, splits = [], 0, 0, 0, 0, 0, 0
    for p, fabric, bold in cards:
        try:
            o = OUT / name / p.stem
            eng.digitize(str(p), str(o), fabric=fabric, machine="Tajima", bold=bold)
            plan = json.loads(Path(str(o) + "_stitches.json").read_text())
            for c in plan["colours"]:
                for b in c["blocks"]:
                    a = np.array(b, float)
                    one += len(a) < 2; nan += int(np.isnan(a).any())
                    if len(a) > 1:
                        L = np.hypot(*np.diff(a, axis=0).T); over += int((L > 6.83).sum())
            pat = pe.read(str(o) + ".dst"); prev = None
            for x, y, cmd in pat.stitches:
                if cmd & pe.COMMAND_MASK == pe.STITCH:
                    if prev is not None and math.hypot(x - prev[0], y - prev[1]) / 10 > 7.0:
                        dst7 += 1
                    prev = (x, y)
                else:
                    prev = None
        except BaseException as e:
            tb = traceback.extract_tb(sys.exc_info()[2])[-1]
            bad.append("%s %s bold %.2f: %s: %s (in %s line %d)" % (p.name, fabric, bold, type(e).__name__, e, tb.name, tb.lineno))
    print("%-8s %d cards: %d exceptions, %d NaN blocks, %d one-point blocks, %d plan stitches over 6.83 mm, %d DST stitches over 7.0 mm" % (name, len(cards), len(bad), nan, one, over, dst7))
    for b in bad[:10]:
        print("     " + b)
