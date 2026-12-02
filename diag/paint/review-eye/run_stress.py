#!/usr/bin/env python3
"""Eye review: reviewer B's stress_one.py, unchanged, except that it writes into diag/paint/review-eye/stress/.
    python diag/paint/review-eye/run_stress.py engines/paint muuu_150"""
import sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
path = ROOT / "diag" / "paint" / "judgeB" / "stress_one.py"
src = path.read_text()
old = 'out_dir = ROOT / "diag" / "paint" / "judgeB" / "stress" / engine\n'
assert src.count(old) == 1
sys.argv = [str(path)] + sys.argv[1:]
exec(compile(src.replace(old, 'out_dir = ROOT / "diag" / "paint" / "review-eye" / "stress" / engine\n'), str(path), "exec"),
     {"__name__": "__main__", "__file__": str(path)})
