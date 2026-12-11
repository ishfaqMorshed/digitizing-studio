#!/usr/bin/env python3
"""One order through the whole app, on the studio Mac's way or the online way, with the same checks.

    .venv/bin/python diag/cloud/test_app.py local  <work folder> <artwork> <width mm>
    .venv/bin/python diag/cloud/test_app.py online <work folder> <artwork> <width mm> [token seconds]

"local": jobs in a folder (a copy of the app's own way of working; the app's real jobs/ folder is not touched).
"online": the login and the Supabase store, against the stand-in in fake_supabase.py, started here on a free port.
Both write <work folder>/<mode>.json: what the order produced. The two files must be the same (the script prints
the `diff` line to run). Online also checks what only exists there: nobody gets in
without a login, a person off the team list is turned away, a job runs once, a run that never starts is marked failed.
"""
import hashlib
import io
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
mode, work, artwork, width = sys.argv[1], Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve(), sys.argv[4]
token_s = sys.argv[5] if len(sys.argv) > 5 else "3600"
work.mkdir(parents=True, exist_ok=True)
checks = []


def check(name, ok, detail=""):
    checks.append((name, bool(ok)))
    print("  %s  %s%s" % ("ok  " if ok else "FAIL", name, ("   [%s]" % detail) if detail and not ok else ""))


def sha(data):
    return hashlib.sha256(data).hexdigest()[:16]


stub = None
if mode == "online":
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    data = work / "fake-supabase"
    stub = subprocess.Popen([sys.executable, str(HERE / "fake_supabase.py"), str(data), str(port)],
                            env=dict(os.environ, FAKE_TOKEN_S=token_s), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
            break
        except OSError:
            time.sleep(0.1)
    os.environ.update(SUPABASE_URL="http://127.0.0.1:%d" % port, SUPABASE_PUBLISHABLE_KEY="test-public-key", DS_RUN_LIMIT_S="300")
else:
    os.environ.pop("SUPABASE_URL", None)

sys.path.insert(0, str(ROOT / "app"))
import server  # noqa: E402

if mode == "local":                                  # the same store the Mac uses, on a folder of its own
    server.store = server.LocalStore(work / "local-jobs")
app = server.app
c = app.test_client()


def follow(r):
    """The body of an answer; an answer that sends the browser on to the store is followed there, without a login."""
    if r.status_code in (301, 302):
        with urllib.request.urlopen(r.headers["Location"]) as f:
            return f.read()
    return r.data


def wait(job_id):
    """The Mac runs the job in the background; online the browser asks for the run."""
    if mode == "online":
        r = c.post("/api/jobs/%s/run" % job_id)
        check("run request answered", r.status_code == 200, r.get_data(as_text=True)[:200])
    for _ in range(600):
        d = c.get("/api/jobs/%s" % job_id).get_json()
        if d["job"]["status"] != "Processing":
            return d
        time.sleep(0.5)
    raise SystemExit("the job did not finish")


def summary(job_id):
    d = c.get("/api/jobs/%s" % job_id).get_json()
    out = dict(status=d["job"]["status"], stitches=d["job"].get("stitches"), trims=d["job"].get("trims"),
               colours=d["job"].get("colours"), size=[d["job"].get("width_mm"), d["job"].get("height_mm")],
               order=d["order"], checks=[[x["name"], x["value"], x["ok"]] for x in d["result"]["checks"]])
    st = json.loads(follow(c.get("/api/jobs/%s/stitches" % job_id)))
    out["player"] = sha(json.dumps(st, sort_keys=True).encode())
    out["player_colours"] = len(st["colours"])
    for kind in ("preview", "thumb", "match", "artwork"):
        out[kind] = sha(follow(c.get("/api/jobs/%s/file/%s" % (job_id, kind))))
    pdf = c.get("/api/jobs/%s/worksheet.pdf" % job_id)
    out["worksheet_is_pdf"] = pdf.status_code == 200 and pdf.data[:4] == b"%PDF"
    z = c.get("/api/jobs/%s/export?formats=dst,pes" % job_id)
    names = {}
    with zipfile.ZipFile(io.BytesIO(z.data)) as zf:
        for n in zf.namelist():
            names[n] = "pdf" if n.endswith(".pdf") else sha(zf.read(n))
    out["export"] = names
    out["export_name"] = z.headers.get("Content-Disposition")
    return out


if mode == "online":
    people = json.loads((work / "fake-supabase" / "users.json").read_text())["users"]
    tester, stranger = people[0], people[1]
    print("online: before a login")
    check("the app's page sends a visitor to the sign-in page", c.get("/").status_code == 302 and c.get("/").headers["Location"].endswith("/login"))
    check("the app's script is not served", c.get("/static/app.js").status_code == 302)
    check("the jobs list is refused", c.get("/api/jobs").status_code == 401)
    check("a job's file is refused", c.get("/api/jobs/abc123/file/artwork").status_code == 401)
    check("an order is refused", c.post("/api/jobs", data=dict(upload="abc123", filename="a.png", width_mm="40")).status_code == 401)
    check("a run is refused", c.post("/api/jobs/abc123/run").status_code == 401)
    check("the sign-in page opens", c.get("/login").status_code == 200)
    r = c.post("/api/login", json=dict(email=tester["email"], password="not-the-password"))
    check("a wrong password is turned away", r.status_code == 401 and "Wrong email or password" in r.get_json()["error"])
    r = c.post("/api/login", json=dict(email=stranger["email"], password=stranger["password"]))
    check("a person off the team list is turned away", r.status_code == 403 and "team list" in r.get_json()["error"])
    check("... and is not signed in", c.get("/api/jobs").status_code == 401)
    r = c.post("/api/login", json=dict(email=tester["email"], password=tester["password"]))
    check("a person on the team list signs in", r.status_code == 200)
    cookie = r.headers.getlist("Set-Cookie")
    check("the login is kept in cookies scripts cannot read", len(cookie) == 2 and all("HttpOnly" in x and "SameSite=Lax" in x for x in cookie))
    m = c.get("/api/meta").get_json()
    check("the screen is told it is online and who is signed in", m["cloud"] is True and m["user"] == tester["email"])
    if token_s != "3600":                            # short-lived logins: every request renews the login first
        r = c.get("/api/jobs")
        check("a login about to run out is renewed", r.status_code == 200 and len(r.headers.getlist("Set-Cookie")) == 2)

print("%s: a new order" % mode)
if mode == "online":
    up = c.post("/api/uploads", json=dict(filename=artwork.name)).get_json()
    req = urllib.request.Request(up["url"], data=artwork.read_bytes(), method="PUT", headers={"Content-Type": "image/png"})
    check("the artwork goes straight into the store", urllib.request.urlopen(req).status == 200)
    r = c.post("/api/jobs", data=dict(upload=up["upload"], filename=artwork.name, width_mm=width, name="Test order", client="Test", placement="left-chest"))
    check("an upload that never arrived is refused", c.post("/api/jobs", data=dict(upload="0000000000", filename=artwork.name, width_mm=width)).status_code == 400)
else:
    r = c.post("/api/jobs", data=dict(artwork=(io.BytesIO(artwork.read_bytes()), artwork.name), width_mm=width, name="Test order", client="Test", placement="left-chest"),
               content_type="multipart/form-data")
check("the order is taken", r.status_code == 201 and r.get_json()["status"] == "Processing", r.get_data(as_text=True)[:200])
job_id = r.get_json()["id"]
check("an order without a size is refused", (c.post("/api/jobs", data=dict(upload="x1", filename="a.png")) if mode == "online" else
      c.post("/api/jobs", data=dict(artwork=(io.BytesIO(b"x"), "a.png")), content_type="multipart/form-data")).status_code == 400)
check("the job is in the list, still running", any(j["id"] == job_id and j["status"] == "Processing" for j in c.get("/api/jobs").get_json()))
d = wait(job_id)
check("the job finished", d["job"]["status"] == "Needs review", str(d["job"].get("error")))
if mode == "online":
    check("a job runs once", c.post("/api/jobs/%s/run" % job_id).status_code == 409)
    r = c.get("/api/jobs/%s/file/thumb" % job_id)
    check("the list's small picture is fetched from the store", r.status_code == 302 and "max-age=1800" in r.headers.get("Cache-Control", ""))
result = dict(first=summary(job_id))

print("%s: approve, the same design at another size, a re-run" % mode)
r = c.post("/api/jobs/%s/status" % job_id, json=dict(status="Approved"))
check("the job is approved", r.status_code == 200 and c.get("/api/jobs/%s" % job_id).get_json()["job"]["status"] == "Approved")
r = c.post("/api/jobs/%s/copy" % job_id, data=dict(width_mm=str(float(width) + 12), name="Test order (bigger)", client="Test", placement="left-chest"))
check("the copy is taken", r.status_code == 201)
copy_id = r.get_json()["id"]
check("the copy finished", wait(copy_id)["job"]["status"] == "Needs review")
result["copy"] = summary(copy_id)
r = c.post("/api/jobs/%s/rerun" % job_id, data=dict(width_mm=str(float(width) + 5), name="Test order", client="Test", placement="left-chest"))
check("the re-run is taken", r.status_code == 200 and r.get_json()["status"] == "Processing")
check("the re-run finished", wait(job_id)["job"]["status"] == "Needs review")
result["rerun"] = summary(job_id)
check("the re-run changed the job's size", result["rerun"]["size"] != result["first"]["size"])
check("the first job and the copy are both in the list", {job_id, copy_id} <= {j["id"] for j in c.get("/api/jobs").get_json()})
check("a job that does not exist is not found", c.get("/api/jobs/doesnotexist").status_code == 404)

if mode == "online":
    print("online: runs that go wrong, and signing out")
    r = c.post("/api/jobs/%s/copy" % job_id, data=dict(width_mm=width, name="Never run", client="Test"))
    lost = r.get_json()["id"]
    rows_file = work / "fake-supabase" / "jobs.json"
    rows = json.loads(rows_file.read_text())
    for row in rows:
        if row["id"] == lost:
            row["run_ts"] = time.time() - 600                 # ordered ten minutes ago, and no run ever came
    rows_file.write_text(json.dumps(rows))
    j = c.get("/api/jobs/%s" % lost).get_json()["job"]
    check("a run that never started is marked failed", j["status"] == "Failed" and "did not start" in j["error"], str(j))
    r = c.post("/api/jobs/%s/copy" % job_id, data=dict(width_mm=width, name="Cut off", client="Test"))
    cut = r.get_json()["id"]
    rows = json.loads(rows_file.read_text())
    for row in rows:
        if row["id"] == cut:
            row.update(run_state="running", run_ts=time.time() - 600)      # running for ten minutes: the host has stopped it
    rows_file.write_text(json.dumps(rows))
    j = c.get("/api/jobs/%s" % cut).get_json()["job"]
    check("a run the host cut off is marked failed, with the reason", j["status"] == "Failed" and "studio Mac" in j["error"], str(j))
    files = sorted(p.name for p in (work / "fake-supabase" / "files" / "jobs" / job_id).iterdir())
    check("the store holds the files the screen needs and no more", files == sorted(list(server.KEPT) + ["artwork" + artwork.suffix.lower()]), str(files))
    result["stored_files"] = files
    r = c.post("/api/logout")
    check("signing out drops the login", r.status_code == 200 and c.get("/api/jobs").status_code == 401)

for part in result.values():                          # what the two ways need not share: nothing below
    if isinstance(part, dict):
        part.pop("order", None)
result.pop("stored_files", None)
(work / (mode + ".json")).write_text(json.dumps(result, indent=1, sort_keys=True))
if stub:
    stub.terminate()
bad = [n for n, ok in checks if not ok]
print("%s: %d checks, %d failed%s" % (mode, len(checks), len(bad), "".join("\n   FAILED: " + n for n in bad)))
print("then: diff %s %s" % (work / "local.json", work / "online.json"))
sys.exit(1 if bad else 0)
