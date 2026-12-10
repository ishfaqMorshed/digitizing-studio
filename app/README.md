# Digitizing Studio - Release 1, first slice

A local web app around the auto-digitizing pipeline (`digitize.py`).

## Run

    .venv/bin/python app/server.py

Then open http://127.0.0.1:8765

## What it does

- **New order**: upload artwork (PNG, JPG, WEBP, BMP, SVG) with size, machine, placement,
  fabric, thread colours and small-text wording.
- **Pipeline run** in the background; a logo takes a few seconds.
- **Review screen**, laid out like Hatch: toolboxes left, canvas centre, dockers right,
  design palette and status bar below.
  - Realistic view and stitch view (key `T`), zoom, pan.
  - Stitch player: play, pause (space bar), step by colour, seek, speed. A job that has just been run (new
    order, re-run, or the size note's button) plays its stitch-out once on its own, in about 12 seconds.
  - A ruler in the corner of the canvas and "about N× real size" show how big the design really is.
  - Size note above the canvas when the artwork is finer than thread can sew at the ordered size (the checklist's
    "Detail against size"): what that means, the size from which it sews cleanly, and "Try it at ... mm", which
    runs the same artwork at that size as a new job and leaves the order as it is.
  - Design information, colour sequence, automatic checks, match report.
- **Export**: any of the 9 machine formats (DST, PES, PEC, JEF, EXP, VP3, XXX, U01, TBF) as
  one zip with the worksheet PDF and the preview.
  Thread colours: DST, EXP and U01 hold stitches and colour stops only, so Hatch (or any viewer) shows its own
  colours for them; that is the format. PES (written as version 6), VP3, XXX and TBF keep every thread's own
  colour; PEC and JEF keep the nearest colour of the maker's chart (`FORMAT_COLOURS` in `app/engine.py`). The
  export box marks the formats that keep colours and ticks PES beside DST, so the download always holds one file
  that opens in the right colours. The worksheet lists the colour order for the machine.
- **Jobs list** with status: Processing, Needs review, Approved, Delivered, Failed.
- **Re-run** a job with changed order details.
- **Checklist** (`rule_check.py`, rules in `DIGITIZING_RULES.md`): a hand digitizer's objections to the stitch
  plan, shown with the job's checks.

## Not built yet (rest of Release 1)

- Editable objects and the light fixes that depend on them (reorder colours, delete or
  recolour a shape, change one shape's stitch type, angle, density, underlay, pull).
- Roles. (Online the app has a team login, `app/cloud.py`; on the studio Mac it has none.)
- Hoop-fit and needle-count checks (need machine profiles).

## Files

- `app/server.py` - web server and jobs API, the same on the studio Mac and online
- `app/cloud.py` - online only: the team login, jobs and files in Supabase (see "Online" in the README above this folder)
- `app/engine.py` - runs a job, checks, export, worksheet
- `app/static/` - the screen (HTML, CSS, JavaScript); `login.html` is the online sign-in page
- `jobs/<id>/` - one folder per order: artwork, order, result, stitch plan, exports

## After an engine update

With the app running, `python rerun_jobs.py` (in the folder above this one) runs every stored job again with its saved order details and prints stitches, trims, colour changes and the checks for each.
