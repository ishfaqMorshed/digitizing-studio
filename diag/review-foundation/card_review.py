"""Reviewer's width card: stitched width against drawn width, measured from the OUTPUT FILES only.

    .venv/bin/python diag/review-foundation/card_review.py

Card: horizontal filled bars, one colour. Long group 22 mm (outline class), short group 12 mm (the
engine's 'fine' class under 0.9 mm). The card is rasterised and aligned with the frozen reference
reader bench_ref/digitize.py exactly as bench.py does (shift = raster centre - plan centre); the
drawn width of a bar is its ink count in the raster. The stitched width of a bar is the median
perpendicular reach (|dy|) of its long cross stitches, read from <out>_stitches.json. Nothing inside
the engine is wrapped or patched. Simulation only: nothing here was sewn."""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from rev_common import ROOT, HERE, load_engine

REF = load_engine(ROOT / "bench_ref/digitize.py", "digitize_ref_card")
LONG = [0.5, 0.6, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95, 1.0, 1.05, 1.1, 1.15, 1.2, 1.25, 1.3, 1.4, 1.5, 1.6, 1.75, 2.0, 2.25, 2.5, 2.75, 3.0,
        3.25, 3.5, 4.0, 4.5, 5.0, 6.0]
SHORT = [0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 0.95, 1.0, 1.1, 1.2, 1.5]
PITCH = 10.0
SVG = HERE / "card" / "width_card.svg"
SVG.parent.mkdir(parents=True, exist_ok=True)
rects, BARS = [], []
for i, w in enumerate(LONG):
    yc = 6 + PITCH * i
    rects.append('<rect x="5" y="%.4f" width="22" height="%.4f" fill="#000000"/>' % (yc - w / 2, w))
    BARS.append(("long", w, 5.0, 27.0, yc))
for i, w in enumerate(SHORT):
    yc = 6 + PITCH * i
    rects.append('<rect x="40" y="%.4f" width="12" height="%.4f" fill="#000000"/>' % (yc - w / 2, w))
    BARS.append(("short", w, 40.0, 52.0, yc))
H = 12 + PITCH * len(LONG)
SVG.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="60mm" height="%dmm" viewBox="0 0 60 %d">\n%s\n</svg>' % (H, H, "\n".join(rects)))

LAB, PAL, _ = REF.read_svg(SVG, None, None, set())
P = REF.PPM
ys, xs = np.nonzero(LAB != REF.BG)
# card mm -> raster mm: read_svg puts the smallest path coordinate at pad = 2 mm
X0 = 5.0 - 2.0
Y0 = min(yc - w / 2 for _, w, _, _, yc in BARS) - 2.0


def drawn_width(bar):
    _, w, xa, xb, yc = bar
    col = int(round(((xa + xb) / 2 - X0) * P))
    r0, r1 = int(round((yc - Y0 - w / 2 - 1.5) * P)), int(round((yc - Y0 + w / 2 + 1.5) * P))
    return float((LAB[r0:r1, col] != REF.BG).sum()) / P


def measure(plan):
    shift = np.array([LAB.shape[1] / P / 2 - plan["centre"][0], LAB.shape[0] / P / 2 - plan["centre"][1]])
    segs = []
    for c in plan["colours"]:
        for b in c["blocks"]:
            a = np.array(b) + shift
            if len(a) > 1:
                segs.append(np.hstack([a[:-1], a[1:]]))
    S = np.vstack(segs)
    mid = (S[:, :2] + S[:, 2:]) / 2
    dx, dy = np.abs(S[:, 2] - S[:, 0]), np.abs(S[:, 3] - S[:, 1])
    out = {}
    for bar in BARS:
        g, w, xa, xb, yc = bar
        x_lo, x_hi, y_c = xa - X0 + 3.0, xb - X0 - 3.0, yc - Y0
        k = (mid[:, 0] > x_lo) & (mid[:, 0] < x_hi) & (np.abs(mid[:, 1] - y_c) < w / 2 + 2.0)
        n = int(k.sum())
        d = dy[k]
        if n < 6:
            out[(g, w)] = ("none", None, n); continue
        big = d[d > 0.3]
        if len(big) < 0.25 * n:
            out[(g, w)] = ("run", None, n); continue
        top = big[big > 0.75 * np.percentile(big, 90)]
        # cross stitches of a satin are near perpendicular to the bar; tatami rows are slanted or along the bar
        steep = (dy[k] > 3 * dx[k]) & (dy[k] > 0.3)
        kind = "satin" if steep.sum() > 0.5 * len(big) else "fill"
        out[(g, w)] = (kind, float(np.median(top)), int(len(top)))
    return out


def run(engine, fabric, bold, tag):
    eng = load_engine(engine, "card_" + tag)
    out = HERE / "card" / tag
    out.mkdir(parents=True, exist_ok=True)
    eng.digitize(str(SVG), str(out / "card"), fabric=fabric, machine="Tajima", bold=bold)
    return measure(json.loads((out / "card_stitches.json").read_text()))


if __name__ == "__main__":
    B, N = ROOT / "engines/baseline", ROOT / "engines/p1-foundation"
    runs = [("baseline pique b0", B, "pique", 0.0), ("p1 pique b0", N, "pique", 0.0),
            ("baseline pique b0.3", B, "pique", 0.3), ("p1 pique b0.3", N, "pique", 0.3),
            ("p1 twill b0", N, "twill", 0.0), ("p1 cap b0", N, "cap", 0.0), ("p1 fleece b0", N, "fleece", 0.0), ("p1 towel b0", N, "towel", 0.0),
            ("p1 fleece b0.05", N, "fleece", 0.05)]
    res = {name: run(e, f, b, name.replace(" ", "_")) for name, e, f, b in runs}
    drawn = {(b[0], b[1]): drawn_width(b) for b in BARS}
    json.dump({name: {"%s %.2f" % k: v for k, v in r.items()} for name, r in res.items()}, open(HERE / "card" / "card_results.json", "w"), indent=1)

    def cell(v, d):
        kind, st, n = v
        return "%-5s %5.2f %+5.2f" % (kind, st, (st - d) / 2) if st is not None else "%-5s   -     - " % kind

    print("PIQUE, bold 0: stitched width and overshoot per side = (stitched - drawn) / 2")
    print("group nominal drawn | baseline            | p1                  | hand file median per side for this width bin")
    hand = [(0.3, 0.7, 0.16), (0.7, 1.0, 0.11), (1.0, 1.2, 0.13), (1.2, 1.5, 0.13), (1.5, 2.0, 0.15), (2.0, 3.0, 0.14), (3.0, 4.5, 0.12), (4.5, 7.0, 0.03)]
    for b in BARS:
        k = (b[0], b[1]); d = drawn[k]
        h = next((m for lo, hi, m in hand if lo <= d < hi), None)
        v = res["p1 pique b0"][k]
        diff = "" if v[1] is None or h is None else "  p1 - hand = %+.2f%s" % ((v[1] - d) / 2 - h, "" if abs((v[1] - d) / 2 - h) <= 0.06 or not (0.7 <= d < 4.5) else "  OUTSIDE 0.06")
        print("%-5s %5.2f  %5.3f | %s | %s | %s%s" % (b[0], b[1], d, cell(res["baseline pique b0"][k], d), cell(v, d), "%+.2f" % h if h is not None else "", diff))

    for eng_name in ("baseline", "p1"):
        print("\nCONTINUITY (%s, pique, bold 0, long group, satin rows only): step in stitched width between neighbouring drawn widths" % eng_name)
        prev, worst = None, (0, None)
        for b in BARS:
            if b[0] != "long":
                continue
            k = (b[0], b[1]); v = res["%s pique b0" % eng_name][k]
            if v[0] != "satin":
                prev = None; continue
            if prev is not None:
                step, dd = v[1] - prev[1], drawn[k] - prev[0]
                if abs(step - dd) > abs(worst[0]):
                    worst = (step - dd, "%.2f -> %.2f mm drawn: stitched %+.2f for %+.3f drawn" % (prev[2], b[1], step, dd))
            prev = (drawn[k], v[1], b[1])
        print("   largest jump beyond the drawn step: %+.2f mm (%s)" % worst)

    print("\nBOLD 0.3 on pique: widening = stitched(bold 0.3) - stitched(bold 0); expected +0.60")
    print("group nominal | baseline b0 -> b0.3 (delta)        | p1 b0 -> b0.3 (delta)")
    for b in BARS:
        k = (b[0], b[1])
        row = []
        for e in ("baseline", "p1"):
            a, c = res["%s pique b0" % e][k], res["%s pique b0.3" % e][k]
            row.append("%-5s %s -> %-5s %s (%s)" % (a[0], "%.2f" % a[1] if a[1] else "  - ", c[0], "%.2f" % c[1] if c[1] else "  - ",
                                                    "%+.2f" % (c[1] - a[1]) if a[1] and c[1] else "  -  "))
        print("%-5s %5.2f   | %s | %s" % (b[0], b[1], row[0], row[1]))

    print("\nFABRIC CAPS (p1, bold 0): overshoot per side by fabric")
    print("group nominal drawn | twill        pique        cap          fleece       towel       | fleece+bold0.05")
    for b in BARS:
        k = (b[0], b[1]); d = drawn[k]
        cells = []
        for f in ("p1 twill b0", "p1 pique b0", "p1 cap b0", "p1 fleece b0", "p1 towel b0", "p1 fleece b0.05"):
            v = res[f][k]
            cells.append("%-5s %+5.2f" % (v[0], (v[1] - d) / 2) if v[1] is not None else "%-5s   -  " % v[0])
        print("%-5s %5.2f  %5.3f | %s | %s" % (b[0], b[1], d, "  ".join(cells[:5]), cells[5]))
