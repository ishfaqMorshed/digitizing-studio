#!/usr/bin/env python3
"""Review-break step 4: the app's own call, on a COPY of the stored order jobs/6d91704d9d.

    python diag/paint/review-break/appjob.py <engine folder name>

app/engine.py is imported with `digitize` resolving to engines/<name>/digitize.py (what installing the engine
does), and its own run_job() is called on the copy in out/paint/review-break/appjob_<name>/. The server is not
started and jobs/ is only read. Afterwards everything the app reads is checked: job.json, result.json (sheet,
checks, seconds, format), design_stitches.json through player_data(), preview, thumb, match picture, vector,
worksheet PDF and the export zip."""
import io
import json
import resource
import shutil
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
name = sys.argv[1]
src = ROOT / "jobs/6d91704d9d"
job = ROOT / "out/paint/review-break" / ("appjob_" + name)
if job.exists():
    shutil.rmtree(job)
job.mkdir(parents=True)
for f in ("order.json", "job.json", "artwork.png"):
    shutil.copy(src / f, job / f)
sys.path.insert(0, str(ROOT))                      # paint_bench, bench (as the server does)
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT / "engines" / name))   # `import digitize` in app/engine.py finds this engine first
import digitize as d
assert Path(d.__file__).resolve() == (ROOT / "engines" / name / "digitize.py").resolve(), d.__file__
import engine

order = json.loads((job / "order.json").read_text())
print("order:", order)
t0 = time.time()
out = engine.run_job(job)
print("run_job: %.1f s, peak %.0f MB" % (time.time() - t0, resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6))
print("job.json:", json.dumps(out))
problems = []
if out["status"] != "Needs review":
    problems.append("status is %r, error %r" % (out["status"], out.get("error")))
else:
    res = json.loads((job / "result.json").read_text())
    for k in ("sheet", "checks", "seconds", "format"):
        if k not in res:
            problems.append("result.json lacks " + k)
    s = res["sheet"]
    for k in ("source", "placement", "fabric", "machine", "software", "files", "width_mm", "height_mm", "stitches", "colour_changes",
              "trims", "colours", "edge_match", "notes", "warnings", "decisions"):
        if k not in s:
            problems.append("sheet lacks " + k)
    if "match_within_tolerance_pct" not in s.get("edge_match", {}):
        problems.append("edge_match lacks match_within_tolerance_pct (the review screen prints it)")
    for c in s["colours"]:
        for k in ("order", "name", "hex", "stitches"):
            if k not in c:
                problems.append("colour row lacks " + k)
    print("seconds", res["seconds"], "format", res["format"])
    print("sheet: %s x %s mm, %s stitches, %s colour changes, %s trims, %d colour rows, %d threads" % (
        s["width_mm"], s["height_mm"], s["stitches"], s["colour_changes"], s["trims"], len(s["colours"]), len({c["hex"] for c in s["colours"]})))
    print("edge_match:", s["edge_match"])
    for c in res["checks"]:
        print("  check %-20s %-5s %s (target %s)" % (c["name"], c["ok"], c["value"], c["target"]))
    print("failed checks:", sum(1 for c in res["checks"] if c["ok"] is False), "of", len(res["checks"]))
    for n_ in s["notes"]:
        print("  NOTE:", n_)
    for w in s["warnings"]:
        print("  WARNING:", w)
    print("decision rows:", len(s["decisions"]), "kinds:", sorted({str(r.get("kind")) for r in s["decisions"]}))
    print("files named on the sheet:", s["files"])
    for f in s["files"] + ["design_stitches.json", "design_preview.png", "design_thumb.png", "design_match.png", "design_vector.svg",
                           "design_worksheet.json", "design.dst"]:
        p = job / f
        print("  %-26s %s" % (f, "%d bytes" % p.stat().st_size if p.exists() else "MISSING"))
        if not p.exists():
            problems.append("missing file " + f)
    from PIL import Image
    for f in ("design_preview.png", "design_thumb.png", "design_match.png"):
        if (job / f).exists():
            print("  %s size %s" % (f, Image.open(job / f).size))
    pd = engine.player_data(job)
    segs = sum(len(c["segments"]) for c in pd["colours"])
    pts = sum(len(sg) // 2 for c in pd["colours"] for sg in c["segments"])
    print("player_data: %d colours, %d segments, %d points, bounds %s" % (len(pd["colours"]), segs, pts, [round(v, 1) for v in pd["bounds"]]))
    empty = [c["name"] for c in pd["colours"] if not c["segments"]]
    if empty:
        problems.append("player colours without segments: %s" % empty)
    print("player JSON size: %.1f MB" % (len(json.dumps(pd)) / 1e6))
    pdf = engine.worksheet_pdf(job)
    print("worksheet.pdf:", pdf.stat().st_size, "bytes")
    data, zname = engine.export_zip(job, ["dst", res["format"], "pes", "jef", "exp", "vp3", "xxx", "u01", "tbf", "pec"])
    z = zipfile.ZipFile(io.BytesIO(data))
    print("export zip %s: %s" % (zname, [(i.filename, i.file_size) for i in z.infolist()]))
    # the checks function on its own, with and without the bare number
    pat, _ = engine.pattern_for(job)
    for bare in (None, 0.0, 99.0):
        engine.checks(s, pat, bare)
    # worksheet written by the engine and the sheet in result.json must agree
    ws = json.loads((job / "design_worksheet.json").read_text())
    if ws != s:
        diff = [k for k in set(ws) | set(s) if ws.get(k) != s.get(k)]
        problems.append("design_worksheet.json and result.json sheet differ in %s" % diff)
print("PROBLEMS:", problems if problems else "none")
