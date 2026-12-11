# Digitizing Studio

Automatic embroidery digitizing for the team: a client logo (PNG, JPG, WEBP, BMP or SVG) and the order details go in,
a finished machine file comes out (DST, PES, PEC, JEF, EXP, VP3, XXX, U01, TBF), ready to send with no editing in Hatch.

## Run

Python 3.9 to 3.12 (the pinned numpy, scipy and scikit-image do not install on 3.13 or newer). Mac or Windows.

    python3 -m venv .venv
    .venv/bin/pip install -r requirements.txt
    .venv/bin/python app/server.py

On Windows use `.venv\Scripts\pip` and `.venv\Scripts\python`. Notes for Claude Code are in [CLAUDE.md](CLAUDE.md).

Then open http://127.0.0.1:8765. See [app/README.md](app/README.md) for what the app does.

## Online (Vercel and Supabase)

The same app can run on the web for the team, behind a login. Nothing changes on the studio Mac: without the two
settings below, the app works as it always did (jobs in `jobs/`, no login, nothing sent anywhere).

- **Supabase** holds the team list, the jobs and their files. Set it up once by running
  [supabase/schema.sql](supabase/schema.sql) in the project's SQL editor.
- **People.** Add each person in Supabase (Authentication, Users, Add user, with "Auto Confirm User" ticked), then
  put their email on the team list: `insert into public.team_members (email) values ('name@example.com');`
  Only people on that list get in, whoever else has an account. The app has no sign-up page and no password reset:
  the studio owner does both in Supabase. Turning off "Allow new users to sign up" there is a good second lock.
- **Vercel** runs the app. Import the repository, add the settings `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY`
  (Supabase: Project Settings, API keys; the publishable key, not a secret one), deploy. Add them before the first
  deploy: on a web host without them the app answers every request with "not set up" (it never runs there without
  the login), and a setting added later only counts from the next deploy. Vercel finds `app/server.py`
  by itself. [vercel.json](vercel.json) sets the region (Singapore, beside the database), the time one request may
  take, and what is left out of the bundle; `.python-version` pins Python 3.12.
- **No secret key anywhere.** The app talks to Supabase as the signed-in person. The rules in `schema.sql` let
  only people on the team list read or write a job or a file, so the project's address and public key alone open
  nothing. The login is kept in cookies the page's scripts cannot read.
- **Limits to know.**
  - A job runs inside one request. Vercel stops a request after 300 seconds on the free plan (Pro: up to 800; set
    `maxDuration` in `vercel.json` and the setting `DS_RUN_LIMIT_S` to the same number). A job that needs longer is
    stopped and shown as failed with that reason: run it on the studio Mac. Vercel's processors are slower than the
    Mac, by how much is not measured yet.
  - Memory, measured on the Mac on 10 Dec 2026: a 60 mm badge needs about 0.45 GB at its peak, a 175 mm badge
    about 1.0 GB. Vercel's free plan gives a request 2 GB, so the largest jobs may not fit there either.
  - Vercel's free plan includes 4 hours of processor time a month (read 11 Dec 2026). A job is all processor
    time: about a minute for a mid-size badge on the Mac. Past the allowance Vercel can pause a free account.
  - Vercel passes at most 4.5 MB per request, so artwork goes from the browser straight into Supabase, pictures and
    the stitch plan come straight from it, and the download is sent in pieces.
  - Storage: a finished job takes about 1 to 20 MB (the preview picture is most of it). Supabase's free plan holds
    1 GB and pauses a project that has not been used for a week (it is woken from Supabase's dashboard).
- **Testing without Supabase.** `diag/cloud/fake_supabase.py` is a stand-in that runs on this computer;
  `diag/cloud/test_app.py local|online ...` puts one order through the whole app either way and the two results
  must be the same. To click through the online screen here, start the stand-in, then the app with
  `SUPABASE_URL=http://127.0.0.1:8790 SUPABASE_PUBLISHABLE_KEY=test PORT=8766`.
- **Testing against a real Supabase project.** `diag/cloud/test_supabase.py` sends every request the app's store
  makes (rows, files, links, the browser's upload) to the real project and reads the answers, and checks that
  somebody with only the public key gets nothing from the real table, team list and bucket. It signs in as nobody,
  so it works on a throwaway table and bucket that are made and removed in SQL; the file says how.
- **How far it is proven (11 Dec 2026).**
  - On the real Supabase project: the rules, in a dry run with pretend people that undoes itself (no login, an
    account that is not on the team list, an email that is not confirmed: nothing to see, nothing to change; a team
    member: jobs and files, and never the team list). And the store: 50 checks of `test_supabase.py`, none failed.
  - The app on the Mac, talking to the real project: every page and request is closed before sign-in, and a made-up
    login is turned away.
  - Not yet: a real person signing in and putting an order through (nobody's password belongs in a test, so the
    first sign-in is the owner's), and everything on Vercel: that the app builds and starts there, and how long
    real jobs take.

## What is where

- `digitize.py` - the engine: artwork to stitches, checks, previews and machine files. A picture is read straight from its pixels (no tracing step since 10 Dec 2026).
  It can also run on its own: `.venv/bin/python digitize.py --help`.
- `trueview.py`, `app/static/trueview.js` - the realistic preview: every stitch drawn as a raised, twisted thread
  (taken from the Embroidery Digitizer project).
- `app/` - the web app (server, job runner, screen). `app/cloud.py` is the online part: the login and the store in
  Supabase. `supabase/schema.sql`, `vercel.json` and `diag/cloud/` belong to it.
- `flat_guard.py`, `bench.py`, `bench_holdout.py`, `qa.py`, `h2h/` - tests and comparisons against reference designs.
- `engines/` - earlier and experimental engine versions; `diag/` - the research scripts behind each engine change
  (for example `diag/h2h/lead/make_*.py` build an engine version from the one before it).
- `digitize_before_*_backup.py` - the engine as it was before each recent change.

## Not in this repository

Client orders and artwork (`jobs/`, `samples/`), test output (`out/`, pictures, stitch files) and the Python
environment stay on the team's machines. The tests need the sample artwork in `samples/` and `out/h2h/frames/`.

Every quality number is from the stitch simulation; nothing has been sewn yet.
