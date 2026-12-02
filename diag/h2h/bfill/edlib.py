"""Scratch helpers for experiments on the Embroidery Digitizer engine WITHOUT touching its folder:
the real package is imported read-only and single functions are replaced in memory (monkey-patch).

Run with the Digitizer's own Python (3.12). Nothing is written into the Digitizer folder
(sys.dont_write_bytecode is set before the import).
"""
import json
import math
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")
sys.dont_write_bytecode = True

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common

sys.path.insert(0, str(common.ED))
import pyembroidery as pe
from shapely.geometry import LineString

from digitizer import export, pipeline, prep, project, stitches, threads
from digitizer.pipeline import analyse
from digitizer.shapes import rotate

ORIG_FILL_PATHS = stitches.fill_paths
LINKS = {}          # (x0, y0, x1, y1) rounded to 3 decimals -> "turn" | "short_row", filled by fill_paths_variant
MODE = {"turn": "asis", "top_only": True, "record": False, "out_cap": 0.3}


def _key(a, b):
    return (round(a[0], 3), round(a[1], 3), round(b[0], 3), round(b[1], 3))


def fill_paths_variant(poly, angle, spacing, step, max_join=None, split=None, pull=0.0):
    """Copy of digitizer.stitches.fill_paths (1.4.7) with a switch for how one row leads into the next:

      asis        as shipped: every row has a needle point at BOTH ends; the end of one row is linked to the start
                  of the next by a stitch along the edge (about one row spacing long, 0.2 mm)
      shared      the next row's first (edge) point is dropped, so the end point of a row is shared with the next row:
                  one diagonal stitch leads from it to the next row's first inner needle point. Rows stay parallel
                  and one spacing apart inside. This is what the hand-digitized bull does (diag/h2h/bfill/tex.py).
      shared_out  as shared, but the shared point is pushed out to whichever of the two row ends lies further out,
                  (by at most MODE["out_cap"] mm) so that no row stops short of a slanting edge
      shared_mid  as shared, with the shared point half-way between the two row ends
      hybrid      the link stitch is kept where it is at least MODE["min_link"] (0.5 mm) long, shared elsewhere

    Underlay calls (spacing >= 0.6 mm) and satin-style calls (step None) always use the shipped code.
    With record=True the turn stitches of "asis" are noted in LINKS (for tracing short stitches).
    """
    mode = MODE["turn"]
    if (not step) or (MODE["top_only"] and spacing >= 0.6) or (mode == "asis" and not MODE.get("record")):
        return ORIG_FILL_PATHS(poly, angle, spacing, step, max_join, split, pull)
    rows, ys = stitches.scan_rows(poly, angle, spacing)
    if pull:
        rows = [[(x0 - pull, x1 + pull) for x0, x1 in segs] for segs in rows]
    max_join = max_join or min(max(spacing * 6, 1.0), 3.0)
    todo = {(r, i) for r, segs in enumerate(rows) for i in range(len(segs))}
    paths = []
    cap = MODE.get("out_cap", 0.3)
    while todo:
        r, i = min(todo)
        todo.remove((r, i))
        reverse = False
        path, tags = [], []          # tags[k] labels the stitch path[k] -> path[k+1]
        while True:
            x0, x1 = rows[r][i]
            off = (r % 4) * (step / 4) if step else 0
            seg = stitches.row_points(x0, x1, ys[r], step, off, reverse, split)      # [start, inner ..., end]
            if path and math.dist(path[-1], seg[0]) > max_join:
                todo.add((r, i))  # can't reach cleanly; start a new path later
                break
            tiny = abs(x1 - x0) < 0.5
            if not path:
                path.extend(seg)
                tags += ["short_row" if tiny else "row"] * (len(seg) - 1)
            elif mode == "asis" or (mode == "hybrid" and math.dist(path[-1], seg[0]) >= MODE.get("min_link", 0.5)):
                # hybrid: the link stitch is kept only where it is a proper stitch (the edge runs at a shallow
                # angle to the rows, so the two row ends lie far apart); everywhere else the end point is shared
                tags.append("turn")
                path.extend(seg)
                tags += ["short_row" if tiny else "row"] * (len(seg) - 1)
            else:
                # the previous row's end point is this row's start point
                px, py = path[-1]
                sx, sy = seg[0]
                if mode == "shared_out":
                    # reverse = this row runs right -> left, so the turn is at the RIGHT edge: "out" = larger x
                    out_x = max(px, sx) if reverse else min(px, sx)
                    out_x = px + max(-cap, min(cap, out_x - px))
                    path[-1] = (out_x, py)
                elif mode == "shared_mid":
                    path[-1] = ((px + sx) / 2, (py + sy) / 2)
                path.extend(seg[1:])
                tags += ["row"] * (len(seg) - 1)
            end_x = seg[-1][0]
            nxt = None
            if r + 1 < len(rows):
                cands = [
                    (abs((s_[1] if not reverse else s_[0]) - end_x), j)
                    for j, s_ in enumerate(rows[r + 1])
                    if (r + 1, j) in todo and s_[0] < x1 and s_[1] > x0
                ]
                if cands:
                    nxt = min(cands)[1]
            if nxt is None:
                break
            r, i = r + 1, nxt
            todo.remove((r, i))
            reverse = not reverse
        if path:
            if len(path) > 1:
                rot = [tuple(p) for p in np.array(rotate(LineString(path), angle).coords)]
                if MODE.get("record") and len(rot) == len(path):
                    for k, t in enumerate(tags[:len(rot) - 1]):
                        if t != "row":
                            LINKS[_key(rot[k], rot[k + 1])] = t
                paths.append(rot)
            else:
                paths.append(path)
    return paths


def install(turn="asis", record=False, out_cap=0.3, min_link=0.5):
    """Switch the engine's fill generator (in memory only)."""
    MODE.update(turn=turn, record=record, out_cap=out_cap, min_link=min_link)
    LINKS.clear()
    pipeline._PLANS.clear()
    stitches.fill_paths = fill_paths_variant


def uninstall():
    stitches.fill_paths = ORIG_FILL_PATHS
    pipeline._PLANS.clear()


def run_case(case, charts):
    """analyse -> project -> build, exactly as h2h/run_theirs.py does. Returns (an, proj, job, seconds)."""
    img = common.image_path(case)
    rgb, transparent = prep.load(img)
    _, _, (ink_w, ink_h) = prep.crop_to_content(rgb, transparent)
    w, h = case.get("width_mm"), case.get("height_mm")
    mm = min(w / ink_w, h / ink_h) if (w and h) else (w / ink_w if w else h / ink_h)
    t = case["theirs"]
    t0 = time.time()
    an = analyse(img, t["placement"], t["machine"], t.get("fabric"), ink_w * mm, int(t.get("max_colors", 8)))
    proj = project.from_analysis(an, img, charts)
    job = project.build(proj, project.Cache())
    return an, proj, job, round(time.time() - t0, 1)


def write_plan(an, proj, job, out, name, secs=None, extra=None):
    """<name>_stitches.json, <name>.dst, <name>_meta.json in the neutral form h2h/score.py reads."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    art = {f"c{c}": [int(v) for v in an.palette[c]] for c in an.order}
    thread_of = {tuple(c["rgb"]): c for c in proj["colors"]}
    colours = []
    for (rgb_, sews), th in zip(job.blocks, job.block_threads):
        c = thread_of.get(tuple(rgb_), {})
        colours.append(dict(rgb=[int(v) for v in rgb_], art_rgb=art.get(c.get("id"), [int(v) for v in rgb_]),
                            blocks=[[[round(float(x), 3), round(float(y), 3)] for x, y in sw] for sw in sews]))
    (out / (name + "_stitches.json")).write_text(json.dumps(dict(colours=colours)))
    pe.write(export.to_pattern(job), str(out / (name + ".dst")), export.file_settings("dst", an.mach, 3))
    meta = dict(seconds=secs, stats=job.stats)
    meta.update(extra or {})
    (out / (name + "_meta.json")).write_text(json.dumps(meta, indent=1))


def dst_lengths(job):
    """Stitch lengths as the DST holds them (needle points rounded to 0.1 mm about the design centre),
    with the position of every stitch: [(block index, sew index, stitch index, length mm)]."""
    pts = [p for _, sews in job.blocks for sw in sews for p in sw]
    cx = (min(p[0] for p in pts) + max(p[0] for p in pts)) / 2
    cy = (min(p[1] for p in pts) + max(p[1] for p in pts)) / 2
    out = []
    for bi, (_rgb, sews) in enumerate(job.blocks):
        for si, sw in enumerate(sews):
            a = np.round((np.asarray(sw, float) - (cx, cy)) * 10.0) / 10.0
            L = np.hypot(*np.diff(a, axis=0).T)
            out += [(bi, si, k, float(v)) for k, v in enumerate(L)]
    return out
