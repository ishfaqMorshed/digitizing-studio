#!/usr/bin/env python3
"""Digitizing Studio - Release 1 web app.

On the studio Mac:  .venv/bin/python app/server.py      then open http://127.0.0.1:8765
Online:             the web host serves `app` below (README.md, "Online"); cloud.py holds the login and the store.

An order (artwork + details) becomes a job. The pipeline runs and the review screen shows the result: preview,
stitch player, checks, match report and exports. On the Mac a job is a folder in jobs/ and runs in the
background; online it is a row and files in Supabase and runs inside a request of its own.
"""
import io
import json
import os
import shutil
import sys
import threading
import time
import traceback
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from flask import Flask, Response, abort, g, jsonify, redirect, request, send_file, send_from_directory, stream_with_context  # noqa: E402

import digitize as d  # noqa: E402
import engine  # noqa: E402
import cloud  # noqa: E402

STATIC = Path(__file__).resolve().parent / "static"
ARTWORK_TYPES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".svg"}
# what the online store keeps of a finished job, beside the artwork: all the screen and the download need
KEPT = ("design_stitches.json", "design_preview.png", "design_thumb.png", "design_match.png", "player.json")


class LocalStore:
    """Jobs on this computer (the studio Mac): one folder per job in jobs/, holding job.json, order.json,
    result.json and every file of the job."""
    cloud = False

    def __init__(self, root):
        self.root = root
        root.mkdir(exist_ok=True)

    def list(self):
        return [engine.read_json(p / "job.json") for p in self.root.iterdir() if (p / "job.json").exists()]

    def get(self, job_id):
        p = self.root / job_id
        if not (p / "job.json").exists():
            return None
        return dict(job=engine.read_json(p / "job.json"), order=engine.read_json(p / "order.json"),
                    result=engine.read_json(p / "result.json"))

    def new(self, job_id):
        p = self.root / job_id
        p.mkdir()
        return p

    def add(self, job_id, job, order):
        self.put(job_id, job=job, order=order)

    def put(self, job_id, job=None, order=None, queue=False):
        p = self.root / job_id
        if job is not None:
            engine.write_json(p / "job.json", job)
        if order is not None:
            engine.write_json(p / "order.json", order)

    def folder(self, job_id, rec=None, *names):
        return self.root / job_id


app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024
_lock = threading.Lock()                         # the pipeline is CPU-bound: one job at a time
if cloud.ENABLED:
    store = cloud.Store()
    cloud.install(app, STATIC)                   # the login, in front of everything below
else:
    # The studio Mac: jobs in a folder, no login. Never on a web host: there, without the Supabase settings,
    # the app serves nothing at all rather than run open to everybody.
    HOST_SIGNS = ("VERCEL", "VERCEL_ENV", "VERCEL_URL", "AWS_LAMBDA_FUNCTION_NAME", "LAMBDA_TASK_ROOT")
    try:
        store = None if any(os.environ.get(k) for k in HOST_SIGNS) else LocalStore(ROOT / "jobs")
    except OSError:                              # a host's disk cannot be written to: not the studio Mac either
        store = None
    if store is None:
        @app.before_request
        def not_set_up():
            return Response("Digitizing Studio is not set up on this host yet. Add the settings SUPABASE_URL and "
                            "SUPABASE_PUBLISHABLE_KEY in the host's project settings, then deploy again.\n",
                            status=503, mimetype="text/plain")


def need(job_id):
    """The stored job (job, order, result), or 404."""
    rec = store.get(job_id) if job_id.isascii() and job_id.isalnum() else None
    if rec is None:
        abort(404)
    return rec


def folder(job_id, rec, *names):
    """The job's folder with these files in it, or 404 when one of them does not exist."""
    try:
        return store.folder(job_id, rec, *names)
    except FileNotFoundError:
        abort(404)


def start(job_id):
    """Run the job. On the Mac: in the background, one job at a time. Online the browser asks for the run in a
    request of its own (/run below), because the host gives a request no time after its answer has been sent."""
    if store.cloud:
        return
    p = store.folder(job_id)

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


def new_job(job_id, name, client):
    return dict(id=job_id, name=name, client=client, status="Processing",
                created=time.strftime("%Y-%m-%d %H:%M"), created_ts=time.time(), error=None)


@app.errorhandler(400)
@app.errorhandler(404)
@app.errorhandler(409)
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
                   machines=sorted({k.title() for k, _ in d.MACHINE_FORMATS}),
                   cloud=store.cloud, user=g.get("email") if store.cloud else None,
                   run_limit_s=cloud.RUN_LIMIT_S if store.cloud else None)


@app.get("/api/jobs")
def list_jobs():
    return jsonify(sorted(store.list(), key=lambda j: j.get("created_ts", 0), reverse=True))


@app.post("/api/uploads")
def new_upload():
    """Online only: where the browser sends the artwork of a new order. The file goes straight into the store,
    not through this app: the host passes no more than 4.5 MB in one request."""
    if not store.cloud:
        abort(404)
    ext = Path(str((request.get_json(silent=True) or {}).get("filename") or "")).suffix.lower()
    if ext not in ARTWORK_TYPES:
        abort(400, "Artwork must be PNG, JPG, WEBP, BMP or SVG.")
    job_id = uuid.uuid4().hex[:10]
    return jsonify(upload=job_id, url=store.upload_link(job_id, "artwork" + ext))


@app.post("/api/jobs")
def create_job():
    if store.cloud:                                      # the artwork is in the store already (/api/uploads)
        f, job_id, filename = None, request.form.get("upload") or "", request.form.get("filename") or ""
        if not (job_id.isascii() and job_id.isalnum()):
            abort(400, "Choose an artwork file.")
    else:
        f = request.files.get("artwork")
        job_id, filename = uuid.uuid4().hex[:10], (f.filename if f else "")
    if not filename:
        abort(400, "Choose an artwork file.")
    ext = Path(filename).suffix.lower()
    if ext not in ARTWORK_TYPES:
        abort(400, "Artwork must be PNG, JPG, WEBP, BMP or SVG.")
    if ext != ".svg" and not number(request.form.get("width_mm")) and not number(request.form.get("height_mm")):
        abort(400, "Give a width or a height in millimetres.")
    artwork = "artwork" + ext
    order = order_from_form(request.form, artwork)       # validate before anything is stored
    if store.cloud:
        if not store.exists(job_id, artwork):
            abort(400, "The artwork did not arrive. Choose the file again.")
        if store.get(job_id):
            abort(409, "This order was sent already.")
    else:
        f.save(store.new(job_id) / artwork)
    name = (request.form.get("name") or Path(filename).stem).strip()[:80] or "Design"
    job = new_job(job_id, name, (request.form.get("client") or "").strip()[:80])
    store.add(job_id, job, order)
    start(job_id)
    return jsonify(job), 201


@app.post("/api/jobs/<job_id>/run")
def run_job(job_id):
    """Online only: run the pipeline for a waiting job inside this request, then put its files and its result in
    the store. The browser asks for this right after an order, a re-run or a copy, and watches the job as usual."""
    if not store.cloud:
        abort(404)
    rec = need(job_id)
    if not store.claim(job_id):
        abort(409, "This job is running already, or has finished.")
    job, result, p = dict(rec["job"]), None, None
    try:
        p = store.folder(job_id, rec, rec["order"]["artwork"])
        job = engine.run_job(p)
        if job["status"] != "Failed":
            (p / "player.json").write_text(json.dumps(engine.player_data(p), separators=(",", ":"), default=float))
            store.upload(job_id, p, KEPT)
            result = engine.read_json(p / "result.json")
    except Exception as e:                               # the job is always left in a final state
        traceback.print_exc()
        result = None
        job.update(status="Failed", error="%s: %s" % (type(e).__name__, e), updated=time.strftime("%Y-%m-%d %H:%M"))
    job["rev"] = int(time.time())                        # changes with every run: the screen's pictures follow it
    store.finish(job_id, p, job, result)
    return jsonify(job)


@app.get("/api/jobs/<job_id>")
def get_job(job_id):
    rec = need(job_id)
    return jsonify(job=rec["job"], order=rec["order"], result=rec["result"])


@app.post("/api/jobs/<job_id>/rerun")
def rerun(job_id):
    rec = need(job_id)
    old, job = rec["order"], rec["job"]
    if store.cloud and job["status"] == "Processing":
        abort(400, "This job is still running.")
    order = order_from_form(request.form, old["artwork"])
    if not old["artwork"].endswith(".svg") and not order["width_mm"] and not order["height_mm"]:
        abort(400, "Give a width or a height in millimetres.")
    job.update(name=(request.form.get("name") or job["name"]).strip()[:80],
               client=(request.form.get("client") or "").strip()[:80], status="Processing", error=None)
    store.put(job_id, job=job, order=order, queue=True)
    start(job_id)
    return jsonify(job)


@app.post("/api/jobs/<job_id>/copy")
def copy_job(job_id):
    """A new job from this job's artwork with the order details in the form: the same design at another size
    (the size note's "Try it at ... mm"). The job it was made from is left as it is."""
    rec = need(job_id)
    old, was = rec["order"], rec["job"]
    order = order_from_form(request.form, old["artwork"])
    if not old["artwork"].endswith(".svg") and not order["width_mm"] and not order["height_mm"]:
        abort(400, "Give a width or a height in millimetres.")
    new_id = uuid.uuid4().hex[:10]
    if store.cloud:
        store.copy(job_id, old["artwork"], new_id)
    else:
        shutil.copyfile(store.folder(job_id) / old["artwork"], store.new(new_id) / old["artwork"])
    job = new_job(new_id, (request.form.get("name") or was["name"]).strip()[:80] or "Design",
                  (request.form.get("client") or "").strip()[:80])
    store.add(new_id, job, order)
    start(new_id)
    return jsonify(job), 201


@app.post("/api/jobs/<job_id>/status")
def set_status(job_id):
    job = need(job_id)["job"]
    status = (request.get_json(silent=True) or {}).get("status")
    if status not in ("Needs review", "Approved", "Delivered"):
        abort(400, "Status must be Needs review, Approved or Delivered.")
    if job["status"] in ("Processing", "Failed"):
        abort(400, "This job has no result to approve.")
    job["status"] = status
    store.put(job_id, job=job)
    return jsonify(job)


def to_file(job_id, name, keep_s=0):
    """Online: send the browser to the file in the store, by a link that works for an hour."""
    url = store.link(job_id, name)
    if not url:
        abort(404)
    resp = redirect(url, 302)
    resp.headers["Cache-Control"] = "private, max-age=%d" % keep_s if keep_s else "no-store"
    return resp


@app.get("/api/jobs/<job_id>/stitches")
def stitches(job_id):
    rec = need(job_id)
    if store.cloud:                                      # made once, at the end of the run (run_job above)
        return to_file(job_id, "player.json")
    p = store.folder(job_id, rec)
    if not (p / "design_stitches.json").exists():
        abort(404)
    return jsonify(engine.player_data(p))


@app.get("/api/jobs/<job_id>/file/<kind>")
def job_file(job_id, kind):
    rec = need(job_id)
    names = dict(preview="design_preview.png", thumb="design_thumb.png", match="design_match.png",
                 artwork=rec["order"]["artwork"])
    if kind not in names:
        abort(404)
    if store.cloud:                                      # the list's small pictures change address with every run
        return to_file(job_id, names[kind], keep_s=1800 if kind == "thumb" else 0)
    p = store.folder(job_id, rec)
    if not (p / names[kind]).exists():
        abort(404)
    return send_file(p / names[kind], max_age=0)


@app.get("/api/jobs/<job_id>/worksheet.pdf")
def worksheet(job_id):
    rec = need(job_id)
    if not rec["result"]:
        abort(404)
    p = folder(job_id, rec, "design_preview.png")
    return send_file(engine.worksheet_pdf(p), mimetype="application/pdf", max_age=0)


@app.get("/api/jobs/<job_id>/export")
def export(job_id):
    rec = need(job_id)
    if not rec["result"]:
        abort(404)
    formats = [f for f in (request.args.get("formats") or "").split(",") if f in engine.FORMAT_IDS]
    if not formats:
        abort(400, "Choose at least one format.")
    data, name = engine.export_zip(folder(job_id, rec, "design_stitches.json", "design_preview.png"), formats)
    if store.cloud:                                      # sent in pieces: the host's 4.5 MB limit is per piece
        pieces = (data[i:i + 262144] for i in range(0, len(data), 262144))
        return Response(stream_with_context(pieces), mimetype="application/zip",
                        headers={"Content-Disposition": "attachment; filename=%s" % name})
    return send_file(io.BytesIO(data), mimetype="application/zip", as_attachment=True, download_name=name)


if __name__ == "__main__":
    if not store.cloud:
        # jobs left mid-run by a previous stop are marked failed so they can be re-run
        for jp in store.root.iterdir():
            j = engine.read_json(jp / "job.json")
            if j and j.get("status") == "Processing":
                j.update(status="Failed", error="The app stopped while this job was running. Run it again.")
                engine.write_json(jp / "job.json", j)
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT") or 8765), debug=False, threaded=True)
