#!/usr/bin/env python3
"""Old ruler (out/h2h/metrics.json) and corrected ruler (out/h2h/x-vruler/metrics2.json) side by side.

    .venv/bin/python diag/h2h/vruler/table2.py            -> prints, and writes out/h2h/x-vruler/table2.txt

'better on' = Studio | Digitizer | level, over the 16 designs both tools ran (muuu_c12 is Digitizer only).
A difference smaller than the 'level' band of a number counts as level (the band is what the synthetic tests
show the corrected ruler cannot tell apart).
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OLD = json.loads((ROOT / "out/h2h/metrics.json").read_text())
NEW = json.loads((ROOT / "out/h2h/x-vruler/metrics2.json").read_text())
NAMES = [n for n in OLD if "ours" in OLD[n] and "theirs" in OLD[n]]
out = []


def P(s=""):
    print(s)
    out.append(s)


def wins(M, key, band=0.0, lower=True):
    w = [0, 0, 0]
    for n in NAMES:
        a, b = M.get(n, {}).get("ours", {}).get(key), M.get(n, {}).get("theirs", {}).get(key)
        if a is None or b is None:
            continue
        d = (a - b) if lower else (b - a)
        w[2 if abs(d) <= band else 0 if d < 0 else 1] += 1
    return "%2d | %2d | %2d" % tuple(w)


ROWS = [  # label, old key, new keys [(label, key, band)]
    ("EDGE SMOOTHNESS (statement 1)", "edge_wobble_mm", 0.0, [("wobble, 0.30 mm thread", "edge_wobble_mm", 0.003), ("wobble, 0.11 mm line (the lead's drawing)", "edge_wobble_mm_thin", 0.003),
                                                           ("wobble, 0.39 mm thread", "edge_wobble_mm_fat", 0.003), ("wobble against the artwork edge, 0.30", "edge_wobble_art_mm", 0.003),
                                                           ("worst 5 % of outline (p95), 0.30", "edge_wobble_p95_mm", 0.005)]),
    ("EDGE ACCURACY (statement 2)", "edge_scatter_mm", 0.0, [("spread after size/position/allowance fit, 0.30", "edge_dev_mm", 0.02), ("the same, 0.11 mm line", "edge_dev_mm_thin", 0.02),
                                                         ("the same, 0.39 mm thread", "edge_dev_mm_fat", 0.02), ("95 % within, after fit, 0.30", "edge_dev_p95_mm", 0.03),
                                                         ("95 % within, 0.11 mm line", "edge_dev_p95_mm_thin", 0.03), ("spread on the stored frame (lead's number, no grid step), 0.30", "edge_scatter_mm", 0.02),
                                                         ("spread on the stored frame, 0.11 mm line", "edge_scatter_mm_thin", 0.02)]),
    ("ARTWORK LEFT BARE (statement 3a)", "bare_pct", 0.0, [("bare, 0.30 mm thread", "bare_pct", 0.1), ("bare, 0.11 mm line", "bare_pct_thin", 0.1), ("bare, 0.39 mm thread", "bare_pct_fat", 0.1),
                                                         ("bare patches at least 0.6 mm wide, 0.30", "bare_core_pct", 0.05), ("the same, 0.11 mm line", "bare_core_pct_thin", 0.05)]),
    ("ARTWORK EDGES LOST (statement 3b)", "edge_lost_pct", 0.0, [("lost, of that colour, 0.30", "edge_lost_pct", 0.3), ("lost, of that colour, 0.11 mm line", "edge_lost_pct_thin", 0.3),
                                                               ("lost, no stitched edge of ANY colour, 0.30", "edge_lost_any_pct", 0.3)]),
    ("COLOUR ERROR IN ARTWORK COLOURS (statement 4)", "colour_err_art", 0.0, [("whole design at viewing distance, 0.30", "colour_err_art", 0.3), ("the same, 0.11 mm line", "colour_err_art_thin", 0.3),
                                                                             ("inside flat colour areas only (colour choice alone)", "colour_core", 0.3), ("area in a thread that stands for another colour", "wrong_colour_pct", 0.2)]),
    ("SHORT STITCHES (statement 5)", "short_stitch_pct", 0.0, [("under 0.5 mm, own DST reader", "short_stitch_pct", 0.0)]),
    ("INVENTED EDGES", "edge_extra_pct", 0.0, [("stitched edge with no artwork edge within 1 mm", "edge_extra_pct", 0.2)]),
    ("TRIMS", "trims", 0.0, [("trims, own DST reader", "trims", 0.0)]),
]

P("BETTER ON HOW MANY OF %d  (Studio | Digitizer | level)" % len(NAMES))
P("%-52s %-14s   %s" % ("", "old ruler", "corrected ruler"))
for label, okey, oband, news in ROWS:
    P("%-52s %-14s" % (label, wins(OLD, okey, oband) + "  [" + okey + "]"))
    for nl, nk, band in news:
        P("    %-62s %s   (level within %s)" % (nl, wins(NEW, nk, band), band))
P()


def table(title, cols, sides=("ours", "theirs")):
    P(title)
    P("%-12s" % "design" + "".join("%-17s" % c[1] for c in cols))
    for n in OLD:
        if n not in NEW:
            continue
        row = "%-12s" % n
        for key, _ in cols:
            v = [NEW[n].get(s, {}).get(key) for s in sides]
            row += "%-17s" % " | ".join("-" if x is None else ("%g" % x) for x in v)
        P(row)
    P()


table("PER DESIGN, CORRECTED RULER (Studio | Digitizer); thread 0.30 mm unless marked", [
    ("edge_wobble_mm", "wobble mm"), ("edge_wobble_mm_thin", "wobble thin"), ("edge_wobble_art_mm", "wobble v. art"), ("edge_dev_mm", "accuracy mm"), ("edge_dev_p95_mm", "acc. 95% mm"),
    ("edge_fit_offset_mm", "allowance mm"), ("edge_lost_pct", "edges lost %"), ("edge_lost_any_pct", "lost any %"), ("edge_extra_pct", "extra %")])
table("PER DESIGN, CORRECTED RULER (Studio | Digitizer), continued", [
    ("bare_pct", "bare %"), ("bare_core_pct", "bare >=0.6mm %"), ("bare_pct_thin", "bare thin %"), ("encl_page_stitched_pct", "encl.page sewn%"), ("colour_err_art", "colour err"),
    ("colour_core", "colour core"), ("wrong_colour_pct", "wrong colour %"), ("short_stitch_pct", "short st. %"), ("stitches", "stitches"), ("trims", "trims")])
P("OLD RULER, the columns the six statements rest on (Studio | Digitizer)")
P("%-12s" % "design" + "".join("%-17s" % c for c in ("wobble", "scatter", "bare %", "lost %", "colour_err_art", "short st. %")))
for n in OLD:
    row = "%-12s" % n
    for key in ("edge_wobble_mm", "edge_scatter_mm", "bare_pct", "edge_lost_pct", "colour_err_art", "short_stitch_pct"):
        v = [OLD[n].get(s, {}).get(key) for s in ("ours", "theirs")]
        row += "%-17s" % " | ".join("-" if x is None else ("%g" % x) for x in v)
    P(row)
P()
if "hand" in NEW.get("bull", {}):
    P("THE BULL: Studio | Digitizer | hand-digitized")
    for key in ("edge_wobble_mm", "edge_wobble_mm_thin", "edge_wobble_mm_fat", "edge_wobble_art_mm", "edge_wobble_p95_mm", "edge_dev_mm", "edge_dev_p95_mm", "edge_fit_offset_mm", "edge_lost_pct", "edge_lost_any_pct",
                "edge_extra_pct", "bare_pct", "bare_core_pct", "colour_err_art", "colour_core", "short_stitch_pct", "short_stitch_plan_pct", "short_under_03_pct", "stitches", "trims", "thread_cuts", "colour_changes", "satin_pct",
                "longest_stitch_mm", "fit_scale"):
        P("  %-24s %s" % (key, " | ".join(str(NEW["bull"].get(s, {}).get(key)) for s in ("ours", "theirs", "hand"))))
    P("  old ruler edge_wobble_mm %s" % " | ".join(str(OLD["bull"].get(s, {}).get("edge_wobble_mm")) for s in ("ours", "theirs", "hand")))
(ROOT / "out/h2h/x-vruler/table2.txt").write_text("\n".join(out) + "\n")
