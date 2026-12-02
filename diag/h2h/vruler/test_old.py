#!/usr/bin/env python3
"""Run the lead's ruler (h2h/score.py, unchanged, imported as a module) on the synthetic plans of synth.py.

    .venv/bin/python diag/h2h/vruler/test_old.py [--ppm 16] [--only square,circle] [--variants perfect_rows,...]

Writes out/h2h/x-vruler/synth_old_ppm<N>.json (measured numbers next to the truth). Nothing under out/h2h/metrics.json,
out/h2h/frames, out/h2h/ours or out/h2h/theirs is touched: score.score() only reads.
--ppm 32 runs the SAME code on a grid twice as fine (score.PPM is a module constant): a number that is a property
of the stitch plan must not move; one that moves is a property of the grid.
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import score as S          # noqa: E402  (the ruler under test)

OUT = ROOT / "out" / "h2h" / "x-vruler"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ppm", type=int, default=16)
    ap.add_argument("--only", default="")
    ap.add_argument("--variants", default="")
    a = ap.parse_args()
    S.PPM = a.ppm
    cases = json.loads((OUT / "synth" / "cases.json").read_text())
    only = {x for x in a.only.split(",") if x}
    var = {x for x in a.variants.split(",") if x}
    res = []
    for c in cases:
        if (only and c["name"] not in only) or (var and c["variant"] not in var):
            continue
        t0 = time.time()
        try:
            m, frame = S.score(dict(name=c["name"], image=c["image"], width_mm=c["width_mm"]), "x-vruler/synth/" + c["variant"])
        except BaseException as e:
            import traceback
            traceback.print_exc()
            m, frame = dict(error="%s: %s" % (type(e).__name__, e)), None
        res.append(dict(name=c["name"], variant=c["variant"], note=c["note"], truth=c["truth"], plan=c["plan"], old=m, frame=frame, secs=round(time.time() - t0, 2)))
        keys = ["fit_scale", "edge_offset_mm", "edge_scatter_mm", "edge_p95_mm", "edge_wobble_mm", "edge_rough2_pct", "edge_extra_pct", "edge_lost_pct", "bare_pct", "colour_err_art"]
        print("%-13s %-14s %s" % (c["name"], c["variant"], m.get("error") or "  ".join("%s=%s" % (k.replace("edge_", "").replace("_mm", "").replace("_pct", "%"), m.get(k)) for k in keys)), flush=True)
    f = OUT / ("synth_old_ppm%d%s.json" % (a.ppm, "_part" if (only or var) else ""))
    f.write_text(json.dumps(res, indent=1))
    print("wrote", f)


if __name__ == "__main__":
    main()
