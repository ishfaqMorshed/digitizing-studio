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
  - Stitch player: play, pause (space bar), step by colour, seek, speed.
  - Design information, colour sequence, automatic checks, match report.
- **Export**: any of the 9 machine formats (DST, PES, PEC, JEF, EXP, VP3, XXX, U01, TBF) as
  one zip with the worksheet PDF, the preview and the vector master.
- **Jobs list** with status: Processing, Needs review, Approved, Delivered, Failed.
- **Re-run** a job with changed order details.

## Not built yet (rest of Release 1)

- Editable objects and the light fixes that depend on them (reorder colours, delete or
  recolour a shape, change one shape's stitch type, angle, density, underlay, pull).
- Accounts and roles.
- Hoop-fit and needle-count checks (need machine profiles).

## Files

- `app/server.py` - web server and jobs API
- `app/engine.py` - runs a job, checks, export, worksheet
- `app/static/` - the screen (HTML, CSS, JavaScript)
- `jobs/<id>/` - one folder per order: artwork, order, result, stitch plan, exports

## After an engine update

With the app running, `python rerun_jobs.py` (in the folder above this one) runs every stored job again with its saved order details and prints stitches, trims, colour changes and the checks for each.
