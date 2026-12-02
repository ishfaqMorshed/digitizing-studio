"""Reviewer's crash-guard and split_long unit checks.   .venv/bin/python diag/review-foundation/guard_review.py

A. build_pattern with a one-point block (the web app calls build_pattern on the stored plan).
B. digitize() on the bull with a block that clean_block shrinks to one point injected after
   link_blocks (in memory, by wrapping link_blocks; the engine file is not touched): (1) appended to
   every pass, (2) the first pass made of that block only.
C. Fuzz: 40 random cards of tiny dots and short hairlines (the shapes most likely to give very short
   blocks), baseline and p1, any exception reported.
D. split_long called directly: long stitches of 7 ... 30 mm in zigzag columns, mixed lengths, a turn of
   90 degrees inside one block; longest part, part count, neighbour offsets across the column."""
import json
import math
import random
import sys
import traceback
from pathlib import Path

import numpy as np
import pyembroidery as pe

sys.path.insert(0, str(Path(__file__).parent))
from rev_common import ROOT, HERE, load_engine

OUT = HERE / "guard"
OUT.mkdir(exist_ok=True)


def A(eng, name):
    seq = [((0, 0, 0), "black", [[(1.0, 1.0)], [(0.0, 0.0), (2.0, 0.0), (2.0, 2.0)]]), ((255, 0, 0), "red", [[(5.0, 5.0)]])]
    try:
        pat = eng.build_pattern(seq, (0, 0))
        cmds = [s[2] & pe.COMMAND_MASK for s in pat.stitches]
        return "ok: %d stitches, %d trims, %d colour changes" % (cmds.count(pe.STITCH), cmds.count(pe.TRIM), cmds.count(pe.COLOR_CHANGE))
    except Exception as e:
        return "CRASH %s: %s" % (type(e).__name__, e)


def B(engine, mode):
    eng = load_engine(engine, "guard_" + mode)
    orig = eng.link_blocks
    state = dict(n=0)

    def link_blocks(blocks, own, cover):
        res = orig(blocks, own, cover)
        state["n"] += 1
        p = res[0][0] if res else (10.0, 10.0)
        tiny = [p, (p[0] + 0.02, p[1])]              # two points 0.02 mm apart: clean_block returns one point
        assert len(eng.clean_block(tiny)) == 1
        if mode == "append":
            return res + [tiny]
        return [tiny] if state["n"] == 1 else res    # "only": the first pass is nothing but the tiny block

    eng.link_blocks = link_blocks
    try:
        sheet = eng.digitize(str(ROOT / "samples/bull_input.png"), str(OUT / ("bull_" + mode)), width_mm=67, machine="Tajima", placement="left-chest")
        plan = json.loads((OUT / ("bull_%s_stitches.json" % mode)).read_text())
        short = sum(1 for c in plan["colours"] for b in c["blocks"] if len(b) < 2)
        # the app's round trip
        seq = [(tuple(c["rgb"]), c["name"], [[tuple(p) for p in b] for b in c["blocks"]]) for c in plan["colours"]]
        pat = eng.build_pattern(seq, tuple(plan["centre"]))
        return "ok: passes %d, colour changes %d, trims %d, blocks under 2 points in plan %d, colours on worksheet %d" % (
            len(plan["colours"]), sheet["colour_changes"], sheet["trims"], short, len(sheet["colours"]))
    except Exception as e:
        return "CRASH %s: %s" % (type(e).__name__, e)


def C(engines, n=40, seed=7):
    rnd = random.Random(seed)
    cards = []
    for i in range(n):
        els = []
        for _ in range(rnd.randint(3, 14)):
            col = rnd.choice(["#000000", "#d01010", "#1040c0"])
            x, y = rnd.uniform(3, 27), rnd.uniform(3, 27)
            if rnd.random() < 0.5:
                els.append('<circle cx="%.2f" cy="%.2f" r="%.2f" fill="%s"/>' % (x, y, rnd.uniform(0.25, 1.4), col))
            else:
                a, L = rnd.uniform(0, math.pi), rnd.uniform(0.4, 6.0)
                els.append('<path d="M%.2f %.2f L%.2f %.2f" fill="none" stroke="%s" stroke-width="%.2f"/>'
                           % (x, y, x + L * math.cos(a), y + L * math.sin(a), col, rnd.uniform(0.3, 1.3)))
        p = OUT / ("fuzz_%02d.svg" % i)
        p.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="30mm" height="30mm" viewBox="0 0 30 30">\n%s\n</svg>' % "\n".join(els))
        cards.append(p)
    res = {}
    for name, path in engines:
        eng = load_engine(path, "fuzz_" + name)
        bad, one, over = [], 0, 0
        for p in cards:
            for fabric, bold in (("pique", 0.0), ("fleece", 0.3)):
                try:
                    eng.digitize(str(p), str(OUT / "fz" / name / p.stem), fabric=fabric, machine="Tajima", bold=bold)
                    plan = json.loads((OUT / "fz" / name / (p.stem + "_stitches.json")).read_text())
                    for c in plan["colours"]:
                        for b in c["blocks"]:
                            one += len(b) < 2
                            a = np.array(b)
                            if len(a) > 1:
                                over += int((np.hypot(*np.diff(a, axis=0).T) > 6.83).sum())
                except BaseException as e:
                    tb = traceback.extract_tb(sys.exc_info()[2])[-1]
                    bad.append("%s %s bold %.1f: %s: %s (in %s line %d)" % (p.name, fabric, bold, type(e).__name__, e, tb.name, tb.lineno))
        res[name] = (len(cards) * 2, bad, one, over)
    return res


def D(eng):
    out = []
    S = eng.SPLIT_LEN
    for L in (6.79, 6.81, 7.0, 8.0, 9.5, 10.9, 11.0, 12.0, 14.0, 16.4, 16.5, 20.0, 21.9, 22.0, 30.0):
        # a satin column of 12 stitches across x, advancing 0.2 mm in y
        pts = [((0.0 if i % 2 == 0 else L), 0.2 * i) for i in range(13)]
        sp = eng.split_long(pts)
        a = np.array(sp)
        seg = np.hypot(*np.diff(a, axis=0).T)
        # inserted points per original stitch
        orig = {tuple(p) for p in pts}
        ins = [p for p in sp if tuple(p) not in orig]
        per = (len(sp) - len(pts)) / 12
        # neighbour check: points of stitch i against points of stitch i+1, absolute x
        rows = {}
        for x, y in ins:
            rows.setdefault(round(min(range(12), key=lambda i: abs((0.2 * i + 0.1) - y))), []).append(x)
        offs = [min(abs(x1 - x2) for x1 in rows[i] for x2 in rows[i + 1]) / L * 100 for i in range(11) if i in rows and i + 1 in rows]
        out.append("  stitch %5.2f mm: parts per stitch %.0f, longest part %.2f mm, smallest neighbour offset %s"
                   % (L, per + 1, seg.max(), "%.1f %% of width" % min(offs) if offs else "-"))
    # only every other stitch is long (a slanted column)
    pts = []
    for i in range(13):
        pts.append((0.0 if i % 2 == 0 else (7.2 if i % 4 == 1 else 6.6), 0.2 * i))
    sp = eng.split_long(pts); orig = {tuple(p) for p in pts}
    xs = [round(p[0], 2) for p in sp if tuple(p) not in orig]
    out.append("  alternating 7.2 / 6.6 mm stitches: split x positions %s" % xs)
    # two columns at right angles in one block
    pts = [((0.0 if i % 2 == 0 else 8.0), 0.2 * i) for i in range(6)] + [(20 + 0.2 * i, (0.0 if i % 2 == 0 else 8.0)) for i in range(6)]
    sp = eng.split_long(pts); orig = {tuple(p) for p in pts}
    out.append("  column across x then column across y: inserted %s" % [(round(p[0], 2), round(p[1], 2)) for p in sp if tuple(p) not in orig])
    out.append("  input list unchanged by the call: %s ; short block of 2 points returned as is: %s"
               % (pts == [((0.0 if i % 2 == 0 else 8.0), 0.2 * i) for i in range(6)] + [(20 + 0.2 * i, (0.0 if i % 2 == 0 else 8.0)) for i in range(6)],
                  eng.split_long([(0, 0), (1, 0)]) == [(0, 0), (1, 0)]))
    return out


if __name__ == "__main__":
    B_, N_ = ROOT / "engines/baseline", ROOT / "engines/p1-foundation"
    base, p1 = load_engine(B_, "g_base"), load_engine(N_, "g_p1")
    print("A. build_pattern with one-point blocks:\n   baseline: %s\n   p1:       %s" % (A(base, "baseline"), A(p1, "p1")))
    print("B. digitize(bull) with an injected block that clean_block shrinks to one point")
    for mode in ("append", "only"):
        print("   %-6s baseline: %s" % (mode, B(B_, mode)))
        print("   %-6s p1:       %s" % (mode, B(N_, mode)))
    print("C. fuzz, tiny dots and short hairlines")
    for name, (n, bad, one, over) in C([("baseline", B_), ("p1", N_)]).items():
        print("   %-8s %d runs, %d exceptions, %d blocks under 2 points, %d plan stitches over 6.83 mm" % (name, n, len(bad), one, over))
        for b in bad[:8]:
            print("      " + b)
    print("D. split_long unit checks (p1)")
    print("\n".join(D(p1)))
