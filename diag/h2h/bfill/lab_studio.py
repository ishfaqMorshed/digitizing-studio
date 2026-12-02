#!/usr/bin/env python3
"""Fill lab, Studio side: the same test shapes filled by Studio's own tatami generator (top layer only),
by two changed copies of it, and by the whole Studio engine on the same artwork.

    .venv/bin/python diag/h2h/bfill/lab_studio.py

Variants written to out/h2h/x-bfill/lab/<variant>/lab_stitches.json + lab.dst:
    st_asis      digitize.fill_points as shipped (forward row, straight slanting return row, needle offsets 0, 1/2, 1/4, 3/4)
    st_twill     the same with the needle offset stepping 1/4 stitch from pass to pass (as the hand file and Digitizer)
    st_hand      twill offsets AND return rows parallel to the forward rows (only their first / last stitch leans
                 over to the shared end point), as measured in the hand-digitized bull
    stfull       the whole engine on lab.png (underlay, edge run, ties: what a customer file would hold)
digitize.py itself is not changed: the copies live in this script (monkey-patched in memory).
"""
import json
import math
import sys
from pathlib import Path

import numpy as np
import pyembroidery as pe
from shapely import wkt

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "h2h"))
import common
import digitize as dz

LAB = common.OUT / "x-bfill" / "lab"
ORIG = dz.section_points


def section_points_variant(mode):
    def section_points(sec, L, from_top, from_left):
        rows = sec if from_top else sec[::-1]
        margin = 0.8

        def grid(lo, hi, n):
            phase = ((n % 4) / 4.0) * L                      # quarter-stitch step from pass to pass
            xs, x = [], math.ceil((lo + margin - phase) / L) * L + phase
            while x < hi - margin:
                xs.append(x)
                x += L
            return xs

        def between(a, b, n, parallel_y=None):
            (xa, ya), (xb, yb) = a, b
            xs = grid(min(xa, xb), max(xa, xb), n)
            if xb < xa:
                xs.reverse()
            if parallel_y is not None:
                return [(x, parallel_y) for x in xs]
            return [(x, ya + (yb - ya) * (x - xa) / (xb - xa)) for x in xs]

        pts = []
        for i, (k, y, x0, x1) in enumerate(rows):
            a, b = ((x0, y), (x1, y)) if from_left else ((x1, y), (x0, y))
            if not pts:
                pts.append(a)
            # pass numbers follow the POSITION of the pass (so the offsets step evenly whichever way the section is sewn)
            pts += between(a, b, 2 * k) + [b]
            if i + 1 < len(rows):
                k2, y2, x02, x12 = rows[i + 1]
                a2 = (x02, y2) if from_left else (x12, y2)
                n_ret = 2 * min(k, k2) + 1
                mid = (y + y2) / 2 if mode == "hand" else None
                pts += between(b, a2, n_ret, mid) + [a2]
            elif len(rows) > 1:
                a2 = (a[0], y + (y - rows[i - 1][1]) / 2)
                n_ret = 2 * k + (1 if (y - rows[i - 1][1]) > 0 else -1)
                pts += between(b, a2, n_ret, a2[1] if mode == "hand" else None) + [a2]
        return pts
    return section_points


def write_raw(out, blocks, rgb=(20, 20, 20)):
    out.mkdir(parents=True, exist_ok=True)
    blocks = [[[round(float(x), 3), round(float(y), 3)] for x, y in b] for b in blocks if len(b) > 1]
    (out / "lab_stitches.json").write_text(json.dumps(dict(colours=[dict(rgb=list(rgb), blocks=blocks)])))
    pts = [p for b in blocks for p in b]
    cx = (min(p[0] for p in pts) + max(p[0] for p in pts)) / 2
    cy = (min(p[1] for p in pts) + max(p[1] for p in pts)) / 2
    pat = pe.EmbPattern()
    for i, b in enumerate(blocks):
        if i:
            pat.add_command(pe.TRIM)
        pat.add_stitch_absolute(pe.JUMP, (b[0][0] - cx) * 10, (b[0][1] - cy) * 10)
        for x, y in b:
            pat.add_stitch_absolute(pe.STITCH, (x - cx) * 10, (y - cy) * 10)
    pat.add_command(pe.TRIM)
    pat.add_command(pe.END)
    pe.write(pat, str(out / "lab.dst"))
    (out / "lab_meta.json").write_text(json.dumps(dict(seconds=None, blocks=len(blocks), points=len(pts))))


def main():
    case = json.loads((LAB / "case.json").read_text())
    shp = {k: wkt.loads(v) for k, v in json.loads((LAB / "shapes.json").read_text()).items()}
    fab = dict(dz.FABRICS["twill"])
    angle = case["angle"]
    for mode in ("asis", "twill", "hand"):
        dz.section_points = ORIG if mode == "asis" else section_points_variant(mode)
        blocks = []
        for name, g in shp.items():
            for p in dz.polys_of(g):
                router = dz.Router(p)
                for b in dz.fill_points(p, angle, fab["fill"], dz.FILL_STITCH, None, router, True):
                    c = dz.clean_block(b)
                    if len(c) > 1:
                        blocks.append(dz.split_long(c))
        dz.section_points = ORIG
        write_raw(LAB / ("st_" + mode), blocks)
        L = np.concatenate([np.hypot(*np.diff(np.round(np.array(b) * 10) / 10, axis=0).T) for b in blocks if len(b) > 1])
        print("st_%-6s blocks %3d  stitches %6d  under 0.5 mm %5.2f %%  under 0.3 mm %5.2f %%" % (
            mode, len(blocks), len(L), 100 * (L < 0.5).mean(), 100 * (L < 0.3).mean()))
    out = LAB / "stfull"
    out.mkdir(parents=True, exist_ok=True)
    sheet = dz.digitize(str(ROOT / case["image"]), str(out / "lab"), width_mm=case["width_mm"], **case["ours"])
    print("stfull   stitches %d trims %d colour changes %d  notes %s" % (sheet["stitches"], sheet["trims"], sheet["colour_changes"], sheet["notes"]))
    (out / "lab_meta.json").write_text(json.dumps(dict(seconds=None)))


if __name__ == "__main__":
    main()
