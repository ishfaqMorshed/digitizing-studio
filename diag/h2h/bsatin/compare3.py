#!/usr/bin/env python3
"""bsatin: satin columns of the three sources with one ruler (satinlib.summarise2).
Digitizer: its own satin 'top' paths (trace_satin.py). Studio: the satin its functions laid (trace_studio.py),
after its own clean-up rule (points closer than 0.3 mm dropped). Hand-digitized bull: zig-zag runs found in the DST."""
import json, sys, math
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
import satinlib as S
ROOT = Path(__file__).resolve().parents[3]
X = ROOT / "out/h2h/x-bsatin"
res = {}


def as_run(path):
    p, th = S.throws(path)
    if len(th) < 3:
        return None
    pts = np.array([p[th[0][0]]] + [p[b] for _a, b, _n, _l in th])
    ln = [float(np.hypot(*(p[b] - p[a]))) for a, b, _n, _l in th]
    return dict(pts=pts, parts=[n for _a, _b, n, _l in th], lengths=ln)


def clean(pts, min_len=0.3):          # digitize.py clean_block
    out = [pts[0]]
    for p in pts[1:-1]:
        if math.dist(out[-1], p) >= min_len:
            out.append(p)
    if math.dist(out[-1], pts[-1]) > 0.05:
        out.append(pts[-1])
    return out


def put(name, runs, note=""):
    s = S.summarise2([r for r in runs if r])
    res[name] = s
    S.show(name, s)
    if note:
        print("%-22s %s" % ("", note))


cases = sys.argv[1:] or ["saints", "tiger", "monogram", "frog", "bull"]
for case in cases:
    print("=========", case)
    t = json.loads((X / (case + "_trace.json")).read_text())
    groups = {}
    for r in t["regions"]:
        if r["kind"] != "satin":
            continue
        for k, p in r["paths"]:
            if k == "top" and len(p) > 3:
                groups.setdefault("Digitizer %s all satin" % case, []).append(as_run(p))
                groups.setdefault("Digitizer %s %s" % (case, r["path"]), []).append(as_run(p))
                if r.get("text_line") is not None:
                    groups.setdefault("Digitizer %s lettering lines" % case, []).append(as_run(p))
    for k in sorted(groups):
        put(k, groups[k])
    f = X / (case + "_studio_satin.json")
    if f.exists():
        d = json.loads(f.read_text())
        groups = {}
        for e in d["log"]:
            if e["tag"].startswith("rejected") or e["tag"] == "underlay-zigzag" or len(e["pts"]) < 4:
                continue
            pts = clean(e["pts"])
            if e["tag"] == "blob-satin":           # underlay and top in one path: keep the dense zig-zag
                rs = S.satin_runs(pts, min_throws=4)
            else:
                rs = [as_run(pts)]
            groups.setdefault("Studio %s all satin" % case, []).extend(rs)
            groups.setdefault("Studio %s %s" % (case, e["tag"]), []).extend(rs)
        for k in sorted(groups):
            n68 = sum(int((np.asarray(r["lengths"]) > 6.8).sum()) for r in groups[k] if r)
            put(k, groups[k], "stitches over 6.8 mm (the engine then splits them in a brick pattern): %d" % n68)
man = S.read_dst(ROOT / "samples/manual_bull/bull_manual.dst")
runs = []
for bl in man:
    for b in bl:
        runs += S.satin_runs(b)
print("=========")
put("Hand-digitized bull", runs)
(X / "compare3.json").write_text(json.dumps(res, indent=1))
