#!/usr/bin/env python3
"""checker vstudio: score result folders with the FUNCTIONS of h2h/score.py (the neutral ruler), into my own files.

    .venv/bin/python diag/h2h/vstudio/vscore.py <variant> [<variant> ...] [--only tiger,fqs] [--force]

  <variant>            a folder out/h2h/x-vstudio/<variant>; the special names 'ours' and 'theirs' re-score the
                       lead's two result folders (read only) with the current score.py
  out/h2h/x-vstudio/metrics.json   {variant: {case: metrics}}
  out/h2h/x-vstudio/frames.json    {variant: {case: {scale, shift, iou}}}   (for my own renders)

Every plan is registered afresh (no reuse of anybody's frame). A case whose stitch plan is byte-identical to the
'base' variant's takes the base numbers and is flagged same_as_base, so only real changes cost time.
Nothing outside out/h2h/x-vstudio is written.
"""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common
import score

OUT = common.OUT / "x-vstudio"


def side_of(v):
    return v if v in ("ours", "theirs") else "x-vstudio/" + v


def sha(v, name):
    f = common.OUT / side_of(v) / (name + "_stitches.json")
    return hashlib.sha256(f.read_bytes()).hexdigest() if f.exists() else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("variants", nargs="+")
    ap.add_argument("--only", default="")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    mfile, ffile = OUT / "metrics.json", OUT / "frames.json"
    M = json.loads(mfile.read_text()) if mfile.exists() else {}
    F = json.loads(ffile.read_text()) if ffile.exists() else {}
    for v in a.variants:
        M.setdefault(v, {})
        F.setdefault(v, {})
        for case in common.cases(a.only, "theirs" if v == "theirs" else "ours"):
            name = case["name"]
            h = sha(v, name)
            if h is None:
                M[v][name] = dict(error="no stitch plan")
                continue
            old = M[v].get(name)
            if old and old.get("sha") == h and not a.force and "error" not in old:
                continue
            t0 = time.time()
            base = M.get("base", {}).get(name)
            if v not in ("base", "ours", "theirs") and base and base.get("sha") == h:
                m = dict(base, same_as_base=True)
                F[v][name] = F["base"][name]
            else:
                m, frame = score.score(case, side_of(v))
                m["sha"] = h
                if frame:
                    F[v][name] = frame
            M[v][name] = m
            print("%-12s %-12s %s  stitches=%s trims=%s bare=%s wobble=%s  (%.0fs)" % (
                v, name, "same as base" if m.get("same_as_base") else "scored      ", m.get("stitches"), m.get("trims"),
                m.get("bare_pct"), m.get("edge_wobble_mm"), time.time() - t0), flush=True)
            mfile.write_text(json.dumps(M, indent=1))
            ffile.write_text(json.dumps(F, indent=1))
    mfile.write_text(json.dumps(M, indent=1))
    ffile.write_text(json.dumps(F, indent=1))


if __name__ == "__main__":
    main()
