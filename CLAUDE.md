# Digitizing Studio - notes for Claude

The owner runs an embroidery digitizing business. Clients send a logo (PNG/JPG, sometimes vector) with size, machine,
machine software, thread colours and placement; the team sends back a machine stitch file. This project automates
that: artwork and order details in, finished machine file out. It is a web app for the team only (`app/`) around one
engine (`digitize.py`). These notes carry over what the owner has told Claude in earlier sessions.

## The owner's standing rules

- **The output is the final, ready-to-use machine file.** Never propose finishing or fixing files in Hatch or any
  other digitizing software, or converting through it. Hatch is only a viewer for checking files. When quality falls
  short, improve the engine (or the planned in-app editor). It is fine to say honestly what the tool cannot do yet.
- **Outline first, like a hand digitizer.** Every object starts with a running stitch round its outline, then its
  underlay, then the top stitching. The owner's reference is a screen recording of their hand digitizer's work in
  Wilcom; copy the construction seen there, not only the look.
- **Previews must look like real thread.** Every picture of stitches shown to the owner or a client (app player,
  preview PNG, thumbnails, comparison sheets) uses the thread model in `trueview.py` / `app/static/trueview.js`
  (raised, twisted thread like Wilcom TrueView). Flat line drawings read as wrong. The flat "Stitches" view is the
  technical view only.
- **Nothing has been sewn.** The company owns no machines and never sews, so do not ask the owner to run a
  stitch-out; a sew-out can only come back from a client. Every quality number is a simulation: say so.
- **Judged by eye.** The owner knows embroidery well (satin, tatami, trims, underlay, pull compensation, objects) and
  judges by the preview and against their hand digitizer's files: stitch count, trims, objects, edge finish. Look at
  close-ups before reporting a result, and show before/after pictures.
- **Plain, brief answers; fast, visible results.** Their English is informal and short. Prefer direct, hands-on work
  with short progress notes and something they can look at in the app. Do not start multi-agent programmes unless
  they ask for one.
- **Keep the machine quiet.** Heavy work (benchmarks, renders, test runs) one process at a time, at low priority
  (`nice -n 10`), no process pools, at most 2 maths threads. Tell any subagent the same.
- **Teammates use the app too.** Jobs appear that Claude did not create: check for new jobs before re-running or
  changing stored ones, and never delete their jobs.
- **Client files stay out of git.** `jobs/`, `samples/`, pictures, stitch files and test output are in `.gitignore`.
- Order sizes are in millimetres; unit mix-ups happen (someone once entered 5 x 5 mm for a full illustration), so
  size problems need plain messages.
- Wilcom EMB (and ART) are closed formats and cannot be written. The owner knows this; do not reopen it.

## Run

    python3 -m venv .venv                      # Python 3.9 to 3.12 (numpy/scipy/scikit-image pins do not install on 3.13+)
    .venv/bin/pip install -r requirements.txt  # Windows: .venv\Scripts\pip and .venv\Scripts\python
    .venv/bin/python app/server.py             # http://127.0.0.1:8765 (also .claude/launch.json "digitizing-studio")

The engine runs on its own too: `.venv/bin/python digitize.py --help`.

## Changing the engine

- Each change is a patch script, `diag/h2h/lead/make_<name>.py <source digitize.py> <target digitize.py>`, that
  applies asserted text replacements to the current engine and writes `engines/<name>/digitize.py`. Test there.
- Install: copy the current `digitize.py` to `digitize_before_<name>_backup.py`, then copy the new engine over it.
- `flat_guard.py --engine <folder>` compares the stitch plans of the reference designs by hash. It must print
  "ALL IDENTICAL" for changes that should not move a stitch. When stitches are meant to change, check the pictures
  and `bench.py` / `bench_holdout.py`, then refreeze with `--freeze`. These tests need the sample artwork
  (`samples/`, `out/h2h/frames/`), which is not in the repository: ask the owner for it.
- The app imports the engine when it starts: restart it after an engine change, then `python rerun_jobs.py [job id ...]`
  runs stored jobs again with their saved order details.
- `diag/` holds the research scripts behind each change; some have hard-coded paths from the owner's Mac.

## Quality measures (all simulated)

- **Edge match** (`match_report`): share of the artwork within 0.3 mm of the simulated top thread. Target 99.5%.
- **Outline accuracy** (`element_report`, the app's process view): for every element, the share of its visible outline
  where the stitched edge lies within 0.3 mm; satin is drawn as sewn, i.e. minus the pull compensation it was given.
  The owner asked for 100%. On 2 Dec 2026: bull 99.2%, frogs 98-99.5%, saints lettering 90.5%, wolf 85%, so every job
  shows "Needs review" until the engine gets there. Misses come mostly from later shapes overlapping earlier ones by
  more than 0.3 mm and from tiny pieces covered by later colours.
- Pull compensation is calibrated on the only hand-digitized reference so far (the bull logo).

## Known weak spots (2 Dec 2026)

- Painterly or textured artwork (fur, distressed print lettering) gives hundreds of trims; palette detection is fragile
  on low-resolution or JPEG artwork.
- Satin columns for organic shapes and outline smoothing are still behind the owner's older tool (below).
- No editor yet for fixing what the pipeline gets wrong. JEF export has no trims and PES is an old version.
- `engines/paint` (painted-artwork engine) is not installed: reviewers found blocking defects (small script lettering,
  opaque background, small lettering on painted art erased).

## Related

- **Embroidery Digitizer**, the owner's older automatic digitizing tool (separate folder, Windows app that also runs on
  Mac). Treat it as read-only from here. Its edges, satin and product shell were judged better; this project wins on
  lettering and keeping the artwork's colours and shapes. The thread renderer here came from it.
- The requirements document (PRD, with a Hatch parity checklist) is a Claude Docs page in the owner's account; ask the
  owner for it before changing scope or planning a release.
