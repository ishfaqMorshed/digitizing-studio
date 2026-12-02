"""What each rule contributes: the deliverable against the baseline, the plan's prototypes ported unchanged,
and single-change variants of the deliverable (built by build_engine.py --ablations).
Columns: label maps of the three benchmark sources bit-identical to baseline; degraded saints copies with
all seven inks (of 12); synthetic design/variant combinations failing (of 56) and which."""
import sys, os, json, io, contextlib; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from p1b_common import *
import synth_test as st
ENG = [("baseline", "engines/baseline"), ("plan prototypes, ported unchanged", "diag/p1b/eng/plan_port"), ("DELIVERABLE p1b-palette", "engines/p1b-palette"),
       ("  with the plan's 15 RGB floor", "diag/p1b/eng/euclid15"), ("  without nearest-sibling order", "diag/p1b/eng/first_match"),
       ("  shade of any larger colour", "diag/p1b/eng/shade_anywhere"), ("  without the soft-edge rule", "diag/p1b/eng/no_soft_edge"),
       ("  specks vote in the ring", "diag/p1b/eng/specks_vote"), ("  two blend parents only", "diag/p1b/eng/two_parents"),
       ("  shade radius 40 (plan)", "diag/p1b/eng/shade40"), ("  step measured from the seed only", "diag/p1b/eng/seed_only")]
INKS = [(0, 0, 0), (206, 206, 206), (234, 1, 12), (253, 190, 12), (254, 160, 11), (101, 101, 100), (255, 233, 179)]
V = ROOT/"diag/vector/variants"
base = load("engines/baseline")
src = [base.load_image(str(ROOT/p)) for p in ("samples/saints_input.png", "samples/bull_input.png", "samples/frog_input.webp")]
ref = [base.separate_colours(*s) for s in src]
copies = [base.load_image(str(ROOT/"samples/saints_input.png"))] + [base.load_image(str(V/f)) for f in sorted(os.listdir(V))]
for name, path in ENG:
    dg = load(path)
    same = sum(bool(a.shape == b.shape and (a == b).all() and np.array_equal(pa, pb)) for (a, pa), (b, pb) in zip(ref, (dg.separate_colours(*s) for s in src)))
    good = 0
    for rgb, alpha in copies:
        lab, pal = dg.separate_colours(rgb, alpha); u = used(lab, pal)
        own = [min(u, key=lambda k: np.linalg.norm(pal[k] - np.array(c, float))) for c in INKS]
        good += len(set(own)) == 7 and all(np.linalg.norm(pal[k] - np.array(c, float)) <= 14 for k, c in zip(own, INKS))
    fails = {}
    for d in st.META:
        for v, suf in st.VARIANTS:
            n, why, _ = st.evaluate(dg, d, suf)
            if why: fails.setdefault(d, []).append(v)
    nf = sum(len(v) for v in fails.values())
    print("%-36s identical %d/3   saints copies %2d/12   synthetic fails %2d/%d: %s" % (
        name, same, good, nf, len(st.META)*len(st.VARIANTS), ", ".join("%s(%d)" % (d, len(v)) for d, v in fails.items())), flush=True)
