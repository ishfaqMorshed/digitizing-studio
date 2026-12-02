#!/usr/bin/env python3
"""Sew-out test card for the pull constant.

    python diag/scorer/make_pull_card.py

Writes, next to this script:
    pull_test_card.svg          the card drawn 1:1 with every column labelled (print it as the legend)
    pull_test_card.dst / .pes   the same card as a stitch file (one colour), written here directly so
                                that NO engine adds its own compensation
    pull_test_card_preview.png  picture of the stitch file
    pull_test_card.json         the exact stitched width of every column, for the measurement sheet

Layout: six rows, one per drawn column width (1, 2, 3, 4, 5, 6 mm); in each row three satin columns
20 mm long, stitched with 0.00, 0.20 and 0.40 mm of pull compensation per side (stitch length =
drawn width + 2 x compensation). Left of each row two short run-stitch ticks mark the drawn width.
A run-stitch triangle marks the top-left corner. Not sewn yet: see README.md.
"""
import json
import math
from pathlib import Path

import pyembroidery as pe
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
WIDTHS = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]   # brief: satin columns 1 to 6 mm wide
PULLS = [0.00, 0.20, 0.40]                # per side: none / near the hand file's 0.13 / the engine table's largest (towel 0.40)
LENGTH = 20.0                             # mm of column; long enough to measure at three places away from the ends
GAP_X, GAP_Y = 6.0, 3.5                   # clear fabric between columns, so one does not hold the next
SPACING = 0.40                            # satin spacing, as the engine's fabric table (0.38-0.42)
UNDERLAY_FROM = 1.6                       # engine today: centre run below this drawn width, zigzag underlay above
UNDERLAY_SPACING, UNDERLAY_SHARE = 3.0, 0.6   # engine today: zigzag underlay 3 mm apart at 60 % of the width
RUN = 2.0                                 # run stitch length of the centre-run underlay and the marks
TICK = 3.0                                # length of the width ticks
MARGIN = 9.0                              # card margin (room for ticks and the corner mark)


def layout():
    """-> list of dict(width, pull, stitched, x0, x1, yc) in card millimetres, and the card size."""
    cols, y = [], MARGIN
    for w in WIDTHS:
        h = w + 2 * max(PULLS)
        yc = y + h / 2
        for j, p in enumerate(PULLS):
            x0 = MARGIN + j * (LENGTH + GAP_X)
            cols.append(dict(width=w, pull=p, stitched=round(w + 2 * p, 2), x0=x0, x1=x0 + LENGTH, yc=yc))
        y += h + GAP_Y
    return cols, (MARGIN + len(PULLS) * LENGTH + (len(PULLS) - 1) * GAP_X + 4.0, y - GAP_Y + 4.0)


def run(a, b, step=RUN):
    n = max(1, int(math.ceil(math.dist(a, b) / step)))
    return [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(n + 1)]


def zigzag(x_from, x_to, yc, length, spacing):
    """Needle points of a zigzag from x_from to x_to; one stitch across per spacing / 2 of travel."""
    n = max(2, int(round(abs(x_to - x_from) / (spacing / 2))))
    return [(x_from + (x_to - x_from) * i / n, yc + (length / 2 if i % 2 else -length / 2)) for i in range(n + 1)]


def column(c):
    """Underlay out (left to right), satin back (right to left): the engine's own order."""
    if c["width"] < UNDERLAY_FROM:
        under = run((c["x0"] + 0.3, c["yc"]), (c["x1"] - 0.3, c["yc"]))
    else:
        under = zigzag(c["x0"] + 0.5, c["x1"] - 0.5, c["yc"], UNDERLAY_SHARE * c["width"], UNDERLAY_SPACING)
    return under + zigzag(c["x1"], c["x0"], c["yc"], c["stitched"], SPACING)


def blocks():
    cols, size = layout()
    out = [[(3.0, 3.0), (7.0, 3.0), (3.0, 7.0), (3.0, 3.0)]]            # corner mark, top-left
    out[0] = [p for a, b in zip(out[0], out[0][1:]) for p in run(a, b)[:-1]] + [out[0][-1]]
    for i, w in enumerate(WIDTHS):
        row = [c for c in cols if c["width"] == w]
        yc, x = row[0]["yc"], MARGIN - 2.0
        up, lo = yc - w / 2, yc + w / 2                                  # two ticks exactly the drawn width apart
        out.append(run((x - TICK, up), (x, up), 1.5) + run((x, up), (x - TICK, up), 1.5)[1:])
        out.append(run((x - TICK, lo), (x, lo), 1.5) + run((x, lo), (x - TICK, lo), 1.5)[1:])
        out.extend(column(c) for c in row)
    return out, cols, size


def tie(a, b):
    d = math.dist(a, b)
    q = (a[0] + (b[0] - a[0]) / d * 0.6, a[1] + (b[1] - a[1]) / d * 0.6) if d > 1e-6 else a
    return [a, q, a, q]


def write_stitches(bl, size):
    pat = pe.EmbPattern()
    pat.add_thread({"hex": "#1a1a1a", "name": "black"})
    cx, cy = round(size[0] / 2), round(size[1] / 2)       # whole millimetres: needle points stay on the DST 0.1 mm grid
    unit = lambda v, c: int(round((v - c) * 10))
    for b in bl:
        pts = tie(b[0], b[1]) + b + tie(b[-1], b[-2])[1:]
        pat.move_abs(unit(pts[0][0], cx), unit(pts[0][1], cy))
        for x, y in pts:
            pat.stitch_abs(unit(x, cx), unit(y, cy))
        pat.trim()
    pat.end()
    for ext in ("dst", "pes"):
        pe.write(pat, str(HERE / ("pull_test_card." + ext)))
    return pat


def write_svg(cols, size):
    W, H = size[0] + 78.0, size[1] + 40.0
    ox, oy = 4.0, 22.0                                                   # card origin inside the sheet
    t = lambda x, y, s, sz=2.4, anchor="start", weight="normal": (
        '<text x="%.2f" y="%.2f" font-family="Helvetica,Arial,sans-serif" font-size="%.1f" text-anchor="%s" font-weight="%s">%s</text>'
        % (x, y, sz, anchor, weight, s))
    o = ['<?xml version="1.0" encoding="UTF-8"?>',
         '<svg xmlns="http://www.w3.org/2000/svg" width="%.1fmm" height="%.1fmm" viewBox="0 0 %.1f %.1f">' % (W, H, W, H),
         '<rect x="0" y="0" width="%.1f" height="%.1f" fill="#ffffff"/>' % (W, H),
         t(ox, 6.0, "Pull test card - satin columns 1 to 6 mm, each at three pull compensations", 3.4, weight="bold"),
         t(ox, 10.5, "Grey = what the needle stitches (drawn width + 2 x compensation). Black lines = drawn width."),
         t(ox, 14.0, "Sew pull_test_card.dst / .pes, not this drawing. Print at 100 % and check the 50 mm bar."),
         t(ox, 19.5, "Pull compensation per side:", 2.4, weight="bold"),
         '<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" fill="none" stroke="#999999" stroke-width="0.2" stroke-dasharray="1 1"/>'
         % (ox, oy, size[0], size[1]),
         '<path d="M%.2f,%.2f L%.2f,%.2f L%.2f,%.2f Z" fill="none" stroke="#000000" stroke-width="0.25"/>'
         % (ox + 3, oy + 3, ox + 7, oy + 3, ox + 3, oy + 7)]
    for j, p in enumerate(PULLS):
        x = ox + MARGIN + j * (LENGTH + GAP_X) + LENGTH / 2
        o.append(t(x, oy + MARGIN - 3.2, "+ %.2f mm" % p, 2.6, "middle", "bold"))
    for c in cols:
        x0, yc = ox + c["x0"], oy + c["yc"]
        o.append('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" fill="#c9c9c9"/>' % (x0, yc - c["stitched"] / 2, LENGTH, c["stitched"]))
        for s in (-1, 1):
            o.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="#000000" stroke-width="0.12"/>'
                     % (x0, yc + s * c["width"] / 2, x0 + LENGTH, yc + s * c["width"] / 2))
        o.append(t(x0 + LENGTH / 2, yc + c["stitched"] / 2 + 2.2, "stitched %.1f mm" % c["stitched"], 1.9, "middle"))
    for w in WIDTHS:
        c = [k for k in cols if k["width"] == w][0]
        yc, x = oy + c["yc"], ox + MARGIN - 2.0
        for s in (-1, 1):
            o.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="#000000" stroke-width="0.25"/>' % (x - TICK, yc + s * w / 2, x, yc + s * w / 2))
        o.append(t(ox + size[0] + 2.0, yc + 0.9, "drawn %.0f mm    sewn: ______ / ______ / ______ mm" % w, 2.3))
    yb = oy + size[1] + 6.0
    o.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="#000000" stroke-width="0.3"/>' % (ox, yb, ox + 50, yb))
    for x in (0, 10, 20, 30, 40, 50):
        o.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="#000000" stroke-width="0.3"/>' % (ox + x, yb - 1.2, ox + x, yb + 1.2))
    o.append(t(ox + 52, yb + 0.9, "50 mm"))
    o.append(t(ox + 66, yb + 0.9, "Pull per side = (stitched - sewn) / 2"))
    o.append(t(ox, yb + 7.0, "Fabric: ________________   Backing: ________________   Topping: ____________   "
                             "Card direction on the fabric: ____________"))
    o.append("</svg>")
    (HERE / "pull_test_card.svg").write_text("\n".join(o) + "\n")


def preview(bl, size, scale=12):
    img = Image.new("RGB", (int(size[0] * scale), int(size[1] * scale)), (236, 236, 232))
    d = ImageDraw.Draw(img)
    for b in bl:
        d.line([(x * scale, y * scale) for x, y in b], fill=(30, 30, 30), width=max(1, int(0.3 * scale)))
    img.save(HERE / "pull_test_card_preview.png")


def check(bl, cols):
    """Read the DST back and confirm every column's satin stitch length is what the label says."""
    p = pe.read(str(HERE / "pull_test_card.dst"))
    b = p.bounds()
    allp = [q for blk in bl for q in blk]                                # a DST keeps no origin: align the corners
    ox, oy = min(q[0] for q in allp) - b[0] / 10, min(q[1] for q in allp) - b[1] / 10
    pts = [(x / 10 + ox, y / 10 + oy) for x, y, c in p.stitches if c & pe.COMMAND_MASK == pe.STITCH]
    cmds = [c & pe.COMMAND_MASK for _, _, c in p.stitches]
    worst = 0.0
    for c in cols:
        L = [abs(q[1] - r[1]) for q, r in zip(pts, pts[1:])
             if c["x0"] - 0.05 <= q[0] <= c["x1"] + 0.05 and c["x0"] - 0.05 <= r[0] <= c["x1"] + 0.05
             and abs((q[1] + r[1]) / 2 - c["yc"]) < 0.3 and abs(q[0] - r[0]) < 0.35 and abs(q[1] - r[1]) > 0.95 * c["stitched"]]
        med = sorted(L)[len(L) // 2]
        c["dst_stitch_length_mm"], c["dst_satin_stitches"] = round(med, 2), len(L)
        worst = max(worst, abs(med - c["stitched"]))
    return dict(stitches=cmds.count(pe.STITCH), trims=cmds.count(pe.TRIM), colour_changes=cmds.count(pe.COLOR_CHANGE),
                width_mm=round((b[2] - b[0]) / 10, 1), height_mm=round((b[3] - b[1]) / 10, 1),
                worst_length_error_mm=round(worst, 3))


def main():
    bl, cols, size = blocks()
    write_stitches(bl, size)
    write_svg(cols, size)
    preview(bl, size)
    stats = check(bl, cols)
    (HERE / "pull_test_card.json").write_text(json.dumps(dict(card_mm=[round(v, 1) for v in size], file=stats, columns=cols), indent=1))
    print("card %.1f x %.1f mm; stitch file: %s" % (size[0], size[1], stats))
    for w in WIDTHS:
        print("   drawn %.0f mm: " % w + "   ".join("pull %.2f -> stitched %.2f (DST %.2f, %d stitches)" % (
            c["pull"], c["stitched"], c["dst_stitch_length_mm"], c["dst_satin_stitches"]) for c in cols if c["width"] == w))


if __name__ == "__main__":
    main()
