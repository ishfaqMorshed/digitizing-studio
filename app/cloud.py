"""Digitizing Studio online: the team login and the job store in Supabase.

On the studio Mac nothing here is used: jobs are folders in jobs/ and there is no login. When SUPABASE_URL and
SUPABASE_PUBLISHABLE_KEY are set (on the web host), everybody signs in, a job is a row in the "jobs" table and its
files are objects in the private "jobs" bucket (supabase/schema.sql sets both up).

The app holds no secret key. It talks to Supabase as the signed-in person, with that person's own token, and the
database's rules let only people on the team list read or write anything. The token lives in a cookie the page's
scripts cannot read.
"""
import base64
import json
import mimetypes
import os
import shutil
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from flask import g, jsonify, redirect, request, send_from_directory

URL = (os.environ.get("SUPABASE_URL") or "").rstrip("/")
KEY = os.environ.get("SUPABASE_PUBLISHABLE_KEY") or os.environ.get("SUPABASE_ANON_KEY") or ""
ENABLED = bool(URL and KEY)
BUCKET = "jobs"
TABLE = "jobs"
# The host stops a request after this long (vercel.json "maxDuration": keep the two the same). A run is one request.
RUN_LIMIT_S = int(os.environ.get("DS_RUN_LIMIT_S") or 300)
QUEUE_LIMIT_S = 90               # a job whose run has not started this long after it was ordered never will
LINK_S = 3600                    # how long a link to a file stays good
AT, RT = "ds_at", "ds_rt"        # cookies: the person's access token and the token that renews it
NOT_ON_LIST = "This account is not on the team list. Ask the studio owner to add your email address."


class Refused(Exception):
    """Supabase answered with an error status."""

    def __init__(self, status, body):
        self.status, self.body = status, body
        try:
            self.data = json.loads(body) if body else {}
        except ValueError:
            self.data = {}
        if not isinstance(self.data, dict):
            self.data = {}
        super().__init__("Supabase answered %s: %s" % (status, (body or b"")[:300]))


def call(method, path, token=None, body=None, raw=None, headers=None, timeout=60, want="json"):
    """One request to Supabase, as the person holding `token` (without one, as nobody: the public key only)."""
    h = {"apikey": KEY, "Authorization": "Bearer " + (token or KEY)}
    data = raw
    if body is not None:
        data = json.dumps(body, default=float).encode()
        h["Content-Type"] = "application/json"
    h.update(headers or {})
    req = urllib.request.Request(URL + path, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            payload = r.read()
    except urllib.error.HTTPError as e:
        raise Refused(e.code, e.read())
    if want == "bytes":
        return payload
    return json.loads(payload) if payload else None


# ---------------------------------------------------------------- who is signed in

def claims(token):
    """What a token says about itself. Not checked here (Supabase checks it on every request made with it);
    used only to know when it runs out."""
    try:
        part = token.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
    except Exception:
        return {}


def seconds_left(token):
    return float(claims(token).get("exp") or 0) - time.time() if token else -1.0


_seen, _seen_lock = {}, threading.Lock()         # token -> who it is, remembered until the token runs out
_renewed = {}                                    # renewing token -> (new session, when): the same answer for requests arriving together


def who(token):
    """The person behind a token: {"token", "email", "member"}, or None when Supabase does not accept it."""
    with _seen_lock:
        hit = _seen.get(token)
        for t in [t for t, v in _seen.items() if v["exp"] < time.time()]:
            _seen.pop(t, None)
    if hit and hit["exp"] > time.time():
        return hit
    try:
        user = call("GET", "/auth/v1/user", token, timeout=20)
        rows = call("GET", "/rest/v1/team_members?select=email&limit=1", token, timeout=20)
    except Refused as e:
        if e.status in (401, 403):
            return None
        raise
    out = dict(token=token, email=(user or {}).get("email") or "", member=bool(rows),
               exp=float(claims(token).get("exp") or 0))
    with _seen_lock:
        _seen[token] = out
    return out


def sign_in(email, password):
    """A session for this email and password, or the reason there is none (a plain sentence)."""
    try:
        return call("POST", "/auth/v1/token?grant_type=password", body=dict(email=email, password=password), timeout=20), None
    except Refused as e:
        code = e.data.get("error_code") or e.data.get("code") or ""
        if e.status == 429:
            return None, "Too many tries. Wait a minute and try again."
        if code == "email_not_confirmed":
            return None, "This email address is not confirmed yet. Ask the studio owner to confirm the account."
        if e.status in (400, 401, 403, 422):
            return None, "Wrong email or password."
        raise


def renew(refresh_token):
    """A new session from the renewing token, or None when it is no longer good."""
    with _seen_lock:
        hit = _renewed.get(refresh_token)
        for t in [t for t, v in _renewed.items() if v[1] < time.time() - 60]:
            _renewed.pop(t, None)
        if hit and hit[1] > time.time() - 30:
            return hit[0]
    try:
        s = call("POST", "/auth/v1/token?grant_type=refresh_token", body=dict(refresh_token=refresh_token), timeout=20)
    except Refused as e:
        if e.status in (400, 401, 403):
            return None
        raise
    with _seen_lock:
        _renewed[refresh_token] = (s, time.time())
    return s


def sign_out(token):
    try:
        call("POST", "/auth/v1/logout?scope=local", token, timeout=20)
    except Exception:
        pass                                     # the cookies are dropped whatever Supabase says
    with _seen_lock:
        _seen.pop(token, None)


def current(long_run=False):
    """The person making this request, from their cookies; None when nobody is signed in. A token about to run
    out is renewed first (before a run: one that outlasts the run)."""
    at, rt = request.cookies.get(AT), request.cookies.get(RT)
    need = RUN_LIMIT_S + 120 if long_run else 120
    if rt and seconds_left(at) < need:
        s = renew(rt)
        if s and s.get("access_token"):
            g.session, at = s, s["access_token"]
    if seconds_left(at) <= 0:
        return None
    return who(at)


def install(app, static):
    """Put the login in front of every page and request of the app."""
    open_paths = {"/login", "/api/login", "/api/logout"}

    @app.before_request
    def gate():
        g.token = g.email = g.session = None
        g.signed_out = False
        if request.path in open_paths:
            return None
        user = current(long_run=request.path.endswith("/run"))
        if user and user["member"]:
            g.token, g.email = user["token"], user["email"]
            return None
        if request.path.startswith("/api/"):
            return (jsonify(error=NOT_ON_LIST), 403) if user else (jsonify(error="Sign in to continue."), 401)
        return redirect("/login")

    @app.after_request
    def keep(resp):
        secure = request.headers.get("X-Forwarded-Proto", request.scheme) == "https"
        s = g.get("session")
        if g.get("signed_out"):
            resp.delete_cookie(AT, path="/")
            resp.delete_cookie(RT, path="/")
        elif s:
            for name, value in ((AT, s["access_token"]), (RT, s.get("refresh_token") or "")):
                resp.set_cookie(name, value, max_age=30 * 24 * 3600, httponly=True, secure=secure, samesite="Lax", path="/")
        if request.path.startswith("/api/") and "Cache-Control" not in resp.headers:
            resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.errorhandler(Refused)
    def refused(e):
        if e.status in (401, 403):
            return jsonify(error="Sign in again."), 401
        app.logger.error("%s", e)
        return jsonify(error="The job store (Supabase) refused the request: %s" % (e.data.get("message") or e.status)), 502

    @app.errorhandler(urllib.error.URLError)
    def unreachable(e):
        app.logger.error("Supabase unreachable: %s", e)
        return jsonify(error="The job store (Supabase) did not answer. Try again in a moment."), 503

    @app.get("/login")
    def login_page():
        return send_from_directory(static, "login.html", max_age=0)

    @app.post("/api/login")
    def login():
        body = request.get_json(silent=True) or {}
        email, password = str(body.get("email") or "").strip().lower(), str(body.get("password") or "")
        if not email or not password:
            return jsonify(error="Enter your email and password."), 400
        s, why = sign_in(email, password)
        if not s:
            return jsonify(error=why), 401
        user = who(s["access_token"])
        if not user or not user["member"]:
            sign_out(s["access_token"])
            return jsonify(error=NOT_ON_LIST), 403
        g.session = s
        return jsonify(ok=True, email=user["email"])

    @app.post("/api/logout")
    def logout():
        at = request.cookies.get(AT)
        if at:
            sign_out(at)
        g.signed_out = True
        return jsonify(ok=True)


# ---------------------------------------------------------------- the job store

def _path(job_id, name):
    return urllib.parse.quote("%s/%s/%s" % (BUCKET, job_id, name))


class Store:
    """Jobs in Supabase: a row per job, its files in the bucket. Every call is made as the signed-in person."""
    cloud = True

    def __init__(self):
        self.tmp = Path(tempfile.gettempdir()) / "digitizing-studio-jobs"
        self.lock = threading.Lock()

    # ---- rows

    def _settle(self, row):
        """A job whose run never started, or was cut off by the host's time limit, is marked failed (the run
        itself cannot do it: the host stops it without warning)."""
        job, state = row["job"], row.get("run_state")
        age = time.time() - float(row.get("run_ts") or 0)
        if job.get("status") != "Processing":
            return row
        if state == "queued" and age > QUEUE_LIMIT_S:
            why = "The run did not start. Run it again."
        elif state == "running" and age > RUN_LIMIT_S + 45:
            why = ("This job needed more than the %d minutes the online host allows for one run. Run it again at a "
                   "smaller size, or run it on the studio Mac." % round(RUN_LIMIT_S / 60))
        else:
            return row
        job = dict(job, status="Failed", error=why, updated=time.strftime("%Y-%m-%d %H:%M"))
        call("PATCH", "/rest/v1/%s?id=eq.%s&run_state=eq.%s" % (TABLE, row["id"], state), g.token,
             body=dict(job=job, run_state="done", run_ts=int(time.time())))
        return dict(row, job=job, run_state="done")

    def list(self):
        rows = call("GET", "/rest/v1/%s?select=id,job,run_state,run_ts&order=created_ts.desc&limit=2000" % TABLE, g.token)
        return [self._settle(r)["job"] for r in rows]

    def get(self, job_id):
        rows = call("GET", "/rest/v1/%s?id=eq.%s&select=*" % (TABLE, job_id), g.token)
        if not rows:
            return None
        r = self._settle(rows[0])
        return dict(job=r["job"], order=r["order_details"], result=r.get("result"),
                    stamp="%s %d" % (r["run_state"], int(float(r["run_ts"]))))

    def add(self, job_id, job, order):
        call("POST", "/rest/v1/%s" % TABLE, g.token, headers={"Prefer": "return=minimal"},
             body=dict(id=job_id, job=job, order_details=order, run_state="queued", run_ts=int(time.time()),
                       created_ts=job["created_ts"]))

    def put(self, job_id, job=None, order=None, result=None, queue=False):
        """Store the given parts of a job. queue: the job waits for a new run."""
        body = {}
        if job is not None:
            body["job"] = job
        if order is not None:
            body["order_details"] = order
        if result is not None:
            body["result"] = result
        if queue:
            body.update(run_state="queued", run_ts=int(time.time()), result=None)
        call("PATCH", "/rest/v1/%s?id=eq.%s" % (TABLE, job_id), g.token, body=body)

    def claim(self, job_id):
        """Take a waiting job for running. False when another request has it already: a job runs once."""
        rows = call("PATCH", "/rest/v1/%s?id=eq.%s&run_state=eq.queued" % (TABLE, job_id), g.token,
                    headers={"Prefer": "return=representation"},
                    body=dict(run_state="running", run_ts=int(time.time())))
        return bool(rows)

    def finish(self, job_id, folder, job, result):
        """The end of a run: its outcome, stored whatever it is."""
        ts = int(time.time())
        call("PATCH", "/rest/v1/%s?id=eq.%s" % (TABLE, job_id), g.token,
             body=dict(job=job, result=result, run_state="done", run_ts=ts))
        if folder is not None:
            (Path(folder) / ".stamp").write_text("done %d" % ts)

    # ---- files

    def exists(self, job_id, name):
        try:
            call("HEAD", "/storage/v1/object/" + _path(job_id, name), g.token, timeout=20, want="bytes")
            return True
        except Refused as e:
            if e.status in (400, 404):
                return False
            raise

    def upload(self, job_id, folder, names):
        for name in names:
            f = Path(folder) / name
            if f.exists():
                kind = mimetypes.guess_type(name)[0] or "application/octet-stream"
                call("POST", "/storage/v1/object/" + _path(job_id, name), g.token, raw=f.read_bytes(), timeout=120,
                     headers={"Content-Type": kind, "x-upsert": "true"}, want="bytes")

    def link(self, job_id, name, download=None):
        """A link that opens one file for LINK_S seconds without a login; None when the file is not there."""
        try:
            out = call("POST", "/storage/v1/object/sign/" + _path(job_id, name), g.token, body=dict(expiresIn=LINK_S), timeout=20)
        except Refused as e:
            if e.status in (400, 404):
                return None
            raise
        url = URL + "/storage/v1" + (out.get("signedURL") or out.get("signedUrl") or "")
        return url + ("&download=" + urllib.parse.quote(download) if download else "")

    def upload_link(self, job_id, name):
        """A link the browser sends one file to, straight into the bucket."""
        out = call("POST", "/storage/v1/object/upload/sign/" + _path(job_id, name), g.token, body={}, timeout=20)
        return URL + "/storage/v1" + out["url"]

    def copy(self, from_id, name, to_id):
        call("POST", "/storage/v1/object/copy", g.token, timeout=60,
             body=dict(bucketId=BUCKET, sourceKey="%s/%s" % (from_id, name), destinationKey="%s/%s" % (to_id, name)))

    def folder(self, job_id, rec, *names):
        """A working folder for this job on the host's scratch disk, holding job.json, order.json, result.json
        and the named files. Scratch folders are thrown away when the job has been run again since."""
        p = self.tmp / job_id
        with self.lock:
            if p.exists() and ((p / ".stamp").read_text() if (p / ".stamp").exists() else "") != rec["stamp"]:
                shutil.rmtree(p, ignore_errors=True)
            if not p.exists():
                self.tmp.mkdir(parents=True, exist_ok=True)
                old = sorted((d for d in self.tmp.iterdir() if d.is_dir()), key=lambda d: d.stat().st_mtime)
                for d in old[:-5]:                   # the scratch disk is small: keep the last few jobs only
                    shutil.rmtree(d, ignore_errors=True)
                p.mkdir()
                (p / ".stamp").write_text(rec["stamp"])
            for part, name in (("job", "job.json"), ("order", "order.json"), ("result", "result.json")):
                if rec.get(part) is not None:
                    (p / name).write_text(json.dumps(rec[part], default=float))
            for name in names:
                if not (p / name).exists():
                    try:
                        data = call("GET", "/storage/v1/object/" + _path(job_id, name), g.token, timeout=120, want="bytes")
                    except Refused as e:
                        if e.status in (400, 404):
                            raise FileNotFoundError(name)
                        raise
                    (p / name).write_bytes(data)
        return p
