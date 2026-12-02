"""Reviewer's contract check: drive the engine THROUGH app/engine.py (run_job, pattern_for, player_data,
worksheet_pdf, export_zip), exactly as the web app does, with the engine under test standing in for
the module name `digitize`. No server is started; job folders are created under
diag/review-foundation/jobs/<engine>/ (the real jobs/ folder is only read).

    .venv/bin/python diag/review-foundation/contract_review.py <engine folder> <tag>

Writes diag/review-foundation/contract_<tag>.json for comparison between engines."""
import importlib.util
import inspect
import json
import shutil
import sys
import time
from pathlib import Path

import pyembroidery as pe

sys.path.insert(0, str(Path(__file__).parent))
from rev_common import ROOT, HERE, load_engine

engine_dir, tag = Path(sys.argv[1]), sys.argv[2]
eng = load_engine(engine_dir, "digitize")
sys.modules["digitize"] = eng                      # what `import digitize as d` in app/engine.py will get
spec = importlib.util.spec_from_file_location("app_engine", ROOT / "app/engine.py")
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)
assert app.d is eng

out = dict(engine=str(engine_dir), signature=str(inspect.signature(eng.digitize)),
           build_pattern_signature=str(inspect.signature(eng.build_pattern)),
           names={n: hasattr(eng, n) for n in ("FABRICS", "PLACEMENT_FABRIC", "MACHINE_FORMATS", "machine_format", "build_pattern", "PPM", "BG")},
           PPM=eng.PPM, BG=eng.BG, PLACEMENT_FABRIC=eng.PLACEMENT_FABRIC, MACHINE_FORMATS=[list(x) for x in eng.MACHINE_FORMATS],
           FABRICS={k: dict(v) for k, v in eng.FABRICS.items()},
           machine_format={m: eng.machine_format(m) for m in (None, "", "Tajima", "Brother PE800", "Janome 500E", "Bernina 700", "Melco", "Barudan", "unknown")},
           jobs={})

real = ROOT / "jobs"
ORDERS = []
for jid in ("7553c35c4f", "853e918421", "0f56094d9e"):
    ORDERS.append((jid, real / jid / "artwork.png", json.loads((real / jid / "order.json").read_text())))
base_order = dict(width_mm=None, height_mm=None, machine="", software="", placement="", fabric="", thread_colours=[], text="", bold=0, base_fill=True)
ORDERS += [
    ("frog_text_threads", ROOT / "samples/frog_input.webp",
     dict(base_order, artwork="artwork.webp", height_mm=72.1, machine="Brother PE800", placement="patch", text="GO FROGS",
          thread_colours=["#000000", "#ffffff", "#7ac943", "#ff7bac", "#662d91", "#c1272d"])),
    ("bull_threads_bold_nobase", ROOT / "samples/bull_input.png",
     dict(base_order, artwork="artwork.png", width_mm=67.0, machine="Janome 500E", placement="left-chest", software="Hatch",
          thread_colours=["#cc0000", "#000000", "#ffffff"], bold=0.3, base_fill=False)),
    ("bull_svg_towel", ROOT / "bench_ref/bull_vector.svg",
     dict(base_order, artwork="artwork.svg", width_mm=90.0, machine="Bernina 700", placement="towel")),
    ("saints_text_threads_twill", ROOT / "samples/saints_input.png",
     dict(base_order, artwork="artwork.png", width_mm=100.0, height_mm=100.0, machine="Tajima", placement="back", text="STORY BOOK SAINTS",
          thread_colours=["#000000", "#c0c0c0", "#d4af37", "#cc0000", "#ff7f00", "#808080", "#fff8dc"], bold=0.1)),
]

jobs_root = HERE / "jobs" / tag
if jobs_root.exists():
    shutil.rmtree(jobs_root)
for jid, art, order in ORDERS:
    jd = jobs_root / jid
    jd.mkdir(parents=True)
    shutil.copy(art, jd / order["artwork"])
    (jd / "order.json").write_text(json.dumps(order))
    (jd / "job.json").write_text(json.dumps(dict(id=jid, name="review " + jid, client="review", status="Processing", error=None)))
    t0 = time.time()
    job = app.run_job(jd)
    sec = time.time() - t0
    rec = dict(status=job["status"], error=job.get("error"), seconds=round(sec, 1), order=order)
    if job["status"] == "Needs review":
        res = json.loads((jd / "result.json").read_text())
        sheet = res["sheet"]
        plan = json.loads((jd / "design_stitches.json").read_text())
        pat, seq = app.pattern_for(jd)
        pd = app.player_data(jd)
        cmds = [s[2] & pe.COMMAND_MASK for s in pat.stitches]
        dst = pe.read(str(jd / "design.dst"))
        dcmds = [s[2] & pe.COMMAND_MASK for s in dst.stitches]
        zdata, zname = app.export_zip(jd, app.FORMAT_IDS)
        import io, zipfile
        znames = sorted(zipfile.ZipFile(io.BytesIO(zdata)).namelist())
        L = [((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5 for c in plan["colours"] for blk in c["blocks"] for a, b in zip(blk, blk[1:])]
        rec.update(sheet_keys=sorted(sheet), colour_keys=sorted(sheet["colours"][0]), edge_match_keys=sorted(sheet["edge_match"]),
                   plan_keys=sorted(plan), plan_colour_keys=sorted(plan["colours"][0]),
                   files=sorted(p.name for p in jd.iterdir() if p.is_file()),
                   stitches=sheet["stitches"], trims=sheet["trims"], colour_changes=sheet["colour_changes"],
                   colours=[(c["name"], c["hex"]) for c in sheet["colours"]],
                   width_mm=sheet["width_mm"], height_mm=sheet["height_mm"], fabric=sheet["fabric"],
                   within=sheet["edge_match"].get("match_within_tolerance_pct"),
                   rebuilt_stitches=cmds.count(pe.STITCH), dst_stitches=dcmds.count(pe.STITCH),
                   rebuilt_trims=cmds.count(pe.TRIM), rebuilt_changes=cmds.count(pe.COLOR_CHANGE),
                   player_colours=len(pd["colours"]), player_segments=sum(len(c["segments"]) for c in pd["colours"]),
                   checks=[(c["name"], c["value"], c["ok"]) for c in res["checks"]],
                   zip_names=znames, format=res["format"], notes=sheet["notes"], warnings=sheet["warnings"],
                   longest_plan_stitch=round(max(L), 2), min_block_len=min(len(b) for c in plan["colours"] for b in c["blocks"]),
                   sheet_types={k: type(v).__name__ for k, v in sheet.items()})
    out["jobs"][jid] = rec
    print("%-28s %-13s %5.1fs  %s" % (jid, job["status"], sec, job.get("error") or
                                       "%d st, %d trims, %d changes, within %.2f, longest %.2f" % (rec["stitches"], rec["trims"], rec["colour_changes"], rec["within"], rec["longest_plan_stitch"])))
(HERE / ("contract_%s.json" % tag)).write_text(json.dumps(out, indent=1, default=str))
