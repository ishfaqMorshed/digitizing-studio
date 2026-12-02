#!/usr/bin/env python3
"""Run the corrected ruler (diag/h2h/vruler/score2.py) on the synthetic plans of synth.py.

    .venv/bin/python diag/h2h/vruler/test_new.py [--only square,circle] [--variants perfect_rows,...] [--models std,thin,fat]

The plans carry no stored frame, so score2.register lays them over the artwork itself.
Writes out/h2h/x-vruler/synth_new.json (measured next to the truth).
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import score2 as S2          # noqa: E402

OUT = ROOT / "out" / "h2h" / "x-vruler"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--variants", default="")
    ap.add_argument("--models", default="std,thin,fat")
    a = ap.parse_args()
    cases = json.loads((OUT / "synth" / "cases.json").read_text())
    only = {x for x in a.only.split(",") if x}
    var = {x for x in a.variants.split(",") if x}
    part = bool(only or var)
    arts, res = {}, []
    for c in cases:
        if (only and c["name"] not in only) or (var and c["variant"] not in var):
            continue
        case = dict(name=c["name"], image=c["image"], width_mm=c["width_mm"])
        t0 = time.time()
        try:
            if c["image"] not in arts:
                arts[c["image"]] = S2.Art(case)
            m = S2.score_side(arts[c["image"]], case, OUT / "synth" / c["variant"], None, a.models.split(","), verbose=False)
        except BaseException as e:
            import traceback
            traceback.print_exc()
            m = dict(error="%s: %s" % (type(e).__name__, e))
        res.append(dict(name=c["name"], variant=c["variant"], note=c["note"], truth=c["truth"], plan=c["plan"], new=m, secs=round(time.time() - t0, 2)))
        keys = ["fit_scale", "edge_fit_offset_mm", "edge_dev_mm", "edge_dev_p95_mm", "edge_wobble_mm", "edge_wobble_art_mm", "edge_extra_pct", "edge_lost_pct", "edge_lost_any_pct", "bare_pct", "bare_core_pct", "colour_err_art", "wrong_colour_pct"]
        print("%-13s %-13s %s" % (c["name"], c["variant"], m.get("error") or "  ".join("%s=%s" % (k.replace("edge_", "").replace("_mm", "").replace("_pct", "%"), m.get(k)) for k in keys)), flush=True)
    f = OUT / ("synth_new%s.json" % ("_part" if part else ""))
    f.write_text(json.dumps(res, indent=1))
    print("wrote", f)


if __name__ == "__main__":
    main()
