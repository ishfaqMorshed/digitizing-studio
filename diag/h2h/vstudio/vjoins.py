#!/usr/bin/env python3
"""checker vstudio, rule 5b: how much of the thread of the new plain joins (moves of 0.3 to 2 mm that are now sewn
instead of trimmed) stays in view?

    .venv/bin/python diag/h2h/vstudio/vjoins.py <variant> [--only tiger,church]

The engine copy lists every such join in <case>_joins.json (pass, from, to). Each join is sampled every 0.05 mm and
laid in the scorer's frame. A sample is IN VIEW when the scorer's top-thread map has the join's own pass on top there
(nothing sewn later covers it). It is EXPOSED when it is in view and the artwork at that point is not this thread's
colour (more than 20 Lab units away): the thread then lies on bare fabric or on another colour.
Studio's own rule for travel runs (Linker.MAX_SHOWN_MM) allows 0.4 mm in view.
Writes out/h2h/x-vstudio/joins_<variant>.json.
"""
import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common
import score

OUT = common.OUT / "x-vstudio"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("variant")
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    F = json.loads((OUT / "frames.json").read_text())[a.variant]
    res = {}
    for case in common.cases(a.only, "ours"):
        name = case["name"]
        jf = OUT / a.variant / (name + "_joins.json")
        if not jf.exists():
            res[name] = dict(joins=0)
            print("%-12s no plain joins" % name)
            continue
        joins = json.loads(jf.read_text())
        seq = [c for c in json.loads((OUT / a.variant / (name + "_stitches.json")).read_text())["colours"]]
        keep = [i for i, c in enumerate(seq) if c["blocks"]]          # the scorer drops empty passes
        idx = {p: i for i, p in enumerate(keep)}
        seq2 = [seq[i] for i in keep]
        rgb, ink, foot, fabric = score.target(case)
        fr = F[name]
        scale, shift = fr["scale"], np.array(fr["shift"])
        top = score.paint(ink.shape, seq2, scale, shift)
        # the same place in the plan WITHOUT the joins (base variant, same engine frame): which thread colour was on top
        bseq = [c for c in json.loads((OUT / "base" / (name + "_stitches.json")).read_text())["colours"] if c["blocks"]]
        btop = score.paint(ink.shape, bseq, scale, shift)
        bcol = np.array([c["rgb"] for c in bseq] + [[-1, -1, -1]])
        bmap = bcol[np.where(btop >= 0, btop, len(bseq))]            # rgb on top before, -1 = bare
        tot_new = 0.0
        new_over = 0
        art = score.to_lab(cv2.GaussianBlur(rgb, (0, 0), 0.1 * score.PPM))
        n = shown = exposed = 0
        tot = tot_shown = tot_exp = 0.0
        worst = []
        for p, a0, b0 in joins:
            if p not in idx:
                continue
            a1, b1 = np.array(a0) * scale + shift, np.array(b0) * scale + shift
            L = float(np.hypot(*(b1 - a1)))
            k = max(2, int(round(L / 0.05)) + 1)
            pts = a1[None] + (b1 - a1)[None] * np.linspace(0, 1, k)[:, None]
            x = np.clip(np.round(pts[:, 0] * score.PPM).astype(int), 0, ink.shape[1] - 1)
            y = np.clip(np.round(pts[:, 1] * score.PPM).astype(int), 0, ink.shape[0] - 1)
            vis = top[y, x] == idx[p]
            th = score.to_lab(np.array([[seq[p]["rgb"]]], np.uint8))[0, 0]
            off = np.linalg.norm(art[y, x] - th[None], axis=1) > 20
            ls, le = L * float(vis.mean()), L * float((vis & off).mean())
            foreign = vis & (np.abs(bmap[y, x] - np.array(seq[p]["rgb"])[None]).max(axis=1) > 0)   # lies where this thread was not on top before
            ln = L * float(foreign.mean())
            tot_new += ln
            new_over += ln > 0.4
            n += 1
            tot += L
            tot_shown += ls
            tot_exp += le
            shown += ls > 0.4
            exposed += le > 0.4
            worst.append((round(le, 2), round(L, 2), seq[p]["name"], [round(float(v), 1) for v in a0]))
        worst.sort(reverse=True)
        res[name] = dict(joins=n, join_mm=round(tot, 1), in_view_mm=round(tot_shown, 1), exposed_mm=round(tot_exp, 1),
                         joins_in_view_over_04=int(shown), joins_exposed_over_04=int(exposed), worst=worst[:8],
                         on_fabric_or_other_thread_mm=round(tot_new, 1), joins_over_04_on_fabric_or_other_thread=int(new_over))
        print("             ... of the thread in view, %.1f mm lies where this thread was NOT on top in the plan without joins "
              "(bare fabric or another thread); joins with more than 0.4 mm of that: %d" % (tot_new, new_over))
        print("%-12s %4d plain joins, %6.1f mm of thread; in view %6.1f mm; exposed on fabric or another colour %6.1f mm; "
              "joins with more than 0.4 mm exposed: %d" % (name, n, tot, tot_shown, tot_exp, exposed), flush=True)
    (OUT / ("joins_%s.json" % a.variant)).write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
