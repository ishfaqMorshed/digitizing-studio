"""Scratch: which pieces cover a point (mm), and how were they stitched?"""
import sys, json
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import bench
eng = bench.load_module(ROOT / "engines/paint-layers/digitize.py", "digitize")
X, Y = float(sys.argv[1]), float(sys.argv[2])
c = {c["name"]: c for c in json.loads((ROOT / "bench_ref/cases_paint.json").read_text())}["muuu_127"]
orig = eng.paint_stitch
def spy(comps, lap, based, fab, angle, open_edge):
    items, owners = orig(comps, lap, based, fab, angle, open_edge)
    px, py = int(X * eng.PPM), int(Y * eng.PPM)
    for comp in comps:
        sl = comp["sl"]
        if sl[0].start <= py < sl[0].stop and sl[1].start <= px < sl[1].stop:
            m = comp["m"]
            near = m[max(0, py - sl[0].start - 12):py - sl[0].start + 12, max(0, px - sl[1].start - 12):px - sl[1].start + 12]
            if near.any():
                it = [items[i] for i, o in enumerate(owners) if o is comp]
                print("piece: stroke %s ground %s area %.1f med %.2f p90 %.2f length %.1f -> blocks %s" % (
                    comp["stroke"], comp.get("ground"), comp["area"], comp["med"], comp["p90"], comp["length"],
                    [len(b) for b in it[0]] if it else "NONE"))
    return items, owners
eng.paint_stitch = spy
eng.digitize(str(ROOT / c["image"]), str(ROOT / "diag/paint/paint-layers/run/dbg"), **c["args"])
