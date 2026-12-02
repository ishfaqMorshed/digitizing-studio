"""Stitched width as a function of drawn width.   python diag/p1/width_sweep.py [engine folder ...]

Card (diag/p1/sweep_card.svg, written here): straight lines 0.7 ... 3.0 mm wide in 0.1 mm steps.
Long group: 24 mm lines (outlines; the engine's 'thin' class under 0.9 mm). Short group: 12 mm lines
0.5 ... 1.2 mm (under 0.9 mm these are the 'fine' class: lettering and small detail, stitched in
their real shape with no pull compensation). Pique, bold 0. Stitched width = median length of the
top satin stitches of each line with the zigzag slant taken out. The raster draws widths in steps of
2 px = 0.125 mm, so neighbouring rows differ by 0 or 0.125 mm drawn: a continuous engine shows steps
of about 0.16 mm at most."""
import math, sys, tempfile
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
import tagger

ROOT = tagger.ROOT
SVG = ROOT / "diag/p1/sweep_card.svg"
LONG = [round(0.7 + 0.1 * i, 1) for i in range(24)]
SHORT = [0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 0.95, 1.0, 1.1, 1.2]
rows = ['<path d="M5 %.1f L29 %.1f" fill="none" stroke="#000000" stroke-width="%.2f"/>' % (6 + 6 * i, 6 + 6 * i, w) for i, w in enumerate(LONG)]
rows += ['<path d="M40 %.1f L52 %.1f" fill="none" stroke="#000000" stroke-width="%.2f"/>' % (6 + 6 * i, 6 + 6 * i, w) for i, w in enumerate(SHORT)]
SVG.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="60mm" height="%dmm" viewBox="0 0 60 %d">\n%s\n</svg>'
               % (12 + 6 * len(LONG), 12 + 6 * len(LONG), "\n".join(rows)))


def sweep(folder):
    eng = tagger.load(folder)
    o_sa = eng.satin_along
    top = []

    def satin_along(a, spacing, pull, *args, **kw):
        pts = o_sa(a, spacing, pull, *args, **kw)
        if kw.get("mask") is not None or (len(args) > 2 and args[2] is not None):
            top.append(np.array(pts))
        return pts

    eng.satin_along = satin_along
    with tempfile.TemporaryDirectory() as tmp:
        eng.digitize(str(SVG), str(Path(tmp) / "card"), fabric="pique", machine="Tajima")
    lab, _, _ = eng.read_svg(SVG, None, None, set())
    ys, xs = np.nonzero(lab != eng.BG)
    ox, oy = xs.min() / eng.PPM, ys.min() / eng.PPM            # canvas mm of the card's top-left ink
    card_y0 = 6 - LONG[0] / 2                                  # top ink of the card in card mm
    spacing = eng.FABRICS["pique"]["spacing"]
    out = {}
    for group, x0, x1, ws in (("long", 5, 29, LONG), ("short", 40, 52, SHORT)):
        for i, w in enumerate(ws):
            yc = 6 + 6 * i - card_y0 + oy
            xa, xb = x0 - 5 + ox + 1.5, x1 - 5 + ox - 1.5      # keep clear of the line ends
            r0 = int(round(yc * eng.PPM))
            col = (lab[max(0, r0 - 40):r0 + 40, int((xa + xb) / 2 * eng.PPM)] != eng.BG).sum() / eng.PPM
            L = []
            for a in top:
                mid = (a[:-1] + a[1:]) / 2
                keep = (abs(mid[:, 1] - yc) < 2.5) & (mid[:, 0] > xa) & (mid[:, 0] < xb)
                L += list(np.hypot(*np.diff(a, axis=0).T)[keep])
            out[(group, w)] = (col, math.sqrt(max(np.median(L) ** 2 - (spacing / 2) ** 2, 0)) if len(L) > 5 else None)
    return out


if __name__ == "__main__":
    res = {f: sweep(ROOT / f) for f in (sys.argv[1:] or ["engines/baseline", "engines/p1-foundation"])}
    names = list(res)
    print("group  nominal  drawn(raster) | " + " | ".join("%-28s" % n for n in names))
    print("                              | " + " | ".join("stitched  per side   step   " for _ in names))
    prev = {n: None for n in names}
    for key in next(iter(res.values())):
        cells = []
        for n in names:
            col, st = res[n][key]
            if st is None:
                cells.append("not satin (run or fill)     "); prev[n] = None
                continue
            step = "" if prev[n] is None or prev[n][0] != key[0] else "%+.2f" % (st - prev[n][1])
            cells.append("%5.2f    %+5.2f     %-6s  " % (st, (st - col) / 2, step))
            prev[n] = (key[0], st)
        print("%-5s  %.2f     %.2f          | %s" % (key[0], key[1], res[names[0]][key][0], " | ".join(cells)))
    for n in names:
        steps = []
        last = None
        for key, (col, st) in res[n].items():
            if st is not None and last is not None and last[0] == key[0]:
                steps.append((abs(st - last[1]), key))
            last = (key[0], st) if st is not None else None
        big = max(steps)
        print("%s: largest step between neighbouring widths %.2f mm (at %s %.2f mm)" % (n, big[0], big[1][0], big[1][1]))
