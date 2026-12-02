"""Pull acceptance check: median overshoot per side by drawn-width bin, engine bull.dst against the
hand-digitized bull, measured by the UNCHANGED measure() of diag/lead/hand_pull.py.

    python diag/p1/pull_check.py out/bench/p1-foundation/bull.dst [more.dst ...]

diag/lead/hand_pull.py has a fixed file list and runs on import, so this script executes that file's
source up to its file list (the measure function, byte for byte) and calls it with other paths; its
printed lines are parsed. Run from the workspace root (hand_pull.py imports the root digitize.py and
analyze_dst.py). Acceptance: |engine median - hand median| <= 0.06 mm in every bin 0.7 ... 4.5 mm.
Table 1 is that check exactly as specified. Table 2 repeats it on comparable stitches only (see
like_for_like); it is extra evidence, not a replacement for table 1."""
import contextlib, io, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
SRC = (ROOT / "diag/lead/hand_pull.py").read_text()
SRC = SRC[:SRC.index("for path, label in")]            # everything except the hard-coded file list
NS = {}
exec(compile(SRC, "diag/lead/hand_pull.py", "exec"), NS)
LINE = re.compile(r"drawn ([\d.]+)-([\d.]+) mm: n=\s*(\d+)(?:\s+stitched median ([\d.]+)\s+overshoot per side p25/median/p75 = "
                  r"([+-][\d.]+) / ([+-][\d.]+) / ([+-][\d.]+))?")
TOL = 0.06                                             # mm, from the track brief
CHECKED = [(0.7, 1.0), (1.0, 1.2), (1.2, 1.5), (1.5, 2.0), (2.0, 3.0), (3.0, 4.5)]


def measure(path):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        NS["measure"](str(path), "x")
    out = {}
    for m in LINE.finditer(buf.getvalue()):
        lo, hi, n = float(m.group(1)), float(m.group(2)), int(m.group(3))
        out[(lo, hi)] = dict(n=n, stitched=float(m.group(4)) if m.group(4) else None,
                             p25=float(m.group(5)) if m.group(5) else None,
                             med=float(m.group(6)) if m.group(6) else None,
                             p75=float(m.group(7)) if m.group(7) else None)
    return out


def like_for_like(path):
    """Second table, engine-independent: the same geometry as hand_pull.measure (re-implemented in
    diag/p1/pull_sources.py and checked here against the printed numbers), but only stitches that
    span at least SPAN of the drawn extent they are compared with. A stitch much shorter than the
    shape it lies in is not that shape's satin column (tie stitches, underlay rows, a line crossing
    a wider area of its own colour), so its 'overshoot' says nothing about pull compensation. The
    filter is applied to the hand file and to the engine file alike."""
    import numpy as np
    import pull_sources as PS
    rows = PS.measure(path)
    out = {}
    for lo, hi in PS.BINS:
        a = np.array([(d, l) for d, l, _ in rows if lo <= d < hi]).reshape(-1, 2)
        sp = a[a[:, 1] >= SPAN * a[:, 0]]
        out[(lo, hi)] = dict(n_all=len(a), med_all=float(np.median((a[:, 1] - a[:, 0]) / 2)) if len(a) >= 15 else None,
                             n=len(sp), med=float(np.median((sp[:, 1] - sp[:, 0]) / 2)) if len(sp) >= 15 else None)
    return out


SPAN = 0.8           # a stitch must cover this share of the drawn extent to count as that shape's column

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).parent))
    hand = measure(ROOT / "samples/manual_bull/bull_manual.dst")
    hand2 = like_for_like(ROOT / "samples/manual_bull/bull_manual.dst")
    for path in sys.argv[1:]:
        eng = measure(path)
        print("\n%s" % path)
        print("  1. AS SPECIFIED: diag/lead/hand_pull.py, every stitch it classifies as satin")
        print("  drawn mm    hand n  stitched  median |  engine n  stitched  p25    median  p75  |  diff   check (<= %.2f)" % TOL)
        ok_all = True
        for b in hand:
            h, e = hand[b], eng.get(b, dict(n=0, med=None, stitched=None, p25=None, p75=None))
            if h["med"] is None or e["med"] is None:
                print("  %.1f-%.1f   %6d   -                 |  %6d   too few stitches" % (b[0], b[1], h["n"], e["n"]))
                ok_all &= b not in CHECKED
                continue
            d = e["med"] - h["med"]
            flag = ("PASS" if abs(d) <= TOL + 1e-9 else "FAIL") if b in CHECKED else "(not in the check)"
            ok_all &= flag != "FAIL"
            print("  %.1f-%.1f   %6d   %5.2f    %+.2f  |  %6d   %5.2f    %+.2f  %+.2f   %+.2f |  %+.2f  %s"
                  % (b[0], b[1], h["n"], h["stitched"], h["med"], e["n"], e["stitched"], e["p25"], e["med"], e["p75"], d, flag))
        print("  => %s" % ("ALL CHECKED BINS PASS" if ok_all else "AT LEAST ONE BIN FAILS"))
        eng2 = like_for_like(path)
        same = all(eng2[b]["n_all"] == eng[b]["n"] and (eng[b]["med"] is None or abs(eng2[b]["med_all"] - eng[b]["med"]) < 0.006) for b in eng)
        print("  2. LIKE FOR LIKE: same measurement (re-implementation agrees with table 1: %s), unrounded, and only stitches"
              " spanning >= %d%% of the drawn extent, hand file and engine alike" % ("yes" if same else "NO", 100 * SPAN))
        print("  drawn mm    hand: all -> spanning (n)      |  engine: all -> spanning (n)      |  diff (spanning)  check")
        ok2 = True
        for b in hand2:
            h, e = hand2[b], eng2[b]
            if h["med"] is None or e["med"] is None:
                print("  %.1f-%.1f   %s -> too few (n=%d) | %s -> too few (n=%d)" % (b[0], b[1], "%+.3f" % h["med_all"] if h["med_all"] is not None else "-", h["n"],
                                                                              "%+.3f" % e["med_all"] if e["med_all"] is not None else "-", e["n"]))
                ok2 &= b not in CHECKED
                continue
            d = e["med"] - h["med"]
            flag = ("PASS" if abs(d) <= TOL + 1e-9 else "FAIL") if b in CHECKED else "(not in the check)"
            ok2 &= flag != "FAIL"
            print("  %.1f-%.1f   %+.3f -> %+.3f (n=%4d of %4d)  |  %+.3f -> %+.3f (n=%4d of %4d)  |  %+.3f           %s"
                  % (b[0], b[1], h["med_all"], h["med"], h["n"], h["n_all"], e["med_all"], e["med"], e["n"], e["n_all"], d, flag))
        print("  => %s" % ("ALL CHECKED BINS PASS" if ok2 else "AT LEAST ONE BIN FAILS"))
