#!/usr/bin/env python3
"""bsatin: run the Studio engine on head-to-head cases and log every satin it lays, by the function that
made it. digitize.py is loaded as a module (as h2h/run_ours.py does) and four functions are wrapped in
memory; nothing is edited. Output goes to out/h2h/x-bsatin/ours_<case>* and <case>_studio_satin.json.

    nice -n 10 .venv/bin/python diag/h2h/bsatin/trace_studio.py --only saints
"""
import argparse
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve()
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common

sys.path.insert(0, str(ROOT))
import bench

OUT = ROOT / "out" / "h2h" / "x-bsatin"
OUT.mkdir(parents=True, exist_ok=True)
LOG = []
CTX = []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="saints")
    a = ap.parse_args()
    eng = bench.load_module(ROOT / "digitize.py", "digitize")
    _zigzag, _satin_along, _blob, _letter, _keys, _tatami = eng.zigzag, eng.satin_along, eng.blob_satin, eng.letter_satin, eng.key_bands, eng.tatami

    def zigzag(L, R, spacing):
        out = _zigzag(L, R, spacing)
        LOG.append(dict(tag=(CTX[-1] if CTX else "zigzag"), spacing=float(spacing), pts=[[float(x), float(y)] for x, y in out]))
        return out

    def satin_along(a_, spacing, pull, *args, **kw):
        out = _satin_along(a_, spacing, pull, *args, **kw)
        tag = "underlay-zigzag" if spacing >= 2.0 else ("keyline-satin" if kw.get("key_min") else "stroke-satin")
        LOG.append(dict(tag=tag, spacing=float(spacing), pts=[[float(x), float(y)] for x, y in out]))
        return out

    def blob_satin(poly, fab):
        out = _blob(poly, fab)
        if out:
            LOG.append(dict(tag="blob-satin", spacing=float(fab["spacing"]), pts=[[float(x), float(y)] for x, y in out[0]]))
        return out

    def letter_satin(m, fab, off, spacing, facing=None):
        CTX.append("letter-satin")
        n0 = len(LOG)
        try:
            out = _letter(m, fab, off, spacing, facing)
        finally:
            CTX.pop()
        if out is None:                      # the letter fell back to a flat fill: its columns were not used
            for e in LOG[n0:]:
                e["tag"] = "rejected-" + e["tag"]
        LETTERS.append(dict(ok=out is not None, area=float(m.sum()) / eng.PPM ** 2, off=[int(off[0]), int(off[1])]))
        return out

    def key_bands(*args, **kw):
        CTX.append("key-band")
        try:
            return _keys(*args, **kw)
        finally:
            CTX.pop()

    eng.zigzag, eng.satin_along, eng.blob_satin, eng.letter_satin, eng.key_bands = zigzag, satin_along, blob_satin, letter_satin, key_bands
    for case in common.cases(a.only, "ours"):
        global LETTERS
        LOG.clear()
        LETTERS = []
        args = dict(case["ours"])
        for k in ("width_mm", "height_mm"):
            if case.get(k):
                args[k] = case[k]
        t0 = time.time()
        import io, contextlib
        with contextlib.redirect_stdout(io.StringIO()):
            eng.digitize(str(common.image_path(case)), str(OUT / ("ours_" + case["name"])), **args)
        secs = time.time() - t0
        mine = json.loads((OUT / ("ours_" + case["name"] + "_stitches.json")).read_text())
        ref = json.loads((common.OUT / "ours" / (case["name"] + "_stitches.json")).read_text())
        same = mine["colours"] == ref["colours"]
        sheet = json.loads((OUT / ("ours_" + case["name"] + "_worksheet.json")).read_text())
        tags = {}
        for e in LOG:
            t = tags.setdefault(e["tag"], [0, 0])
            t[0] += 1
            t[1] += max(0, len(e["pts"]) - 1)
        (OUT / (case["name"] + "_studio_satin.json")).write_text(json.dumps(dict(
            case=case["name"], same_as_harness=same, fabric=sheet.get("fabric"), notes=sheet.get("notes", []), letters=LETTERS, log=LOG)))
        print("%-10s %.1fs same plan as harness: %s  letters %d (satin %d)  %s" % (
            case["name"], secs, same, len(LETTERS), sum(1 for l in LETTERS if l["ok"]), tags), flush=True)


LETTERS = []
if __name__ == "__main__":
    main()
