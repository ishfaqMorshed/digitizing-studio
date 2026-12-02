"""Which designs does a variant change against my baseline run (byte comparison of the stitch plans)?  python3 changed.py v1 v2 ..."""
import hashlib, json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent.parent.parent
MY = ROOT / "out/h2h/x-vdigitizer"
cases = [c["name"] for c in json.loads((ROOT / "h2h/cases.json").read_text())]
h = lambda f: hashlib.sha1(f.read_bytes()).hexdigest()
for v in sys.argv[1:]:
    same, diff, miss = [], [], []
    for c in cases:
        f, b = MY / v / (c + "_stitches.json"), MY / "base" / (c + "_stitches.json")
        if not f.exists():
            miss.append(c)
        elif b.exists() and h(f) == h(b) and h(f.with_name(c + ".dst")) == h(b.with_name(c + ".dst")):
            same.append(c)
        else:
            diff.append(c)
    print("%-10s CHANGED (%d): %s\n           identical (%d): %s\n           not run: %s" % (v, len(diff), " ".join(diff), len(same), " ".join(same), " ".join(miss)))
