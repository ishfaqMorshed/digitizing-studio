#!/usr/bin/env python3
"""Would each tool's machine file pass the automatic checks Studio's app already runs (app/engine.py
checks(), which follow the PRD's pass marks)?  Same arithmetic as engine.checks, applied to the DST
files of both sides in out/h2h/{ours,theirs}.  Read-only.

  very short stitches: share of stitches under 0.3 mm, pass = under 0.5 %   (PRD: "Under 0.5% shorter than 0.3 mm")
  longest stitch:      pass = 8 mm or less                                  (PRD: "none longer than 8 mm")
  trims:               per 1,000 stitches, pass = 6 or fewer                (engine.TRIMS_PER_1000)
Digitizer's own limits for comparison: no stitch over 12.1 mm (export.MAX_STITCH), more than 60 trims flagged.
"""
import json
from pathlib import Path

import pyembroidery as pe

ROOT = Path(__file__).resolve().parents[3]
H2H = ROOT / "out" / "h2h"


def measure(dst):
    pat = pe.read(str(dst))
    steps, prev, trims, n = [], None, 0, 0
    for x, y, c in pat.stitches:
        c &= pe.COMMAND_MASK
        if c == pe.STITCH:
            n += 1
            if prev is not None:
                steps.append(((x - prev[0]) ** 2 + (y - prev[1]) ** 2) ** 0.5 / 10)
            prev = (x, y)
        else:
            prev = None
            if c == pe.TRIM:
                trims += 1
    m = max(len(steps), 1)
    return dict(stitches=n, trims=trims, short03=round(100.0 * sum(1 for v in steps if v < 0.3) / m, 2),
                short05=round(100.0 * sum(1 for v in steps if v < 0.5) / m, 2),
                longest=round(max(steps) if steps else 0.0, 1), trims_per_1000=round(1000.0 * trims / max(1, n), 1),
                over8=sum(1 for v in steps if v > 8.0), over7=sum(1 for v in steps if v > 7.0))


def main():
    cases = [c["name"] for c in json.loads((ROOT / "h2h" / "cases.json").read_text())]
    out = {}
    print("%-12s | %-44s | %-44s" % ("design", "Studio: <0.3mm%  longest  trims/1000  pass", "Digitizer: <0.3mm%  longest  trims/1000  pass"))
    tally = {"ours": dict(short=0, long=0, trims=0, all=0, n=0), "theirs": dict(short=0, long=0, trims=0, all=0, n=0)}
    for name in cases:
        row = {}
        for side in ("ours", "theirs"):
            f = H2H / side / (name + ".dst")
            if not f.exists():
                continue
            m = measure(f)
            m["ok_short"], m["ok_long"], m["ok_trims"] = m["short03"] < 0.5, m["longest"] <= 8.0, m["trims_per_1000"] <= 6.0
            row[side] = m
            t = tally[side]
            t["n"] += 1
            t["short"] += m["ok_short"]
            t["long"] += m["ok_long"]
            t["trims"] += m["ok_trims"]
            t["all"] += m["ok_short"] and m["ok_long"] and m["ok_trims"]
        out[name] = row

        def cell(m):
            if not m:
                return "-"
            return "%6.2f %s  %5.1f %s  %5.1f %s   %s" % (m["short03"], "ok" if m["ok_short"] else "X ", m["longest"], "ok" if m["ok_long"] else "X ",
                                                        m["trims_per_1000"], "ok" if m["ok_trims"] else "X ",
                                                        "PASS" if m["ok_short"] and m["ok_long"] and m["ok_trims"] else "fail")
        print("%-12s | %-44s | %-44s" % (name, cell(row.get("ours")), cell(row.get("theirs"))))
    print("\npasses (designs):")
    for side, label in (("ours", "Studio"), ("theirs", "Digitizer")):
        t = tally[side]
        print("  %-9s of %2d: very-short %2d, longest %2d, trims %2d, all three %2d" % (label, t["n"], t["short"], t["long"], t["trims"], t["all"]))
    out["_tally"] = tally
    (H2H / "x-product" / "prd_checks.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
