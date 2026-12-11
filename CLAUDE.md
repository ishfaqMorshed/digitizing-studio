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
- **A picture shown to the owner is compared with the app.** Show a job at the size it has in the app. A picture at
  another size (a test at 100 mm beside a 40 mm job) must say so in large words, and is better shown inside the
  app as a job of its own. On 9 Dec 2026 a 100 mm test picture was read as "the chat shows good output, the app
  shows broken output"; it was the same engine at two sizes.
- Wilcom EMB (and ART) are closed formats and cannot be written. The owner knows this; do not reopen it.
- **Digitize what the picture shows; never remove a background.** A coloured square or panel behind a design is
  stitched as drawn. Artwork that needs its background removed arrives already cut out. The owner, 9 Dec 2026,
  stopping an order-form choice Claude had started to build for the Ship's pink square: "you do not remove
  background, you draw what you see on the picture, if some design needs bg removal you will get it already
  removed." Do not propose it again. (Claude's reading, not the owner's words: the plain page along the edge
  of a picture, such as white round a logo, is still not stitched; that rule is older and was not discussed.)
- **The client's file goes straight into the engine.** No tracing, redrawing or upscaling service in between,
  and no tracing step inside the engine either: a picture is read from its own pixels (10 Dec 2026; section
  "Nothing between the client's file and the stitches" below). Do not bring a vectorizer back in any form.

## Run

    python3 -m venv .venv                      # Python 3.9 to 3.12 (numpy/scipy/scikit-image pins do not install on 3.13+)
    .venv/bin/pip install -r requirements.txt  # Windows: .venv\Scripts\pip and .venv\Scripts\python
    .venv/bin/python app/server.py             # http://127.0.0.1:8765 (also .claude/launch.json "digitizing-studio")

The engine runs on its own too: `.venv/bin/python digitize.py --help`.

## Online: Vercel and Supabase (built 10 Dec 2026, live on Vercel 11 Dec, nobody can sign in yet)

- The owner, 10 Dec 2026: "Lets publish this, check supabase to upload it, and then push to git. After that will
  host on vercel", then "Yes, go ahead" to: a new Supabase project, a team login, job storage in Supabase, runs
  inside Vercel's limits. The README's "Online" section says how it works and what is not proven.
- One code base, two ways of running. Without `SUPABASE_URL` the app is the studio Mac's app, unchanged (old and
  new code answered the same on every request for four stored jobs; only the time stamp inside JEF files
  differed). With it, `app/cloud.py` puts a login in front of everything and keeps jobs in Supabase. Keep both
  working: test a change to `app/server.py` with `diag/cloud/test_app.py local` and `online` and `diff` the results.
- A job online is one request (`/api/jobs/<id>/run`, asked for by the browser): the host gives a request no time
  after its answer and stops it at its limit without warning, so a job cut off is marked failed by the next
  request that reads it (`Store._settle`), not by the run.
- Never put the app on a public address without the login, and never add a secret (service-role) key to the
  host: the design is that the database's own rules guard every row and file. Client artwork is in the jobs.
- The owner creates people's accounts and passwords in Supabase themselves. Claude adds emails to
  `team_members` only on the owner's word, and never handles a password.
- The Supabase project exists since 11 Dec 2026: "Digitizing Studio", id `arwqaotbyvfwbwhfjjdg`, organisation
  "DM a1", free plan, Singapore. (On 10 Dec Supabase refused it: 2 active free projects is the limit, counted
  over the organisation's owners and admins. The owner freed a slot and wrote "Slot is free, go".) It holds
  `supabase/schema.sql` and nothing else: no accounts, an empty team list, no jobs. Never touch the "DM Studio"
  project in the same organisation: it is the owner's live product.
- Proven on that project (README, "How far it is proven"): the rules, and every request of the store. Open: the
  first real sign-in (the owner's; Claude cannot type anybody's password into a hosted login) and everything on
  Vercel. A free project is paused after a week without use; the owner wakes it in Supabase's dashboard.
- On the Mac the app runs against the real project from the launch entry `digitizing-studio-online-real`
  (port 8767, in `Business/.claude/launch.json`, which holds the project's address and public key; they are in
  `out/online-test/real/supabase.env` too, outside git). The stand-in entries are `...-online-standin` and
  `...-online-test`. The public key is not a secret, but it stays out of the repository all the same.
- **Vercel builds from a copy of this repository** (11 Dec 2026). The owner gave Vercel this repository's link;
  Vercel's import made a private copy, `ishfaqMorshed/digitizing-studio1` (one commit, the old `main`), and
  deploys that copy's `main` to https://digitizing-studio1.vercel.app (project `digitizing-studio1`, account
  "ishfaqmorshed's projects", free plan). The old version has no login and cannot start there (it answered 500).
  The copy is the git remote `vercel` in this checkout.
- **Releasing to Vercel.** On the free plan Vercel builds a commit only when GitHub knows its author as the
  account's owner. This Mac has no git name set, so a commit made here is signed "apple@...local": pushed straight
  to the copy's `main` it was blocked ("couldn't find a Git account for the commit author"), and Vercel's
  Redeploy button then offers only "Upgrade to Pro" (do not press it). What worked on 11 Dec 2026: the code was
  already on the copy's `main` (the blocked commit), and a small commit made on GitHub's site in the owner's
  Chrome (`DEPLOY.md`) became the newest commit; Vercel built that in 28 seconds. So a release ends with a commit
  or a merge made on GitHub's site as the owner. Never force-push to the copy. A change of Vercel's settings
  counts only from the next build.
- **Live on Vercel since 11 Dec 2026.** The owner pasted the key into Vercel's Environment Variables (Claude does
  not type keys into forms), Claude pressed Redeploy in the owner's Chrome, and https://digitizing-studio1.vercel.app
  now shows the sign-in page: `/` goes to `/login`, the job list answers "Sign in to continue.", a made-up login
  answers "Wrong email or password." (so the app reaches Supabase with the key). Still untested there: a real
  sign-in (no accounts exist yet) and a run.
- Claude can work in the owner's Chrome on the Mac when its Claude extension is connected (it was, from 11 Dec
  2026); without it Chrome can only be looked at.
- To give Vercel the link the owner made this repository public on 11 Dec 2026. It holds the code and these
  notes, no keys and no client files. Whether it goes back to private is the owner's decision.
- The project lets anybody with the public key make an account ("Allow new users to sign up" is on by default).
  Such an account sees nothing, because it is not on the team list. The owner was advised to turn sign-ups off in
  the dashboard; Claude has no way to change that setting.

## How a digitizer builds a design (read before changing the engine)

- `DIGITIZING_RULES.md` is the rulebook: stitch type by shape, direction, underlay, pull compensation, density,
  sequence and trims, with the source of each rule and what the engine does about it. The owner asked for it on
  8 Dec 2026 ("if you do not know, you cannot detect the flaws"). Correct it there first when a rule proves wrong.
- `rule_check.py <job id>` reads a finished job against those rules: detail against size (and the size from which
  the job would sew cleanly), tiny pieces, trims on short moves, colour stops, stitch direction, line width, underlay.
  The app shows the same findings with a job's checks.
- The order size is for the whole picture: a sheet of four logos at 40 mm sews each logo at about 13 mm. Look at
  "Detail against size" before judging the engine on a job. The app shows it as a note above the canvas with a
  "Try it at ... mm" button (`sizeNote` in `app/static/app.js`, `/api/jobs/<id>/copy` in `app/server.py`).
- Installed since 9 Dec 2026 (afternoon): the engine built by `make_stagefix.py`, `make_hug.py`, `make_across.py`,
  `make_tips.py`, `make_tidy.py`, `make_bands.py` (curved satin for band shapes), `make_fringe.py` (a shape's
  soft edge is never a colour of its own), `make_ontop.py` (no connecting run across a finished fill) and
  `make_outer.py` (an outline round the outside is a satin border), in that order on top of `make_reopen.py`
  = `engines/outer`. Installed on 10 Dec 2026 on top of that: `make_direct.py` = `engines/direct` (a picture is
  read straight from its pixels; no vtracer, no vector master); the engine before it is
  `digitize_before_direct_backup.py`. What it still cannot do is
  section 12 of the rulebook (cutting a shape into objects is the largest gap); how a change is tested without `samples/` is section 13.
- Two lessons from those changes (rulebook, section 13): a change must move only what it means to move (compare
  the stitch files of cases it has no business with), and test at sizes between the jobs' sizes, because the
  engine decides by fixed widths and one artwork is built differently at 35, 45 and 50 mm.
- A third, from `make_direct.py` (rulebook, section 15): the engine's width limits (what is a line, what is too
  thin to stitch, what is a border) were set on shapes as the old tracing step drew them, a little bolder than
  the picture. Change how a shape is read and decisions at those limits flip, even when the shape moved by
  0.03 mm. Measure the old reading on test shapes first (`out/review-2026-12-10/direct/dbg/tracer_bias.py`).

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

## Nothing between the client's file and the stitches (owner, 10 Dec 2026)

- The owner: "Let's remove the vectorizer part. We just work on directly on the client file, like the input
  file. And to be honest, we will try to give the highest resolution file. So I guess we do not need the middle
  vectorizer." The app now sends nothing to any outside service and needs no key. Do not add or propose a
  tracing, redrawing or upscaling service again unless the owner asks.
- Tried on 9 Dec 2026 and taken out; the code is kept only for the record in
  `out/review-2026-12-09/engine-test-logs/probes/` (`vectorizer_ai.py`, `recraft_vector.py`):
  - **Vectorizer.AI** (a tracer; the owner had asked for it: "the vectorizer that we are using for free here is
    giving very false art"). Wired in and proved in its free test mode; never used on a real job, because the
    owner's account had no API credits (Web App plan). Measured on its test pictures: the engine read the same
    thread colours and, from a sharp picture, the same shapes; a gain was only to be expected on small or
    blurry files. No stitched comparison was ever made.
  - **Recraft V4.1 Pro Vector through OpenRouter** (an image model, not a tracer; the owner: "Add this
    vectorizer, I have credit on this"). Two real pictures, 0.60 USD: the duck came back as a different duck,
    and on the Ship "LASQUETI TITAN" became "LASQUETI THAN" and the boat was replaced. The owner: "recraft is
    not good as i can see already", then "Yeah remove recraft". The two stitched test jobs are in
    `out/review-2026-12-09/recraft-test/jobs/`, pictures 13 and 14 beside them. One true thing it showed: the
    redrawn duck, being clean flat shapes, stitched with 40 trims where the client's 350 px picture gives 74
    at 90 mm. Clean artwork helps; a model that changes the logo does not.
  - **An upscaler** was discussed and not built: it could only help small or blurry files, and a generative
    one has Recraft's fault on a smaller scale.
- **The engine's own tracing step is gone too.** The owner, later on 10 Dec 2026: "before adding the paid
  vectorizer, we used to have an inbuilt vectorizer as well of the app. I want that to remove as well."
  (Claude had read the first instruction as the outside services only; that reading was wrong.) Until then a
  picture went: colours separated, every edge fitted with curves by vtracer, written as an SVG (the "Vector
  master" tab and file), drawn again on the working grid, stitches. Now `read_picture` lays the
  colour-separated picture on the working grid itself (`flat_layers`, `lay_layers`); there is no
  `design_vector.svg`, no "Vector master" tab, no vector file in the download and no vtracer in
  `requirements.txt`. A vector file the client sends (SVG) is still read as it is: that is the client's file.
- What it costs, said to the owner the same day: fitted curves hid the pixels of a small picture. Without
  them a small picture at a large size shows its pixels a little (1 pixel of a 1,000 pixel picture at 200 mm
  is 0.2 mm). A sharp file of 2,000 pixels or more loses nothing; the order form asks for that.
- Results on the 15 stored cases, before and after, and what was kept from the old step on purpose (shapes a
  touch bolder, so that thin lines survive the width limits): rulebook, section 15. The jobs as the old
  engine left them are in `out/review-2026-12-10/direct/jobs-before/`.

## Known weak spots (2 Dec 2026)

- Painterly or textured artwork (fur, distressed print lettering) gives hundreds of trims; palette detection is fragile
  on low-resolution or JPEG artwork.
- Satin columns for organic shapes and outline smoothing are still behind the owner's older tool (below).
- No editor yet for fixing what the pipeline gets wrong. JEF export has no trims.
- A coloured square behind a design is stitched, by the owner's rule above (9 Dec 2026, the owner's "Ship" job: lettering and a boat on a pink square with a
  thin white frame): the pink is stitched as a fill, two thirds of the stitches, because only the colour along
  the border of the picture is dropped (`separate_colours`; SVG artwork already loses a full-size backing
  rectangle in `read_svg`). Jobs `4a1c8a5a46` and `5c7076e4e3` ("Ship, pink left out", client "Jack's test")
  are the same artwork with the pink made clear, at the scale of the 70 and the 175 mm job: a third of the
  stitches, lettering clean, the boat still a rough black, white and blue shape (the engine keeps only colours
  with enough flat area; rulebook section 12, items 13 and 14). Claude proposed an order-form choice to
  leave such a square out; the owner said no the same day (standing rules). This is how the engine is meant to
  work, not a defect: the Ship's weak part is the boat, not the pink.
- Thread colours in the download (9 Dec 2026, the owner saw "the DST keeps changing colour in Hatch"): DST, EXP and
  U01 cannot hold colours, so every viewer shows its own; nothing in the file is wrong. The app's download writes PES
  as version 6 (exact colours and names; version 1 kept only Brother chart numbers, navy came back black), marks the
  formats that keep colours and adds a PES beside the DST (`FORMAT_COLOURS`, `WRITE_SETTINGS` in `app/engine.py`).
  The engine's own `design.pes` in a job folder is still version 1; the app never serves it.
- `engines/paint` (painted-artwork engine) is not installed: reviewers found blocking defects (small script lettering,
  opaque background, small lettering on painted art erased).
- **Artwork with colour fades (gradients)** (10 Dec 2026, the owner's "Test 6" jobs `82b46a8b8a` at 100 mm and
  `1d0921c3e1` at 175 mm: an "A&T Custom" badge on black, every shape fading violet to pink to orange, no flat
  colour anywhere). The colour step cuts a fade into about 5 thread colours in level stripes, so every shape is
  stitched as striped pieces (8 threads, 12 stops, 154 trims at 175 mm). A 2 pixel white edge round the big
  letters (0.27 mm at 175 mm) is left out. The black round the design is read as the garment and not stitched,
  but closed black inside "&" and "O" is stitched. `engines/outer` (the engine before `direct`) gives the same
  result on this file, so the tracing step was not the cause. The owner: "the output does not match and the
  output is very bad ... If you cannot actually go up to the mark, just tell me that it is not possible."
  Claude's answer that day: any picture in, 90% match out, automatically, is not possible; flat-colour logos at
  a sensible size work; thread cannot show a smooth fade at all; what can be built for fades is whole shapes in
  1 or 2 threads, hairline edges as a stitched border, and open holes in letters. Not built; it waits for the
  owner's yes. Picture: `out/review-2026-12-10/07-at-custom-175mm-where-the-match-is-lost.png`.
- **The accuracy numbers do not see a wrong reading of the picture.** Edge match and outline accuracy compare the
  stitches with the engine's own reading of the artwork (first panel of `design_match.png`), not with the
  client's picture: the A&T job shows 97.9% while the eye says bad. Never quote them as "match to the artwork"
  when the artwork has fades, shading or colours the engine left out; look at the picture beside the preview.

## Related

- **Embroidery Digitizer**, the owner's older automatic digitizing tool (separate folder, Windows app that also runs on
  Mac). Treat it as read-only from here. Its edges, satin and product shell were judged better; this project wins on
  lettering and keeping the artwork's colours and shapes. The thread renderer here came from it.
- The requirements document (PRD, with a Hatch parity checklist) is a Claude Docs page in the owner's account; ask the
  owner for it before changing scope or planning a release.
