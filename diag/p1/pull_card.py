"""Sew-out test card for the pull constants (asked for by the review of the plan).

    python diag/p1/pull_card.py [fabric ...]        (default: pique fleece)

Writes diag/p1/pull_card/card.svg (seven bars 18 mm long, drawn 1.0 / 1.5 / 2.0 / 3.0 / 4.0 / 5.0 /
6.0 mm wide, left to right) and, for each fabric, three stitch files of that card digitized by
engines/p1-foundation with the fabric's pull cap set to 0.10, the shipped value, and the shipped
value + 0.10 mm (FABRICS is patched in memory; the engine file is not changed):
    diag/p1/pull_card/<fabric>_cap<value>.dst  (+ _preview.png, _worksheet.json, ...)
Sew the three files on the real fabric with its normal backing, measure each bar across its middle
with a caliper, and keep the cap whose bars come out closest to the drawn widths. The table printed
here is what the engine STITCHES (needle to needle); the sewn width will be smaller by the pull.
Nothing here has been sewn."""
import math, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
import tagger

ROOT = tagger.ROOT
OUT = ROOT / "diag/p1/pull_card"
OUT.mkdir(parents=True, exist_ok=True)
WIDTHS = [1.0, 1.5, 2.0, 3.0, 4.0, 5.0, 6.0]
x, bars, centres = 4.0, [], []
for w in WIDTHS:
    bars.append('<rect x="%.2f" y="4" width="%.2f" height="18" fill="#000000"/>' % (x, w))
    centres.append(x + w / 2)
    x += w + 5.0
(OUT / "card.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" width="%.1fmm" height="26mm" viewBox="0 0 %.1f 26">\n%s\n</svg>'
                              % (x, x, "\n".join(bars)))

for fabric in sys.argv[1:] or ["pique", "fleece"]:
    shipped = tagger.load(ROOT / "engines/p1-foundation").FABRICS[fabric]["pull"]
    print("%s (shipped cap %.2f mm per side)" % (fabric, shipped))
    print("   cap    " + "".join("%8.1f" % w for w in WIDTHS) + "   <- drawn width, mm; below: stitched width, mm")
    for cap in (0.10, shipped, shipped + 0.10):
        eng = tagger.load(ROOT / "engines/p1-foundation")
        eng.FABRICS[fabric] = dict(eng.FABRICS[fabric], pull=cap)
        top = []
        o_sa, o_bs = eng.satin_along, eng.blob_satin

        def satin_along(a, spacing, pull, *args, _o=o_sa, **kw):
            pts = _o(a, spacing, pull, *args, **kw)
            if kw.get("mask") is not None:
                top.append(np.array(pts))
            return pts

        def blob_satin(poly, fab, *args, _o=o_bs, **kw):
            res = _o(poly, fab, *args, **kw)
            if res:
                pts = np.array(res[0]); step = max(1, int(round(1.6 / (fab["spacing"] / 2))))
                rows = next(n for n in range(1, len(pts) + 1) if n + len(range(0, n, step)) == len(pts))
                top.append(pts[len(pts) - rows:])
            return res

        eng.satin_along, eng.blob_satin = satin_along, blob_satin
        name = "%s_cap%03d" % (fabric, round(cap * 100))
        sheet = eng.digitize(str(OUT / "card.svg"), str(OUT / name), fabric=fabric, machine="Tajima")
        sp = eng.FABRICS[fabric]["spacing"]
        cells = []
        for cx in centres:
            L = [l for a in top for l, m in zip(np.hypot(*np.diff(a, axis=0).T), (a[:-1] + a[1:]) / 2)
                 if abs(m[0] - (cx - 4.0 + 2.0)) < 1.0]         # card x -> canvas x: ink starts at 4.0, canvas pad is 2.0
            L = np.array(L)
            cells.append("%8.2f" % math.sqrt(max(np.median(L) ** 2 - (sp / 2) ** 2, 0)) if len(L) > 5 else "    fill")
        print("   %.2f   %s   %s.dst, %d stitches, longest %.1f mm" % (cap, "".join(cells), name, sheet["stitches"],
              max(float(np.hypot(*np.diff(a, axis=0).T).max()) for a in top)))
