#!/usr/bin/env python3
"""How far are the threads Digitizer chose (on this Mac: built-in Brother chart) from the
artwork colours it found?  Reads out/h2h/theirs/<case>_stitches.json (art_rgb vs rgb per colour)
and <case>_meta.json (thread_chart, thread names).  Read-only; prints a table and writes
out/h2h/x-product/thread_distance.json.

dE76  = Euclidean distance in CIE Lab, the same measure digitizer/threads.py uses to match.
dE00  = CIEDE2000, the usual perceptual measure (about 1 = just noticeable, 2-5 = visible on
        close look, over 10 = a different colour to most people).
Weights = stitches sewn in that colour (points in its blocks).
"""
import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
THEIRS = ROOT / "out" / "h2h" / "theirs"
OUT = ROOT / "out" / "h2h" / "x-product"


def lab(rgb):
    c = np.asarray(rgb, float) / 255.0
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    xyz = c @ np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]]).T
    xyz = xyz / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.array([116 * f[1] - 16, 500 * (f[0] - f[1]), 200 * (f[1] - f[2])])


def de76(a, b):
    return float(np.linalg.norm(lab(a) - lab(b)))


def de00(rgb1, rgb2):
    L1, a1, b1 = lab(rgb1)
    L2, a2, b2 = lab(rgb2)
    C1, C2 = math.hypot(a1, b1), math.hypot(a2, b2)
    Cm = (C1 + C2) / 2
    G = 0.5 * (1 - math.sqrt(Cm ** 7 / (Cm ** 7 + 25 ** 7)))
    a1p, a2p = (1 + G) * a1, (1 + G) * a2
    C1p, C2p = math.hypot(a1p, b1), math.hypot(a2p, b2)
    h1p = math.degrees(math.atan2(b1, a1p)) % 360 if C1p else 0.0
    h2p = math.degrees(math.atan2(b2, a2p)) % 360 if C2p else 0.0
    dLp, dCp = L2 - L1, C2p - C1p
    if C1p * C2p == 0:
        dhp = 0.0
    elif abs(h2p - h1p) <= 180:
        dhp = h2p - h1p
    elif h2p - h1p > 180:
        dhp = h2p - h1p - 360
    else:
        dhp = h2p - h1p + 360
    dHp = 2 * math.sqrt(C1p * C2p) * math.sin(math.radians(dhp / 2))
    Lpm, Cpm = (L1 + L2) / 2, (C1p + C2p) / 2
    if C1p * C2p == 0:
        hpm = h1p + h2p
    elif abs(h1p - h2p) <= 180:
        hpm = (h1p + h2p) / 2
    elif h1p + h2p < 360:
        hpm = (h1p + h2p + 360) / 2
    else:
        hpm = (h1p + h2p - 360) / 2
    T = (1 - 0.17 * math.cos(math.radians(hpm - 30)) + 0.24 * math.cos(math.radians(2 * hpm))
         + 0.32 * math.cos(math.radians(3 * hpm + 6)) - 0.20 * math.cos(math.radians(4 * hpm - 63)))
    dtheta = 30 * math.exp(-(((hpm - 275) / 25) ** 2))
    Rc = 2 * math.sqrt(Cpm ** 7 / (Cpm ** 7 + 25 ** 7))
    Sl = 1 + 0.015 * (Lpm - 50) ** 2 / math.sqrt(20 + (Lpm - 50) ** 2)
    Sc, Sh = 1 + 0.045 * Cpm, 1 + 0.015 * Cpm * T
    Rt = -math.sin(math.radians(2 * dtheta)) * Rc
    return math.sqrt((dLp / Sl) ** 2 + (dCp / Sc) ** 2 + (dHp / Sh) ** 2 + Rt * (dCp / Sc) * (dHp / Sh))


def hx(rgb):
    return "#%02x%02x%02x" % tuple(int(v) for v in rgb)


def main():
    rows, per_case = [], {}
    for f in sorted(THEIRS.glob("*_stitches.json")):
        case = f.name[:-len("_stitches.json")]
        meta = json.loads((THEIRS / f"{case}_meta.json").read_text())
        plan = json.loads(f.read_text())
        cols = []
        for c in plan["colours"]:
            n = sum(len(b) for b in c["blocks"])
            cols.append(dict(art=c["art_rgb"], thread=c["rgb"], name=c.get("name", ""), stitches=n,
                             dE76=round(de76(c["art_rgb"], c["rgb"]), 1), dE00=round(de00(c["art_rgb"], c["rgb"]), 1)))
        tot = sum(c["stitches"] for c in cols) or 1
        per_case[case] = dict(chart=meta.get("thread_chart"), colours=cols,
                              mean_dE00=round(sum(c["dE00"] for c in cols) / len(cols), 1),
                              weighted_dE00=round(sum(c["dE00"] * c["stitches"] for c in cols) / tot, 1),
                              max_dE00=max(c["dE00"] for c in cols),
                              mean_dE76=round(sum(c["dE76"] for c in cols) / len(cols), 1),
                              over10=sum(1 for c in cols if c["dE00"] > 10),
                              over5=sum(1 for c in cols if c["dE00"] > 5), n=len(cols),
                              share_over10=round(100 * sum(c["stitches"] for c in cols if c["dE00"] > 10) / tot, 1))
        rows += [(case, c) for c in cols]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "thread_distance.json").write_text(json.dumps(per_case, indent=1))
    print("case         chart     n  mean00 wtd00 max00  >5  >10  %stitches>10")
    for case, d in per_case.items():
        print("%-12s %-8s %2d  %5.1f %5.1f %5.1f  %2d  %2d   %5.1f" % (
            case, d["chart"], d["n"], d["mean_dE00"], d["weighted_dE00"], d["max_dE00"], d["over5"], d["over10"], d["share_over10"]))
    allc = [c for _case, c in rows]
    e = np.array([c["dE00"] for c in allc])
    print("\nall %d colours in %d designs: mean dE00 %.1f, median %.1f, max %.1f; over 5: %d (%.0f%%), over 10: %d (%.0f%%)" % (
        len(e), len(per_case), e.mean(), float(np.median(e)), e.max(), (e > 5).sum(), 100 * (e > 5).mean(),
        (e > 10).sum(), 100 * (e > 10).mean()))
    if "--all" in sys.argv:
        print("\nworst first:")
        for case, c in sorted(rows, key=lambda r: -r[1]["dE00"]):
            print("  %-12s art %s -> %s  %-28s dE00 %5.1f  dE76 %5.1f  %6d st" % (
                case, hx(c["art"]), hx(c["thread"]), c["name"], c["dE00"], c["dE76"], c["stitches"]))


if __name__ == "__main__":
    main()
