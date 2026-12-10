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

## What is where

- `digitize.py` - the engine: artwork to stitches, checks, previews and machine files. A picture is read straight from its pixels (no tracing step since 10 Dec 2026).
  It can also run on its own: `.venv/bin/python digitize.py --help`.
- `trueview.py`, `app/static/trueview.js` - the realistic preview: every stitch drawn as a raised, twisted thread
  (taken from the Embroidery Digitizer project).
- `app/` - the web app (server, job runner, screen).
- `flat_guard.py`, `bench.py`, `bench_holdout.py`, `qa.py`, `h2h/` - tests and comparisons against reference designs.
- `engines/` - earlier and experimental engine versions; `diag/` - the research scripts behind each engine change
  (for example `diag/h2h/lead/make_*.py` build an engine version from the one before it).
- `digitize_before_*_backup.py` - the engine as it was before each recent change.

## Not in this repository

Client orders and artwork (`jobs/`, `samples/`), test output (`out/`, pictures, stitch files) and the Python
environment stay on the team's machines. The tests need the sample artwork in `samples/` and `out/h2h/frames/`.

Every quality number is from the stitch simulation; nothing has been sewn yet.
