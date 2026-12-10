#!/usr/bin/env python3
"""A stand-in for Supabase on this computer, for testing the online mode of the app without the real thing.

    .venv/bin/python diag/cloud/fake_supabase.py <data folder> [port]        (default port 8790)

It answers the few requests app/cloud.py makes (sign-in, the team list, the jobs table, the files bucket) the way
Supabase's own services do, as far as their public documentation and client libraries show. It proves the app's
own logic; it does not prove that the real Supabase answers the same, which only a run against a real project does.

It listens on 127.0.0.1 only and keeps everything in the data folder. On its first start it writes users.json
there: one test person on the team list and one who is not, each with a random password. Nothing here is a real
account, and none of it is used by the app outside these tests.
"""
import base64
import json
import os
import secrets
import sys
import time
from pathlib import Path

from flask import Flask, Response, jsonify, request

DATA = Path(sys.argv[1] if len(sys.argv) > 1 else "out/online-test/fake-supabase").resolve()
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 8790
TOKEN_S = int(os.environ.get("FAKE_TOKEN_S") or 3600)         # how long a sign-in token lasts
FILES = DATA / "files"
FILES.mkdir(parents=True, exist_ok=True)
USERS = DATA / "users.json"
if not USERS.exists():
    USERS.write_text(json.dumps({
        "users": [{"email": "tester@studio.test", "password": secrets.token_urlsafe(12)},
                  {"email": "stranger@studio.test", "password": secrets.token_urlsafe(12)}],
        "team": ["tester@studio.test"]}, indent=2))
ROWS = DATA / "jobs.json"

app = Flask(__name__)
sessions, renewing, links = {}, {}, {}           # access token -> (email, runs out), renewing token -> email, link token -> (path, kind)


def users():
    return json.loads(USERS.read_text())


def rows():
    return json.loads(ROWS.read_text()) if ROWS.exists() else []


def save(r):
    ROWS.write_text(json.dumps(r))


def b64(obj):
    return base64.urlsafe_b64encode(json.dumps(obj).encode()).decode().rstrip("=")


def session(email):
    exp = int(time.time()) + TOKEN_S
    at = "%s.%s.%s" % (b64({"alg": "none"}), b64({"sub": email, "email": email, "exp": exp, "role": "authenticated"}), secrets.token_urlsafe(8))
    rt = secrets.token_urlsafe(16)
    sessions[at], renewing[rt] = (email, exp), email
    return dict(access_token=at, refresh_token=rt, expires_in=TOKEN_S, token_type="bearer", user=dict(id=email, email=email))


def person():
    """The signed-in person's email, or None (as "anon": the public key alone)."""
    tok = (request.headers.get("Authorization") or "").replace("Bearer ", "")
    hit = sessions.get(tok)
    return hit[0] if hit and hit[1] > time.time() else None


def member():
    return person() in users()["team"]


@app.before_request
def gateway():
    if request.method == "OPTIONS":                           # a browser asking whether it may send a file
        return Response(status=204, headers={"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Methods": "GET,PUT,POST,HEAD",
                                              "Access-Control-Allow-Headers": request.headers.get("Access-Control-Request-Headers", "*")})
    if request.path.startswith(("/auth/", "/rest/")) and not request.headers.get("apikey"):
        return jsonify(message="No API key found in request"), 401


@app.after_request
def cors(resp):
    resp.headers["Access-Control-Allow-Origin"] = "*"
    return resp


# ---- sign-in

@app.post("/auth/v1/token")
def token():
    body = request.get_json(silent=True) or {}
    kind = request.args.get("grant_type")
    if kind == "password":
        for u in users()["users"]:
            if u["email"] == body.get("email") and u["password"] == body.get("password"):
                return jsonify(session(u["email"]))
        return jsonify(code=400, error_code="invalid_credentials", msg="Invalid login credentials"), 400
    if kind == "refresh_token":
        email = renewing.pop(body.get("refresh_token"), None)
        if email:
            return jsonify(session(email))
        return jsonify(code=400, error_code="refresh_token_not_found", msg="Invalid Refresh Token"), 400
    return jsonify(msg="unsupported grant"), 400


@app.get("/auth/v1/user")
def user():
    email = person()
    return (jsonify(id=email, email=email), 200) if email else (jsonify(msg="invalid JWT"), 401)


@app.post("/auth/v1/logout")
def logout():
    sessions.pop((request.headers.get("Authorization") or "").replace("Bearer ", ""), None)
    return Response(status=204)


# ---- tables (the database's rules: only a person on the team list sees or changes anything)

@app.get("/rest/v1/team_members")
def team():
    return jsonify([dict(email=person())] if member() else [])


def wanted(r):
    for key in ("id", "run_state"):
        v = request.args.get(key)
        if v and v != "eq." + str(r.get(key)):
            return False
    return True


@app.route("/rest/v1/jobs", methods=["GET", "POST", "PATCH"])
def jobs():
    all_rows = rows()
    if request.method == "GET":
        if not member():
            return jsonify([])
        hit = sorted((r for r in all_rows if wanted(r)), key=lambda r: -r["created_ts"])
        cols = request.args.get("select", "*")
        return jsonify(hit if cols == "*" else [{k: r.get(k) for k in cols.split(",")} for r in hit])
    if not member():
        return jsonify(code="42501", message="new row violates row-level security policy"), 403
    body = request.get_json()
    if request.method == "POST":
        if any(r["id"] == body["id"] for r in all_rows):
            return jsonify(code="23505", message="duplicate key value violates unique constraint"), 409
        save(all_rows + [dict(dict(result=None, run_state="queued", run_ts=time.time(), created_ts=time.time()), **body)])
        return Response(status=201)
    hit = [r for r in all_rows if wanted(r)]
    for r in hit:
        r.update(body)
    save(all_rows)
    return (jsonify(hit), 200) if "representation" in (request.headers.get("Prefer") or "") else Response(status=204)


# ---- files

def place(path):
    p = (FILES / path).resolve()
    if FILES not in p.parents:
        raise ValueError(path)
    return p


@app.route("/storage/v1/object/copy", methods=["POST"])
def copy():
    if not member():
        return jsonify(statusCode="403", message="new row violates row-level security policy"), 400
    b = request.get_json()
    src, dst = place("%s/%s" % (b["bucketId"], b["sourceKey"])), place("%s/%s" % (b["bucketId"], b["destinationKey"]))
    if not src.exists():
        return jsonify(statusCode="404", message="Object not found"), 400
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(src.read_bytes())
    return jsonify(Key="%s/%s" % (b["bucketId"], b["destinationKey"]))


@app.route("/storage/v1/object/sign/<path:path>", methods=["POST", "GET"])
def sign(path):
    if request.method == "POST":                              # make a link
        if not member() or not place(path).exists():
            return jsonify(statusCode="404", message="Object not found"), 400
        tok = secrets.token_urlsafe(12)
        links[tok] = (path, "read", time.time() + int((request.get_json(silent=True) or {}).get("expiresIn") or 60))
        return jsonify(signedURL="/object/sign/%s?token=%s" % (path, tok))
    hit = links.get(request.args.get("token"))                # use a link: no login
    if not hit or hit[0] != path or hit[1] != "read" or hit[2] < time.time():
        return jsonify(statusCode="400", message="InvalidJWT"), 400
    resp = Response(place(path).read_bytes(), mimetype="application/json" if path.endswith(".json") else "application/octet-stream")
    if request.args.get("download"):
        resp.headers["Content-Disposition"] = 'attachment; filename="%s"' % request.args["download"]
    return resp


@app.route("/storage/v1/object/upload/sign/<path:path>", methods=["POST", "PUT"])
def upload_sign(path):
    if request.method == "POST":                              # make a link a file can be sent to
        if not member():
            return jsonify(statusCode="403", message="new row violates row-level security policy"), 400
        tok = secrets.token_urlsafe(12)
        links[tok] = (path, "write", time.time() + 7200)
        return jsonify(url="/object/upload/sign/%s?token=%s" % (path, tok), token=tok)
    hit = links.get(request.args.get("token"))                # send the file: no login
    if not hit or hit[0] != path or hit[1] != "write" or hit[2] < time.time():
        return jsonify(statusCode="400", message="InvalidJWT"), 400
    p = place(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(request.get_data())
    return jsonify(Key=path)


@app.route("/storage/v1/object/<path:path>", methods=["POST", "GET", "HEAD"])
def obj(path):
    p = place(path)
    if not member():
        return jsonify(statusCode="404", message="Object not found"), 400
    if request.method == "POST":
        if p.exists() and request.headers.get("x-upsert") != "true":
            return jsonify(statusCode="409", message="The resource already exists"), 400
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(request.get_data())
        return jsonify(Key=path)
    if not p.exists():
        return jsonify(statusCode="404", message="Object not found"), 400
    return Response(p.read_bytes() if request.method == "GET" else b"", mimetype="application/octet-stream")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=PORT, debug=False, threaded=False)
