"""Does --bold still widen every outline?   python diag/p1/bold_test.py [engine folder ...]

Test card (diag/p1/bold_card.svg, written here): a 1.5 mm outline (rounded rectangle), a 0.8 mm line
(stitched at the minimum outline width), a 2.5 mm line and a 3 x 9 mm bar (blob satin), all on
pique. Each engine is run with bold = 0 and bold = 0.3 mm; the stitched width of every object is the
median length of its top satin stitches with the zigzag slant taken out. Top satin stitches are
identified by wrapping the engine's generators in process (diag/p1/tagger.py)."""
import math, sys, tempfile
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
import tagger

ROOT = tagger.ROOT
SVG = ROOT / "diag/p1/bold_card.svg"
SVG.write_text('''<svg xmlns="http://www.w3.org/2000/svg" width="70mm" height="50mm" viewBox="0 0 70 50">
<rect x="6" y="6" width="40" height="24" rx="5" fill="none" stroke="#000000" stroke-width="1.5"/>
<path d="M6 38 L46 38" fill="none" stroke="#000000" stroke-width="0.8"/>
<path d="M6 45 L46 45" fill="none" stroke="#000000" stroke-width="2.5"/>
<rect x="56.5" y="13.5" width="3" height="9" fill="#000000"/>
</svg>''')
# object -> (drawn width mm, test for a stitch midpoint in card mm)
OBJECTS = {"1.5 mm outline": (1.5, lambda x, y: 3 < x < 49 and 3 < y < 33),
           "0.8 mm line": (0.8, lambda x, y: 3 < x < 49 and 35.5 < y < 40.5),
           "2.5 mm line": (2.5, lambda x, y: 3 < x < 49 and 42 < y < 48),
           "3 x 9 mm bar (blob)": (3.0, lambda x, y: 54 < x < 62 and 10 < y < 26)}


def widths(folder, bold):
    eng = tagger.load(folder)
    tags = {}
    o_sa, o_bs = eng.satin_along, eng.blob_satin
    top = []

    def satin_along(a, spacing, pull, *args, **kw):
        pts = o_sa(a, spacing, pull, *args, **kw)
        if kw.get("mask") is not None or (len(args) > 2 and args[2] is not None):
            top.append(np.array(pts))
        return pts

    def blob_satin(poly, fab, *args, **kw):
        res = o_bs(poly, fab, *args, **kw)
        if res:
            pts = np.array(res[0]); step = max(1, int(round(1.6 / (fab["spacing"] / 2))))
            rows = next(n for n in range(1, len(pts) + 1) if n + len(range(0, n, step)) == len(pts))
            top.append(pts[len(pts) - rows:])
        return res

    eng.satin_along, eng.blob_satin = satin_along, blob_satin
    with tempfile.TemporaryDirectory() as tmp:
        sheet = eng.digitize(str(SVG), str(Path(tmp) / "card"), fabric="pique", machine="Tajima", bold=bold)
    spacing = eng.FABRICS["pique"]["spacing"]
    pad = 2.0                                                # read_svg pads the canvas by 2 mm; the card's shapes start at x = 5.25
    off = np.array([6 - 0.75 - pad, 6 - 0.75 - pad])          # card mm -> canvas mm
    out = {}
    for name, (drawn, inside) in OBJECTS.items():
        L = []
        for a in top:
            mid = (a[:-1] + a[1:]) / 2 + off
            keep = np.array([inside(x, y) for x, y in mid])
            L += list(np.hypot(*np.diff(a, axis=0).T)[keep])
        L = np.array(L)
        L = L[L > 0.5 * np.median(L)] if len(L) else L        # drop the shortened stitches of tight turns and tips
        out[name] = (len(L), math.sqrt(max(np.median(L) ** 2 - (spacing / 2) ** 2, 0)) if len(L) else float("nan"))
    return out, sheet


if __name__ == "__main__":
    for folder in sys.argv[1:] or ["engines/baseline", "engines/p1-foundation"]:
        a, _ = widths(ROOT / folder, 0.0)
        b, sheet = widths(ROOT / folder, 0.3)
        print(folder)
        print("   object                 drawn   stitched bold=0   stitched bold=0.3   widened by   (expected +0.60)")
        for name, (drawn, _) in OBJECTS.items():
            print("   %-22s %.2f    %.2f mm (n=%3d)   %.2f mm (n=%3d)     %+.2f mm"
                  % (name, drawn, a[name][1], a[name][0], b[name][1], b[name][0], b[name][1] - a[name][1]))
        print("   worksheet notes: %s" % sheet["notes"])
