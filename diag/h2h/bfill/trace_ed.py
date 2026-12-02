#!/usr/bin/env python3
"""Digitizer's stitches under 0.5 mm, traced back with the engine's OWN labels (which object, which stitch
method, underlay / top / hidden walk / lock, and whether it is the link stitch between two fill rows).

    <ED python> diag/h2h/bfill/trace_ed.py [fqs,bull,...]

The engine is run read-only with its fill generator replaced by an identical copy that only notes its
row-link stitches; the result is checked against out/h2h/theirs (same stitch count) before counting.
"""
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import edlib
from edlib import common, threads


def method_of(r):
    k = r.kind
    if k != "satin":
        if k == "fill" and getattr(r, "_flow", None):
            return "fill (flow sections)"
        return k
    if getattr(r, "satin_mode", "turning") == "fixed":
        return "satin (fixed angle)"
    if getattr(r, "_satin", None):
        return "satin (turning column)"
    if getattr(r, "_split", None):
        return "satin (split pieces, zig-zag)"
    return "satin-width shape sewn as tatami rows"


def trace(case, charts):
    edlib.install("asis", record=True)
    an, proj, job, secs = edlib.run_case(case, charts)
    links = dict(edlib.LINKS)
    edlib.uninstall()
    meth = {}
    for r in job._regions:
        meth.setdefault(r.obj["id"], method_of(r))
    seg_label = {}
    for oid, info in job.objects.items():
        for (trim, pts, walks), kinds in zip(info.get("sewn", []), info.get("sewn_kinds", [])):
            layer = ["join"] * (len(pts) - 1)
            for i, j, kind in kinds:
                for k in range(i, j):
                    if 0 <= k < len(layer):
                        layer[k] = kind
            for i, j in walks:
                for k in range(i, j):
                    if 0 <= k < len(layer):
                        layer[k] = "walk"
            for k, lay in enumerate(layer):
                seg_label[edlib._key(pts[k], pts[k + 1])] = (meth.get(oid, "?"), lay)
    lens = edlib.dst_lengths(job)
    total = len(lens)
    cnt5, cnt3, cnt0 = Counter(), Counter(), Counter()
    for bi, si, k, L in lens:
        if L >= 0.5:
            continue
        sw = job.blocks[bi][1][si]
        n = len(sw) - 1
        if k < 2 or k >= n - 2:
            lab = ("lock stitch (tie-in / tie-off, 0.5 mm in the engine)",)
        else:
            key, yek = edlib._key(sw[k], sw[k + 1]), edlib._key(sw[k + 1], sw[k])
            m, lay = seg_label.get(key, ("?", "?"))
            link = links.get(key) or links.get(yek)      # a path may be sewn end to start
            if link == "turn":
                lab = (m, lay, "LINK stitch between two rows")
            elif link == "short_row":
                lab = (m, lay, "a whole row shorter than 0.5 mm")
            else:
                lab = (m, lay, "")
        cnt5[lab] += 1
        if L < 0.3:
            cnt3[lab] += 1
        if L < 1e-9:
            cnt0[lab] += 1
    ref = json.loads((common.OUT / "theirs" / (case["name"] + "_meta.json")).read_text())["stats"]["stitches"]
    return dict(case=case["name"], stitches=total, stitches_in_h2h_run=ref, same_as_h2h=bool(job.stats["stitches"] == ref),
                short=sum(cnt5.values()), short_pct=round(100.0 * sum(cnt5.values()) / total, 2),
                zero=sum(cnt0.values()),
                rows=[dict(where=" | ".join(x for x in lab if x), n=n, pct_of_all=round(100.0 * n / total, 2), under_03=cnt3.get(lab, 0), zero=cnt0.get(lab, 0))
                      for lab, n in cnt5.most_common()])


def main():
    only = sys.argv[1] if len(sys.argv) > 1 else "fqs,bull,saints,tiger,badge"
    out = common.OUT / "x-bfill"
    charts = threads.Charts(out / "thread-charts")
    res = []
    for case in common.cases(only, "theirs"):
        r = trace(case, charts)
        res.append(r)
        print("\n%s: %d stitches (h2h run %d, identical count: %s), %d under 0.5 mm = %.2f %%" % (
            r["case"], r["stitches"], r["stitches_in_h2h_run"], r["same_as_h2h"], r["short"], r["short_pct"]))
        for row in r["rows"]:
            if row["n"] >= max(3, 0.01 * r["short"]):
                print("   %5d  %5.2f %%  (under 0.3 mm: %4d, zero length: %4d)   %s" % (row["n"], row["pct_of_all"], row["under_03"], row["zero"], row["where"]))
    name = "trace_ed.json" if len(res) >= 5 else "trace_ed_%s.json" % "_".join(r["case"] for r in res)
    (edlib.ROOT / "diag/h2h/bfill" / name).write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
