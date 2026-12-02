"""Build engines/p1b-palette/digitize.py from engines/baseline/digitize.py by replacing detect_palette and
merge_fringe_colours (everything between 'def detect_palette(' and 'def separate_colours(') with
diag/p1b/palette_block.py.  Nothing else in the engine is touched (checked by the diff at the end).

With --ablations it also writes single-change variants of the block to diag/p1b/eng/<name>/digitize.py,
used only to show what each rule contributes; they are not deliverables."""
import sys, difflib
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
src = (ROOT/"engines/baseline/digitize.py").read_text()
a, b = src.index("def detect_palette("), src.index("def separate_colours(")


def build(block, dest):
    out = src[:a] + block.rstrip("\n") + "\n\n\n" + src[b:]
    dest.parent.mkdir(parents=True, exist_ok=True); dest.write_text(out)
    return out


block = (ROOT/"diag/p1b/palette_block.py").read_text()
out = build(block, ROOT/"engines/p1b-palette/digitize.py")
# everything outside the replaced span must be byte-identical to the baseline
assert out[:a] == src[:a] and out.endswith(src[b:]), "engine differs outside the palette block"
print("engines/p1b-palette/digitize.py: %d lines (baseline %d); head and tail identical to baseline" % (len(out.splitlines()), len(src.splitlines())))

if "--ablations" in sys.argv:
    def sub(text, old, new):
        assert old in text, old
        return text.replace(old, new)
    V = {}
    V["plan_port"] = (ROOT/"diag/p1b/palette_block_v1_plan_port.py").read_text()          # the two prototypes exactly as planned
    V["euclid15"] = sub(block, "if step > VALLEY_MIN_STEP and", "if np.linalg.norm(p[2] - c) >= 15 and")   # plan's floor: 15 RGB from the seed
    V["first_match"] = sub(block, "key=lambda p: (p[3], np.linalg.norm(p[0] - c)))", "key=lambda p: p[3])")  # no nearest-sibling order
    V["shade_anywhere"] = sub(block, "if share[i] >= FRINGE_RING_SHARE and dist(k, i) < FRINGE_SHADE_DIST]", "if dist(k, i) < FRINGE_SHADE_DIST]")
    V["no_soft_edge"] = sub(block, "elif share[solid].sum() < 1 - FRINGE_SOFT_SHARE:", "elif False:")
    V["specks_vote"] = sub(block, "body = ndi.binary_opening(m) ", "body = m ")
    V["two_parents"] = sub(block, "FRINGE_MIX_PARENTS = 3 ", "FRINGE_MIX_PARENTS = 2 ")
    V["shade40"] = sub(block, "FRINGE_SHADE_DIST = 60 ", "FRINGE_SHADE_DIST = 40 ")              # plan's shade radius
    V["seed_only"] = sub(block, "step = min(np.abs(p[2] - c).max(), np.abs(p[0] - c).max())", "step = np.abs(p[2] - c).max()")
    for name, text in V.items():
        build(text, ROOT/"diag/p1b/eng"/name/"digitize.py")
    print("ablations:", ", ".join(V))
