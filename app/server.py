#!/usr/bin/env python3
"""Digitizing Studio - Release 1 web app.

Run:  .venv/bin/python app/server.py      then open http://127.0.0.1:8765

An order (artwork + details) becomes a job. The pipeline runs in the background and the
review screen shows the result: preview, stitch player, checks, match report and exports.
"""
import io
import shutil
import sys
import threading
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from flask import Flask, abort, jsonify, request, send_file, send_from_directory  # noqa: E402

import digitize as d  # noqa: E402
import engine  # noqa: E402

JOBS = ROOT / "jobs"
JOBS.mkdir(exist_ok=True)
STATIC = Path(__file__).resolve().parent / "static"
ARTWORK_TYPES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".svg"}

app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024
_lock = threading.Lock()                         # the pipeline is CPU-bound: one job at a time


def job_dir(job_id):
    if not job_id.isalnum():
        abort(404)
    p = JOBS / job_id
    if not (p / "job.json").exists():
        abort(404)
    return p


def start(p):
    def work():
        with _lock:
            engine.run_job(p)
    threading.Thread(target=work, daemon=True).start()


def number(v):
    try:
        v = float(v)
        return v if v > 0 else None
    except (TypeError, ValueError):
        return None


MIN_SIZE_MM = 8          # a design narrower or lower than this cannot be embroidered; almost always a unit mix-up


def order_from_form(form, artwork):
    colours = [c.strip() for c in (form.get("thread_colours") or "").replace(";", ",").split(",") if c.strip()]
    colours = [c if c.startswith("#") else "#" + c for c in colours]
    bad = [c for c in colours if len(c) != 7 or any(ch not in "0123456789abcdefABCDEF" for ch in c[1:])]
    if bad:
        abort(400, "Thread colours must be hex values such as #cc0000; could not read: %s" % ", ".join(bad))
    placement = form.get("placement") or ""
    for label, v in (("Width", number(form.get("width_mm"))), ("Height", number(form.get("height_mm")))):
        if v and v < MIN_SIZE_MM:
            abort(400, "%s is %g mm. Sizes are in millimetres, and under %g mm is too small to embroider: "
                       "for 5 cm enter 50, for 5 inches enter 127." % (label, v, MIN_SIZE_MM))
    order = dict(artwork=artwork, width_mm=number(form.get("width_mm")), height_mm=number(form.get("height_mm")),
                 machine=(form.get("machine") or "").strip(), software=(form.get("software") or "").strip(),
                 placement=placement if placement in engine.PLACEMENTS else "",
                 fabric=form.get("fabric") if form.get("fabric") in d.FABRICS else "",
                 thread_colours=colours, text=(form.get("text") or "").strip(),
                 bold=number(form.get("bold")) or 0, base_fill=form.get("base_fill", "on") in ("on", "true", "1"))
    return order


@app.errorhandler(400)
@app.errorhandler(404)
@app.errorhandler(413)
def json_error(e):
    return jsonify(error=getattr(e, "description", str(e))), e.code


@app.get("/")
def index():
    return send_from_directory(STATIC, "index.html")


@app.get("/static/<path:name>")
def static_file(name):
    return send_from_directory(STATIC, name)


@app.get("/api/meta")
def meta():
    return jsonify(formats=[dict(id=f, machines=m, colours=engine.FORMAT_COLOURS.get(f, "none")) for f, m in engine.FORMATS],
                   statuses=engine.STATUSES,
                   placements=engine.PLACEMENTS, fabrics=sorted(d.FABRICS),
                   placement_fabric=d.PLACEMENT_FABRIC,
                   machines=sorted({k.title() for k, _ in d.MACHINE_FORMATS}))


@app.get("/api/jobs")
def list_jobs():
    jobs = [engine.read_json(p / "job.json") for p in JOBS.iterdir() if (p / "job.json").exists()]
    return jsonify(sorted(jobs, key=lambda j: j.get("created_ts", 0), reverse=True))


@app.post("/api/jobs")
def create_job():
    f = request.files.get("artwork")
    if not f or not f.filename:
        abort(400, "Choose an artwork file.")
    ext = Path(f.filename).suffix.lower()
    if ext not in ARTWORK_TYPES:
        abort(400, "Artwork must be PNG, JPG, WEBP, BMP or SVG.")
    if ext != ".svg" and not number(request.form.get("width_mm")) and not number(request.form.get("height_mm")):
        abort(400, "Give a width or a height in millimetres.")
    artwork = "artwork" + ext
    order = order_from_form(request.form, artwork)       # validate before anything is stored
    job_id = uuid.uuid4().hex[:10]
    p = JOBS / job_id
    p.mkdir()
    f.save(p / artwork)
    name = (request.form.get("name") or Path(f.filename).stem).strip()[:80] or "Design"
    job = dict(id=job_id, name=name, client=(request.form.get("client") or "").strip()[:80], status="Processing",
               created=time.strftime("%Y-%m-%d %H:%M"), created_ts=time.time(), error=None)
    engine.write_json(p / "job.json", job)
    engine.write_json(p / "order.json", order)
    start(p)
    return jsonify(job), 201


@app.get("/api/jobs/<job_id>")
def get_job(job_id):
    p = job_dir(job_id)
    return jsonify(job=engine.read_json(p / "job.json"), order=engine.read_json(p / "order.json"),
                   result=engine.read_json(p / "result.json"))


@app.post("/api/jobs/<job_id>/rerun")
def rerun(job_id):
    p = job_dir(job_id)
    old = engine.read_json(p / "order.json")
    order = order_from_form(request.form, old["artwork"])
    if not old["artwork"].endswith(".svg") and not order["width_mm"] and not order["height_mm"]:
        abort(400, "Give a width or a height in millimetres.")
    job = engine.read_json(p / "job.json")
    job.update(name=(request.form.get("name") or job["name"]).strip()[:80],
               client=(request.form.get("client") or "").strip()[:80], status="Processing", error=None)
    engine.write_json(p / "job.json", job)
    engine.write_json(p / "order.json", order)
    start(p)
    return jsonify(job)


@app.post("/api/jobs/<job_id>/copy")
def copy_job(job_id):
    """A new job from this job's artwork with the order details in the form: the same design at another size
    (the size note's "Try it at ... mm"). The job it was made from is left as it is."""
    src = job_dir(job_id)
    old = engine.read_json(src / "order.json")
    order = order_from_form(request.form, old["artwork"])
    if not old["artwork"].endswith(".svg") and not order["width_mm"] and not order["height_mm"]:
        abort(400, "Give a width or a height in millimetres.")
    new_id = uuid.uuid4().hex[:10]
    p = JOBS / new_id
    p.mkdir()
    shutil.copyfile(src / old["artwork"], p / old["artwork"])
    was = engine.read_json(src / "job.json")
    job = dict(id=new_id, name=((request.form.get("name") or was["name"]).strip()[:80] or "Design"),
               client=(request.form.get("client") or "").strip()[:80], status="Processing",
               created=time.strftime("%Y-%m-%d %H:%M"), created_ts=time.time(), error=None)
    engine.write_json(p / "job.json", job)
    engine.write_json(p / "order.json", order)
    start(p)
    return jsonify(job), 201


@app.post("/api/jobs/<job_id>/status")
def set_status(job_id):
    p = job_dir(job_id)
    status = (request.get_json(silent=True) or {}).get("status")
    if status not in ("Needs review", "Approved", "Delivered"):
        abort(400, "Status must be Needs review, Approved or Delivered.")
    job = engine.read_json(p / "job.json")
    if job["status"] in ("Processing", "Failed"):
        abort(400, "This job has no result to approve.")
    job["status"] = status
    engine.write_json(p / "job.json", job)
    return jsonify(job)


@app.get("/api/jobs/<job_id>/stitches")
def stitches(job_id):
    p = job_dir(job_id)
    if not (p / "design_stitches.json").exists():
        abort(404)
    return jsonify(engine.player_data(p))


@app.get("/api/jobs/<job_id>/file/<kind>")
def job_file(job_id, kind):
    p = job_dir(job_id)
    order = engine.read_json(p / "order.json")
    names = dict(preview="design_preview.png", thumb="design_thumb.png", match="design_match.png",
                 artwork=order["artwork"])
    if kind not in names or not (p / names[kind]).exists():
        abort(404)
    return send_file(p / names[kind], max_age=0)


@app.get("/api/jobs/<job_id>/worksheet.pdf")
def worksheet(job_id):
    p = job_dir(job_id)
    if not (p / "result.json").exists():
        abort(404)
    return send_file(engine.worksheet_pdf(p), mimetype="application/pdf", max_age=0)


@app.get("/api/jobs/<job_id>/export")
def export(job_id):
    p = job_dir(job_id)
    if not (p / "result.json").exists():
        abort(404)
    formats = [f for f in (request.args.get("formats") or "").split(",") if f in engine.FORMAT_IDS]
    if not formats:
        abort(400, "Choose at least one format.")
    data, name = engine.export_zip(p, formats)
    return send_file(io.BytesIO(data), mimetype="application/zip", as_attachment=True, download_name=name)


if __name__ == "__main__":
    # jobs left mid-run by a previous stop are marked failed so they can be re-run
    for jp in JOBS.iterdir():
        j = engine.read_json(jp / "job.json")
        if j and j.get("status") == "Processing":
            j.update(status="Failed", error="The app stopped while this job was running. Run it again.")
            engine.write_json(jp / "job.json", j)
    app.run(host="127.0.0.1", port=8765, debug=False, threaded=True)
