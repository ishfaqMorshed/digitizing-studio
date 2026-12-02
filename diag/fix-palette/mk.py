"""Scratch: build a candidate engine diag/fix-palette/eng/<name>/digitize.py from the baseline plus a palette block,
optionally with text substitutions.   mk.py <name> <block file> [old=>new ...]"""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; HERE = Path(__file__).resolve().parent
src = (ROOT/"engines/baseline/digitize.py").read_text()
a, b = src.index("def detect_palette("), src.index("def separate_colours(")
name, block = sys.argv[1], (HERE/sys.argv[2]).read_text()
for s in sys.argv[3:]:
    old, new = s.split("=>")
    assert old in block, old
    block = block.replace(old, new)
d = HERE/"eng"/name; d.mkdir(parents=True, exist_ok=True)
(d/"digitize.py").write_text(src[:a] + block.rstrip("\n") + "\n\n\n" + src[b:])
print("built", d/"digitize.py")
