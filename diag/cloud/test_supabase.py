"""Does a real Supabase project answer the way app/cloud.py expects?

The stand-in (fake_supabase.py) proves the app's logic. This proves the other half: that Supabase itself takes the
requests the app's store sends (rows, files, links, the browser's upload) and answers in the shape the code reads.

It cannot sign in (nobody's password belongs in a test), so it works as "nobody", with the public key only, on a
throwaway table and bucket that let nobody in for the length of the test, and it also checks that nobody gets
nothing from the real "jobs" table, team list and bucket. The real rules for signed-in people are tested in SQL
(README, "Online").

    python diag/cloud/test_supabase.py sql-before <name>     prints the SQL that makes the throwaway table and bucket
    SUPABASE_URL=... SUPABASE_PUBLISHABLE_KEY=... python diag/cloud/test_supabase.py run <name> <folder of a finished job> <report.json>
    python diag/cloud/test_supabase.py sql-after <name>      prints the SQL that removes them

<name>: lower-case letters and digits, long and random (it is the only lock on the throwaway table while it exists).
Use a job of your own making for the files, never a client's artwork.
"""
import hashlib
import json
import re
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent

BEFORE = """
create table public.selftest_NAME (like public.jobs including all);
alter table public.selftest_NAME enable row level security;
grant select, insert, update, delete on public.selftest_NAME to anon;
create policy "selftest NAME" on public.selftest_NAME for all to anon using (true) with check (true);
insert into storage.buckets (id, name, public, file_size_limit) values ('selftest-NAME', 'selftest-NAME', false, 52428800);
create policy "selftest NAME reads" on storage.objects for select to anon using (bucket_id = 'selftest-NAME');
create policy "selftest NAME adds" on storage.objects for insert to anon with check (bucket_id = 'selftest-NAME');
create policy "selftest NAME changes" on storage.objects for update to anon using (bucket_id = 'selftest-NAME') with check (bucket_id = 'selftest-NAME');
create policy "selftest NAME removes" on storage.objects for delete to anon using (bucket_id = 'selftest-NAME');
create policy "selftest NAME bucket seen" on storage.buckets for select to anon using (id = 'selftest-NAME');
create policy "selftest NAME bucket removed" on storage.buckets for delete to anon using (id = 'selftest-NAME');
"""
AFTER = """
drop policy if exists "selftest NAME reads" on storage.objects;
drop policy if exists "selftest NAME adds" on storage.objects;
drop policy if exists "selftest NAME changes" on storage.objects;
drop policy if exists "selftest NAME removes" on storage.objects;
drop policy if exists "selftest NAME bucket seen" on storage.buckets;
drop policy if exists "selftest NAME bucket removed" on storage.buckets;
drop table if exists public.selftest_NAME;
select (select count(*) from storage.buckets where id = 'selftest-NAME') as buckets_left,
       (select count(*) from storage.objects where bucket_id = 'selftest-NAME') as files_left,
       (select count(*) from pg_policies where policyname like 'selftest %') as rules_left;
"""


def main():
    if len(sys.argv) < 3 or not re.fullmatch(r"[a-z0-9]{16,40}", sys.argv[2]):
        sys.exit(__doc__)
    what, name = sys.argv[1], sys.argv[2]
    if what == "sql-before":
        return print(BEFORE.replace("NAME", name))
    if what == "sql-after":
        return print(AFTER.replace("NAME", name))
    if what != "run" or len(sys.argv) != 5:
        sys.exit(__doc__)
    source, report = Path(sys.argv[3]), Path(sys.argv[4])

    sys.path.insert(0, str(HERE.parent.parent / "app"))
    import cloud
    from flask import Flask, g
    if not cloud.ENABLED:
        sys.exit("Set SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY.")
    real_table, real_bucket = cloud.TABLE, cloud.BUCKET
    cloud.TABLE, cloud.BUCKET = "selftest_" + name, "selftest-" + name
    store = cloud.Store()
    store.tmp = Path(tempfile.mkdtemp(prefix="ds-selftest-"))
    checks = []

    def check(label, ok, note=""):
        checks.append(dict(check=label, ok=bool(ok), note=str(note)[:300]))
        print("%-4s %s%s" % ("ok" if ok else "FAIL", label, ("   [" + str(note)[:200] + "]") if note and not ok else ""), flush=True)

    def attempt(label, fn, expect=lambda v: True):
        try:
            v = fn()
            check(label, expect(v), v)
            return v
        except Exception as e:                           # every check runs, whatever the one before it did
            check(label, False, "%s: %s" % (type(e).__name__, e))
            return None

    def plain(method, url, data=None, headers=None):
        """A request as a browser makes it to a link: no key, no login."""
        req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.status, dict((k.lower(), v) for k, v in r.headers.items()), r.read()
        except urllib.error.HTTPError as e:
            return e.code, dict((k.lower(), v) for k, v in e.headers.items()), e.read()

    def refused(fn, statuses=(400, 401, 403, 404)):
        try:
            v = fn()
            return "answered: %r" % (v,)
        except cloud.Refused as e:
            return True if e.status in statuses else "status %s" % e.status

    sha = lambda b: hashlib.sha256(b).hexdigest()[:16]
    files = [n for n in ("design_preview.png", "design_thumb.png", "design_match.png", "design_stitches.json") if (source / n).exists()]
    art = next(source.glob("artwork.*"))
    origin = "https://digitizing-studio.example"
    a, b, c, d = ("st" + sha(("%s%s%s" % (name, time.time(), i)).encode())[:8] for i in "abcd")
    now = int(time.time())
    job = lambda jid, status="Processing": dict(id=jid, name="Self test", status=status, created_ts=time.time(), width_mm=60.5)

    app = Flask(__name__)
    with app.app_context():
        g.token = None                                   # nobody: the public key only

        # ---- rows
        attempt("a job is added", lambda: store.add(a, job(a), dict(width_mm=60.5, colours=["#ffffff", "#14285a"])))
        rec = attempt("it is read back as it was stored", lambda: store.get(a),
                      lambda r: r and r["job"]["id"] == a and r["order"]["width_mm"] == 60.5 and r["result"] is None
                      and r["stamp"].startswith("queued "))
        attempt("a job that is not there reads as none", lambda: store.get("st00000000"), lambda r: r is None)
        attempt("a second job is added", lambda: store.add(b, job(b), {}))
        attempt("the list holds both, newest first", lambda: [j["id"] for j in store.list()], lambda ids: ids[:2] == [b, a])
        attempt("a waiting job is taken for its run", lambda: store.claim(a), lambda v: v is True)
        attempt("it cannot be taken twice", lambda: store.claim(a), lambda v: v is False)
        attempt("the run's outcome is stored", lambda: store.finish(a, None, job(a, "Needs review"), dict(stitches=4850, mm=60.4, parts=[1.5, 2])))
        attempt("outcome reads back, numbers intact", lambda: store.get(a),
                lambda r: r["result"] == dict(stitches=4850, mm=60.4, parts=[1.5, 2]) and r["stamp"].startswith("done ")
                and r["job"]["status"] == "Needs review")
        attempt("a job is put back in the queue", lambda: store.put(a, job=job(a), order=dict(width_mm=65), queue=True))
        attempt("queued again: outcome cleared, order changed", lambda: store.get(a),
                lambda r: r["result"] is None and r["stamp"].startswith("queued ") and r["order"] == dict(width_mm=65))
        # a run that never started, and one the host cut off
        attempt("an old waiting job is added", lambda: cloud.call("POST", "/rest/v1/" + cloud.TABLE, None, headers={"Prefer": "return=minimal"},
                body=dict(id=c, job=job(c), order_details={}, run_state="queued", run_ts=now - 600, created_ts=now - 600)))
        attempt("an old running job is added", lambda: cloud.call("POST", "/rest/v1/" + cloud.TABLE, None, headers={"Prefer": "return=minimal"},
                body=dict(id=d, job=job(d), order_details={}, run_state="running", run_ts=now - 3600, created_ts=now - 3600)))
        attempt("the run that never started is marked failed", lambda: store.get(c),
                lambda r: r["job"]["status"] == "Failed" and "did not start" in r["job"]["error"] and r["stamp"].startswith("done "))
        attempt("the run that was cut off is marked failed", lambda: [j for j in store.list() if j["id"] == d][0],
                lambda j: j["status"] == "Failed" and "studio Mac" in j["error"])
        attempt("and stays failed in the table", lambda: store.get(d), lambda r: r["job"]["status"] == "Failed")

        # ---- files
        attempt("files are stored (%d, largest %.1f MB)" % (len(files), max((source / n).stat().st_size for n in files) / 1e6),
                lambda: store.upload(a, source, files))
        attempt("a stored file is found", lambda: store.exists(a, files[0]), lambda v: v is True)
        attempt("a missing file is not", lambda: store.exists(a, "nothing.png"), lambda v: v is False)
        attempt("storing a file again replaces it", lambda: store.upload(a, source, files[:1]))
        link = attempt("a link to a file is made", lambda: store.link(a, files[0]), lambda u: u and u.startswith(cloud.URL))
        if link:
            st, hd, body = plain("GET", link, headers={"Origin": origin})
            check("the link opens the file with no key and no login", st == 200 and sha(body) == sha((source / files[0]).read_bytes()), st)
            check("a page on another address may read it (stitch plan, pictures)", hd.get("access-control-allow-origin") in ("*", origin), hd.get("access-control-allow-origin"))
            check("it is served as a picture", hd.get("content-type", "").startswith("image/png"), hd.get("content-type"))
            st, hd, body = plain("GET", link.replace("token=", "token=x"))
            check("a link with a changed signature opens nothing", st in (400, 401, 403), st)
        dl = attempt("a download link is made", lambda: store.link(a, files[0], download="Smoke test.png"))
        if dl:
            st, hd, body = plain("GET", dl)
            check("it downloads under the given name", st == 200 and "attachment" in hd.get("content-disposition", "") and "Smoke" in hd.get("content-disposition", ""), hd.get("content-disposition"))
        attempt("no link for a missing file", lambda: store.link(a, "nothing.png"), lambda u: u is None)

        up = attempt("an upload link is made", lambda: store.upload_link(b, "artwork" + art.suffix), lambda u: u and "token=" in u)
        if up:
            st, hd, body = plain("OPTIONS", up, headers={"Origin": origin, "Access-Control-Request-Method": "PUT",
                                                         "Access-Control-Request-Headers": "content-type"})
            check("the browser's question before sending is answered yes", st in (200, 204) and hd.get("access-control-allow-origin") in ("*", origin)
                  and "PUT" in hd.get("access-control-allow-methods", "").upper(), "%s %s %s" % (st, hd.get("access-control-allow-origin"), hd.get("access-control-allow-methods")))
            st, hd, body = plain("PUT", up, data=art.read_bytes(), headers={"Content-Type": "image/png", "Origin": origin})
            check("the browser sends artwork straight into the store, no key", st == 200 and hd.get("access-control-allow-origin") in ("*", origin), "%s %s" % (st, body[:200]))
            attempt("the artwork is there", lambda: store.exists(b, "artwork" + art.suffix), lambda v: v is True)
        attempt("a file is copied to another job", lambda: store.copy(b, "artwork" + art.suffix, c))
        folder = attempt("a job's files come down for a run", lambda: store.folder(c, store.get(c), "artwork" + art.suffix),
                         lambda p: sha((p / ("artwork" + art.suffix)).read_bytes()) == sha(art.read_bytes()) and (p / "job.json").exists())
        try:
            store.folder(a, store.get(a), "nothing.png")
            check("a missing file stops a run with a clear reason", False, "no error")
        except FileNotFoundError:
            check("a missing file stops a run with a clear reason", True)
        except Exception as e:
            check("a missing file stops a run with a clear reason", False, "%s: %s" % (type(e).__name__, e))

        # ---- the login's answers, without anybody's password
        attempt("a made-up email and password are turned away politely",
                lambda: cloud.sign_in("nobody-%s@example.com" % name[:10], sha(name.encode()) + "-not-a-password"),
                lambda v: v == (None, "Wrong email or password."))
        attempt("a made-up login token is nobody", lambda: cloud.who("not.a.token"), lambda v: v is None)
        attempt("a made-up renewing token renews nothing", lambda: cloud.renew("not-a-renewing-token"), lambda v: v is None)

        # ---- nobody gets nothing from the real table, team list and bucket
        check("nobody cannot read the real jobs", refused(lambda: cloud.call("GET", "/rest/v1/%s?select=id&limit=1" % real_table, None)) is True)
        check("nobody cannot add a real job", refused(lambda: cloud.call("POST", "/rest/v1/" + real_table, None, body=dict(id="st00000000", job={}, order_details={}))) is True)
        check("nobody cannot read the team list", refused(lambda: cloud.call("GET", "/rest/v1/team_members?select=email&limit=1", None)) is True)
        check("nobody cannot join the team list", refused(lambda: cloud.call("POST", "/rest/v1/team_members", None, body=dict(email="nobody@example.com"))) is True)
        check("nobody cannot store a real file", refused(lambda: cloud.call("POST", "/storage/v1/object/%s/st00000000/x.png" % real_bucket, None, raw=b"x", headers={"Content-Type": "image/png"}, want="bytes")) is True)
        check("nobody gets no upload link for the real bucket", refused(lambda: cloud.call("POST", "/storage/v1/object/upload/sign/%s/st00000000/artwork.png" % real_bucket, None, body={})) is True)
        check("nobody gets no link to a real file", refused(lambda: cloud.call("POST", "/storage/v1/object/sign/%s/st00000000/artwork.png" % real_bucket, None, body=dict(expiresIn=60))) is True)
        attempt("nobody sees no real files listed", lambda: cloud.call("POST", "/storage/v1/object/list/" + real_bucket, None, body=dict(prefix="", limit=10)), lambda v: v == [])

        # ---- tidy up: the throwaway files and bucket go through Supabase's own doors (it refuses plain SQL deletes)
        attempt("the throwaway rows are removed", lambda: cloud.call("DELETE", "/rest/v1/%s?id=like.st*" % cloud.TABLE, None))
        def empty():
            """Every file of the throwaway bucket, removed one folder at a time (emptying a bucket in one go is not
            open to the public key, whatever the rules say)."""
            gone = 0
            for top in cloud.call("POST", "/storage/v1/object/list/" + cloud.BUCKET, None, body=dict(prefix="", limit=1000)):
                inside = cloud.call("POST", "/storage/v1/object/list/" + cloud.BUCKET, None, body=dict(prefix=top["name"] + "/", limit=1000))
                names = ["%s/%s" % (top["name"], f["name"]) for f in inside] or [top["name"]]
                gone += len(cloud.call("DELETE", "/storage/v1/object/" + cloud.BUCKET, None, body=dict(prefixes=names)) or [])
            return gone
        attempt("the throwaway files are removed", empty, lambda n: n >= 0)
        attempt("the throwaway bucket is empty", lambda: cloud.call("POST", "/storage/v1/object/list/" + cloud.BUCKET, None, body=dict(prefix="", limit=10)), lambda v: v == [])
        attempt("the throwaway bucket is removed", lambda: cloud.call("DELETE", "/storage/v1/bucket/" + cloud.BUCKET, None))

    failed = [c_ for c_ in checks if not c_["ok"]]
    report.write_text(json.dumps(dict(project=cloud.URL, checks=checks, failed=len(failed)), indent=1))
    print("\n%d checks, %d failed" % (len(checks), len(failed)))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
