#!/usr/bin/env python3
"""bsatin: print the trace of one design (what each region became)."""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
case = sys.argv[1]
t = json.loads((ROOT / "out/h2h/x-bsatin" / (case + "_trace.json")).read_text())
print(case, t["stats"], t["settings"])
print("text lines:", [[(r["width"], r["kind"]) for r in line] for line in t["text_lines"]])
for r in t["regions"]:
    n = sum(len(p) for _k, p in r["paths"])
    ntop = sum(len(p) for k, p in r["paths"] if k == "top")
    extra = ""
    if r["kind"] == "satin":
        sp = r.get("satin_paths") or {}
        extra = " lines=%s branch=%s rail=%s cells=%s gaps=%s tier=%s sp=%.3f pull=%.2f" % (
            [(l["keep_barbs"], l["n"], l["total"]) for l in sp.get("lines", [])], sp.get("branch"), sp.get("rail"),
            [(c["runs"], sum(c["crossings"])) for c in sp.get("rail_cells", [])] if sp.get("rail_cells") else None,
            (r.get("gaps") or {}).get("share"), r.get("tier"), r.get("spacing", 0), r.get("pull", 0))
        if r.get("pieces"):
            extra += " pieces=%d" % len(r["pieces"])
    print("%-4s %-5s %-16s w=%5.2f area=%7.1f rag=%5.1f at=(%5.1f,%5.1f) st=%5d top=%5d line=%s %s%s" % (
        r["id"], r["kind"], r["path"], r["width"], r["area"], r["ragged"], r["centroid"][0], r["centroid"][1], n, ntop,
        r["text_line"], ";".join(r["notes"])[:60], extra))
