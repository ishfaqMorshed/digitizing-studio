# diag/scorer

Scratch folder of the measurement track ("package 0"). The deliverables it supports live in the
workspace root: `qa.py`, `bench_holdout.py`, and `bench_ref/cases_holdout.json`.

Nothing in this folder, and nothing these tools report, has been sewn on a machine.

## Pull test card

Purpose: settle the pull-compensation constant on real fabric, once. The only evidence today is
one hand-digitized file (about 0.13 mm per side on pique, at every width); every other pull
figure in the engine is a guess.

| file | what it is |
|---|---|
| `pull_test_card.svg` | the card drawn 1:1, every column labelled; print it as the legend and measurement sheet |
| `pull_test_card.dst`, `.pes` | the same card as a one-colour stitch file, 78 x 49 mm, 2,346 stitches, 31 trims |
| `pull_test_card.json` | stitched width of every column, read back from the DST |
| `pull_test_card_preview.png` | picture of the stitch file |
| `make_pull_card.py` | generator; rerun to change widths, pulls or density |

Sew the **stitch file**, not the SVG. Running the SVG through the digitizer would add the
engine's own compensation and defeat the test.

Layout: six rows, drawn widths 1, 2, 3, 4, 5, 6 mm. Each row holds three satin columns 20 mm
long, stitched with 0.00, 0.20 and 0.40 mm of compensation per side, left to right (stitch
length = drawn width + twice the compensation: 1.0 / 1.4 / 1.8 mm in the first row, 6.0 / 6.4 /
6.8 mm in the last). Satin spacing 0.40 mm. Underlay as the engine does it today: a centre run
under the 1 mm row, a zigzag at 60 % width under the others. Left of each row two run-stitch
ticks sit exactly the drawn width apart. A run-stitch triangle marks the top-left corner.

How to use it:

1. Hoop the production fabric with the production backing (and topping, if the job uses one).
2. Sew the card. Turn the design 90 degrees on the machine and sew it again beside the first:
   knits pull differently along and across the grain.
3. Measure each column's sewn width in three places away from the ends (calipers or a thread
   loupe), take the middle value, and write it on the printed card.
4. Pull per side = (stitched width - sewn width) / 2. The stitched widths are on the card.
5. Read the result:
   - the compensation to use for a width is the pull measured there (the column that comes out
     at its drawn width, between the ticks, shows it without calipers);
   - if the pull is about the same in all six rows, one constant per fabric is right;
   - if it grows with width, the constant must depend on width, and the six rows give the curve.
6. One card per fabric the shop sells: pique, fleece, twill, cap, towel.

Caveats. The stitch file was written by a script and checked only by reading it back (all 18
columns have the labelled stitch length to 0.1 mm); it has not been on a machine. Stitch
lengths of 6.4 and 6.8 mm in the last row are long for satin; sew at reduced speed. The card
measures satin columns only, not the pull along tatami rows.

## Hold-out cases

`make_holdouts.py` builds `bench_ref/cases_holdout.json`, `bench_ref/saints_rot90_vector.svg`
and the frozen input copies in `holdout_inputs/`, using only the frozen reference engine. Run
them with `python bench_holdout.py --engine engines/<name> --out out/holdout/<name>` and score
the result with `python qa.py --run out/holdout/<name>`.

## Self-test

`python diag/scorer/selftest.py` copies only `<case>_stitches.json`, `<case>.dst` and
`metrics.json` of `out/bench/baseline` to a temporary folder, runs `qa.py` there, records every
workspace file it opens (only `bench_ref/` and the hand-digitized sample) and runs 28 checks, 25 of them figures compared
against what the specialists measured with their hand-run scripts. Run it after any change to
`qa.py`.

## Other files

`explore_*.py` are the checks behind the scorer's choices (junction filter for the pull table,
connector detection against `diag/sequencing/exposure.py`, stitch-type pictures). `qa_*.txt`,
`holdout_*.txt` are saved tables. `bench_ref_md5_before.txt` records the checksums of
`bench.py` and `bench_ref/` before this track added its two files there.
