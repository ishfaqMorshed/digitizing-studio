#!/usr/bin/env python3
"""Machine formats other than DST, both tools, frog and bull_cap (the two orders that name a Brother machine).
Studio: its own pattern builder and the app's plain pe.write(pat, path) (app/engine.py:247, digitize.py:2861).
Digitizer: files written by run_digitizer.py with its own export.file_settings.   Run with Studio's Python."""
import json, sys
from pathlib import Path
import pyembroidery as pe
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import bench
eng = bench.load_module(ROOT / "digitize.py", "digitize")
OUT = ROOT / "out" / "h2h" / "x-vcritic" / "formats"
res = {}

def info(path):
    b = Path(path).read_bytes()
    p = pe.read(str(path))
    cmd = [s[2] & pe.COMMAND_MASK for s in p.stitches]
    bb = p.bounds()
    d = dict(bytes=len(b), stitches=cmd.count(pe.STITCH), trims=cmd.count(pe.TRIM), jumps=cmd.count(pe.JUMP), colour_changes=cmd.count(pe.COLOR_CHANGE) + cmd.count(pe.STOP),
             size_mm=[round((bb[2] - bb[0]) / 10, 1), round((bb[3] - bb[1]) / 10, 1)], threads=["#%06x" % (t.color & 0xFFFFFF) for t in p.threadlist][:8],
             thread_names=[str(t.description) for t in p.threadlist][:8], catalog=[str(t.catalog_number) for t in p.threadlist][:8])
    if str(path).endswith(".pes"):
        d["header"] = b[:8].decode("latin1")
    if str(path).endswith(".jef"):
        d["raw_80_02"] = sum(1 for i in range(0, len(b) - 1) if b[i] == 0x80 and b[i + 1] == 0x02)
    return d

for case in ("frog", "bull_cap"):
    plan = json.loads((ROOT / "out" / "h2h" / "ours" / (case + "_stitches.json")).read_text())
    seq = [(c["rgb"], c["name"], c["blocks"]) for c in plan["colours"] if c["blocks"]]
    for fmt in ("dst", "pes", "jef", "exp", "vp3"):
        pat = eng.build_pattern(seq, plan["centre"])
        f = OUT / ("studio_%s.%s" % (case, fmt))
        pe.write(pat, str(f))
        res["studio %s %s" % (case, fmt)] = info(f)
    if True:
        pat = eng.build_pattern(seq, plan["centre"])
        f = OUT / ("studio_%s_trims_on.jef" % case)
        pe.write(pat, str(f), {"trims": True})
        res["studio %s jef(trims=True, for comparison)" % case] = info(f)
    res["studio %s pes as shipped by the engine" % case] = info(ROOT / "out" / "h2h" / "ours" / (case + ".pes"))
    for fmt in ("dst", "pes", "jef", "exp", "vp3"):
        res["digitizer %s %s" % (case, fmt)] = info(OUT / ("%s.%s" % (case, fmt)))
    res["art colours studio " + case] = ["#%02x%02x%02x" % tuple(c["rgb"]) for c in plan["colours"] if c["blocks"]]
    tp = json.loads((OUT / (case + "_stitches.json")).read_text())
    res["thread colours digitizer " + case] = ["#%02x%02x%02x %s" % (tuple(c["rgb"]) + (c["name"],)) for c in tp["colours"]]
(OUT / "formats_check.json").write_text(json.dumps(res, indent=1))
for k, v in res.items():
    if isinstance(v, dict):
        print("%-48s %6d st %3d trims %4d jumps %2d cc  %s mm  %s %s %s %s" % (k, v["stitches"], v["trims"], v["jumps"], v["colour_changes"], v["size_mm"],
              v.get("header", ""), ("raw 80 02: %d" % v["raw_80_02"]) if "raw_80_02" in v else "", v["threads"][:5], v["catalog"][:3]))
    else:
        print(k, v)
