"""Shared by the head-to-head scripts: the case list and where the two engines live.

"ours" / "studio"      = the Digitizing Studio engine in this folder (digitize.py, Python 3.9 venv here)
"theirs" / "digitizer" = the Embroidery Digitizer project (digitizer/ package, its own Python 3.12 venv)
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ED = Path("/Users/macbookair/Downloads/Embroidery-Digitizer-Handoff/Embroidery-Digitizer")
OUT = ROOT / "out" / "h2h"


def image_path(case):
    p = case["image"]
    return Path(p.replace("@ED", str(ED))) if p.startswith("@ED") else ROOT / p


def cases(only="", side=None):
    want = {x for x in only.split(",") if x}
    out = []
    for c in json.loads((ROOT / "h2h" / "cases.json").read_text()):
        if want and c["name"] not in want:
            continue
        if side and c.get("only") and c["only"] != side:
            continue
        out.append(c)
    return out
