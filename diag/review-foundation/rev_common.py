"""Shared helpers for the reviewer's scripts (diag/review-foundation). Nothing here edits a deliverable."""
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
CASES = {c["name"]: c for c in json.loads((ROOT / "bench_ref/cases.json").read_text())}


def load_engine(path, name=None):
    """Load a digitize.py (file or folder) as a fresh module object."""
    path = Path(path)
    if path.is_dir():
        path = path / "digitize.py"
    name = name or ("eng_%d" % (abs(hash(str(path))) % 10 ** 8))
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run_case(eng, case, out_dir, **override):
    c = CASES[case]
    args = dict(c["args"]); args.update(override)
    out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    sheet = eng.digitize(str(ROOT / c["image"]), str(out_dir / case), **args)
    plan = json.loads((out_dir / (case + "_stitches.json")).read_text())
    return sheet, plan
