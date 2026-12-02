"""One-off: put the paint-flatten block into engines/paint-flatten/digitize.py (before `def digitize`)."""
from pathlib import Path
import sys
root = Path(__file__).resolve().parents[3]
eng = root / "engines/paint-flatten/digitize.py"
block = (Path(__file__).parent / "paint_block.py").read_text()
src = eng.read_text()
A, B = "# >>> paint-flatten: stage 1 for complex artwork\n", "# <<< paint-flatten\n"
if A in src:
    i, j = src.index(A), src.index(B) + len(B)
    src = src[:i] + A + block + B + src[j:]
else:
    k = src.index("def digitize(image, out,")
    src = src[:k] + A + block + B + "\n\n" + src[k:]
eng.write_text(src)
print("block installed:", len(block.splitlines()), "lines")
