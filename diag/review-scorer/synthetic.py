"""Reviewer's synthetic tests of qa.py's measurements: known answers, built here.
Run from the workspace root:  .venv/bin/python diag/review-scorer/synthetic.py"""
import json, math, sys, tempfile
from pathlib import Path
import numpy as np
import cv2
import pyembroidery as pe
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import qa, bench
ref = bench.load_module(bench.REF / "digitize.py", "digitize_ref")
P = ref.PPM
OUT = Path(__file__).resolve().parent
PAL = [(200, 0, 0), (0, 0, 200), (0, 0, 0)]


def bar_mask(shape, c, ang, length, width):
    """Pixels of a straight bar centred on c (mm), direction ang (deg), exact analytic test."""
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    x, y = (xx + 0.0) / P - c[0], (yy + 0.0) / P - c[1]
    ca, sa = math.cos(math.radians(ang)), math.sin(math.radians(ang))
    along, across = x * ca + y * sa, -x * sa + y * ca
    return (np.abs(along) <= length / 2) & (np.abs(across) <= width / 2)


def satin(c, ang, length, stitch_len, spacing=0.4, split=None):
    ca, sa = math.cos(math.radians(ang)), math.sin(math.radians(ang))
    d, n = np.array([ca, sa]), np.array([-sa, ca])
    pts = []
    m = int(length / spacing)
    for i in range(m + 1):
        s = -length / 2 + i * spacing
        side = 1 if i % 2 == 0 else -1
        p = np.array(c) + d * s + n * side * stitch_len / 2
        if split and pts:
            q = np.array(pts[-1])
            pts.append(tuple(q + (p - q) * split[i % len(split)]))
        pts.append(tuple(p))
    return [list(map(float, p)) for p in pts]


print("=== A. PULL: straight satin columns of known width and known overshoot per side")
print("    (drawn bar w mm at angle a; stitches w + 2c long, 0.4 mm apart). qa.py should read +c.")
for c_true in (0.0, 0.13, 0.40):
    for ang in (0, 30, 45):
        row = []
        for w in (0.5, 0.85, 1.1, 1.35, 1.75, 2.5, 3.7, 5.5):
            shape = (int(40 * P), int(40 * P))
            lab = np.full(shape, -1, np.int32)
            lab[bar_mask(shape, (20, 20), ang, 24, w)] = 0
            seq = [dict(rgb=PAL[0], blocks=[satin((20, 20), ang, 22, w + 2 * c_true)])]
            plan = qa.Plan(seq, np.zeros(2), PAL)
            t = qa.pull_from_plan(lab, plan, P)
            b = [x for x in t["bins"] if x["n"]]
            row.append("%s" % ("%+.2f" % b[0]["over_median"] if b and "over_median" in b[0] else "none(n=%d of %d)" % (sum(x["n"] for x in t["bins"]), (len(seq[0]["blocks"][0]) - 1))))
        print("    true %+.2f  angle %2d:  %s" % (c_true, ang, "  ".join(row)))

print("\n=== B. PULL: does the table survive the stitch changes the plan asks for?")
shape = (int(40 * P), int(40 * P))
for label, w, kw in (("spacing 0.40 (baseline density), 2.5 mm", 2.5, dict(spacing=0.40)),
                     ("spacing 0.30 (denser), 2.5 mm", 2.5, dict(spacing=0.30)),
                     ("spacing 0.55 (more open narrow column), 1.1 mm", 1.1, dict(spacing=0.55)),
                     ("spacing 0.70 (open), 1.1 mm", 1.1, dict(spacing=0.70)),
                     ("split stitch at 38/50/62 %% (plan package 1 step 5), 5.5 mm", 5.5, dict(spacing=0.40, split=(0.38, 0.5, 0.62)))):
    lab = np.full(shape, -1, np.int32)
    lab[bar_mask(shape, (20, 20), 0, 24, w)] = 0
    blk = satin((20, 20), 0, 22, w + 0.26, **kw)
    plan = qa.Plan([dict(rgb=PAL[0], blocks=[blk])], np.zeros(2), PAL)
    t = qa.pull_from_plan(lab, plan, P)
    kinds = np.bincount(plan.kind, minlength=3)
    print("    %-62s stitches %4d -> run/satin/fill %s, dense satin %d, measured %d, median %s" % (
        label, len(blk) - 1, kinds.tolist(), int(((plan.kind == 1) & plan.dense).sum()), t["satin_stitches"],
        [x.get("over_median") for x in t["bins"] if x["n"] >= qa.PULL_MIN_N]))

print("\n=== C. REAL THREAD CUTS on hand-built DST files")


def write(cmds, name):
    pat = pe.EmbPattern()
    for c in cmds:
        if c[0] == "s":
            for x, y in c[1]:
                pat.add_stitch_absolute(pe.STITCH, x * 10, y * 10)
        elif c[0] == "t":
            pat.add_command(pe.TRIM)
        elif c[0] == "c":
            pat.add_command(pe.COLOR_CHANGE)
        elif c[0] == "j":
            pat.add_stitch_absolute(pe.JUMP, c[1][0] * 10, c[1][1] * 10)
    pat.add_command(pe.END)
    p = OUT / name
    pe.write_dst(pat, str(p))
    return p


line = lambda x0, y0: [(x0 + i * 0.3, y0) for i in range(20)]
tests = [
    ("sew, TRIM, COLOUR, sew, end                     (2 real cuts)", [("s", line(0, 0)), ("t",), ("c",), ("s", line(0, 5))], 2),
    ("sew, COLOUR (no trim, hand style), sew, end     (2)", [("s", line(0, 0)), ("c",), ("s", line(0, 5))], 2),
    ("sew, TRIM, sew, TRIM, COLOUR, sew, TRIM, end    (3)", [("s", line(0, 0)), ("t",), ("s", line(0, 5)), ("t",), ("c",), ("s", line(0, 9)), ("t",)], 3),
    ("sew, 30 mm jump with no trim command, sew, end  (machine trims on the jump run: 2)", [("s", line(0, 0)), ("j", (30, 3)), ("s", line(30, 3))], 2),
    ("sew, 5 mm jump with no trim command, sew, end   (1 cut, 5 mm of untrimmed jump)", [("s", line(0, 0)), ("j", (10.7, 0)), ("s", line(10.7, 0))], 1),
]
for label, cmds, want in tests:
    p = write(cmds, "syn_cut.dst")
    r = qa.dst_cuts(p)
    print("    %-82s got cuts %d trims %d cc %d untrimmed %.1f mm  %s" % (label, r["real_cuts"], r["trims"], r["colour_changes"], r["untrimmed_jump_mm"],
                                                                         "ok" if r["real_cuts"] == want else "DIFFERS (want %d)" % want))

print("\n=== D. EXPOSED CONNECTORS: left half red artwork, right half blue artwork, 20 x 20 mm each")
shape = (int(30 * P), int(50 * P))
lab = np.full(shape, -1, np.int32)
lab[int(5 * P):int(25 * P), int(5 * P):int(25 * P)] = 0
lab[int(5 * P):int(25 * P), int(25 * P):int(45 * P)] = 1


def tatami(x0, x1, y0, y1, sp=0.4, sl=3.5):
    pts = []
    y = y0
    i = 0
    while y <= y1:
        xs = np.arange(x0, x1 + 1e-6, sl)
        if xs[-1] < x1:
            xs = np.append(xs, x1)
        if i % 2:
            xs = xs[::-1]
        pts += [(float(x), float(y)) for x in xs]
        y += sp
        i += 1
    return pts


red_fill, blue_fill = tatami(5, 25, 5, 25), tatami(25, 45, 5, 25)
run = lambda x0, x1, y: [(float(x), float(y)) for x in np.arange(x0, x1 + 1e-6, 2.0)]
cases = [
    ("red fill, blue fill, then a red run 10 mm into blue (uncovered)        want about 9.7 mm",
     [dict(rgb=PAL[0], blocks=[red_fill]), dict(rgb=PAL[1], blocks=[blue_fill]), dict(rgb=PAL[0], blocks=[run(25, 35, 15)])]),
    ("red fill + the same red run first, blue fill after (covered)           want 0",
     [dict(rgb=PAL[0], blocks=[red_fill, run(25, 35, 15)]), dict(rgb=PAL[1], blocks=[blue_fill])]),
    ("red fill, blue fill, red run 10 mm over bare fabric outside the design want about 10 mm",
     [dict(rgb=PAL[0], blocks=[red_fill]), dict(rgb=PAL[1], blocks=[blue_fill]), dict(rgb=PAL[0], blocks=[run(10, 20, 2)])]),
    ("as the first, but the connector is ONE 10 mm stitch (a float)          want about 9.7 mm",
     [dict(rgb=PAL[0], blocks=[red_fill]), dict(rgb=PAL[1], blocks=[blue_fill]), dict(rgb=PAL[0], blocks=[[(25.0, 15.0), (35.0, 15.0)]])]),
    ("as the first, but the connector is a 0.6 mm wide zigzag (narrow satin) want: still thread on blue",
     [dict(rgb=PAL[0], blocks=[red_fill]), dict(rgb=PAL[1], blocks=[blue_fill]), dict(rgb=PAL[0], blocks=[satin((30, 15), 0, 10, 0.6)])]),
    ("as the first, but the connector is sewn twice, there and back          want about 9.7 mm (one line)",
     [dict(rgb=PAL[0], blocks=[red_fill]), dict(rgb=PAL[1], blocks=[blue_fill]), dict(rgb=PAL[0], blocks=[run(25, 35, 15) + run(25, 35, 15)[::-1]])]),
]
for label, seq in cases:
    plan = qa.Plan(seq, np.zeros(2), PAL)
    sm = qa.stitch_sim(lab.shape, plan, P)
    c = qa.connectors(lab, plan, sm, PAL, P, ref, (0, 0))
    top = bench.simulate(lab.shape, seq, np.zeros(2), PAL, P)
    oo = qa.own_on_top(lab, top, PAL, P, ref)
    print("    %-96s exposed %.1f mm   (red thread on other colours, number 1: %.1f mm2)" % (label, c["exposed_mm"], oo[0]["thread_on_other_colours_mm2"]))

print("\n=== E. DIRECTIONS: one 20 x 20 mm region")
lab = np.full(shape, -1, np.int32)
lab[int(5 * P):int(25 * P), int(5 * P):int(25 * P)] = 0
for label, blocks in (("tatami, one angle                      want 1", [tatami(5, 25, 5, 25)]),
                      ("two tatami halves at 0 and 90 degrees  want 2", [tatami(5, 15, 5, 25), [(y, x) for x, y in tatami(5, 25, 15, 25)]]),
                      ):
    seq = [dict(rgb=PAL[0], blocks=blocks)]
    plan = qa.Plan(seq, np.zeros(2), PAL)
    sm = qa.stitch_sim(lab.shape, plan, P)
    d = qa.directions(lab, plan, sm, PAL, P, ref, (0, 0))
    rows = d["all"] + d["large_regions"]
    print("    %-46s got %s" % (label, [(r["directions"], r["angles_deg"], r["main_share"]) for r in rows]))
