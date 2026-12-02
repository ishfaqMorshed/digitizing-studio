import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
target = ROOT / "engines" / "paint" / "digitize.py"
src = target.read_text()
def swap(old, new):
    global src
    assert src.count(old) == 1, (src.count(old), old[:90])
    src = src.replace(old, new)
exec(Path(sys.argv[1]).read_text())
compile(src, str(target), "exec")
target.write_text(src)
print("ok", len(src.splitlines()), "lines")
