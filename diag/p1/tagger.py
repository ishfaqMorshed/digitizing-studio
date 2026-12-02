"""Shared helper for the p1 scratch scripts: run an engine on a benchmark case IN PROCESS with its
stitch generators wrapped, so every needle point of the plan can be traced to the generator that
made it. The engine file is not changed and nothing is written outside the given out folder."""
import importlib.util, json
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[2]
CASES = {c["name"]: c for c in json.loads((ROOT / "bench_ref/cases.json").read_text())}


def load(folder, name=None):
    folder = Path(folder)
    path = folder if folder.suffix == ".py" else folder / "digitize.py"
    spec = importlib.util.spec_from_file_location(name or ("eng_" + path.parent.name.replace("-", "_") + "_" + path.stem), path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run_tagged(folder, case, out, patch=None, **override):
    """-> (engine module, {label: [points]}, plan dict). `patch(eng)` may change module constants."""
    eng = load(folder)
    if patch:
        patch(eng)
    tags = defaultdict(list)
    o_sa, o_bs, o_fp, o_rp = eng.satin_along, eng.blob_satin, eng.fill_points, eng.run_points

    def satin_along(a, spacing, pull, *args, **kw):
        pts = o_sa(a, spacing, pull, *args, **kw)
        masked = kw.get("mask") is not None or (len(args) > 2 and args[2] is not None)
        tags["line satin (top)" if masked else "line zigzag underlay"] += list(pts)
        return pts

    def blob_satin(poly, fab, *args, **kw):
        res = o_bs(poly, fab, *args, **kw)
        if res:
            pts = res[0]
            step = max(1, int(round(1.6 / (fab["spacing"] / 2))))
            rows = next(n for n in range(1, len(pts) + 1) if n + len(range(0, n, step)) == len(pts))
            tags["blob underlay"] += pts[:len(pts) - rows]
            tags["blob satin (top)"] += pts[len(pts) - rows:]
        return res

    def fill_points(poly, angle, spacing, L, start, router, mark=False):
        blocks = o_fp(poly, angle, spacing, L, start, router, mark)
        for b in blocks:
            tags["tatami top" if mark else "tatami underlay"] += list(b)
        return blocks

    def run_points(pts, step=eng.RUN_STITCH):
        res = o_rp(pts, step)
        tags["run / travel"] += list(res)
        return res

    eng.satin_along, eng.blob_satin, eng.fill_points, eng.run_points = satin_along, blob_satin, fill_points, run_points
    args = dict(CASES[case]["args"]); args.update(override)
    eng.digitize(str(ROOT / CASES[case]["image"]), str(out), **args)
    plan = json.loads(Path(str(out) + "_stitches.json").read_text())
    return eng, tags, plan


class Lookup:
    """Nearest generator label for a plan point (plan points are rounded to 0.01 mm)."""

    def __init__(self, tags):
        self.names = list(tags)
        self.tree = cKDTree(np.vstack([np.array(tags[k], float).reshape(-1, 2) for k in self.names]))
        self.lbl = np.concatenate([np.full(len(tags[k]), i) for i, k in enumerate(self.names)])

    def __call__(self, pts, tol=0.02):
        d, i = self.tree.query(np.asarray(pts, float))
        return [self.names[self.lbl[j]] if dd <= tol else "inserted / link" for dd, j in zip(np.atleast_1d(d), np.atleast_1d(i))]
