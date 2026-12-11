# Digitizing rules

How a hand digitizer builds a stitch file, written down so the engine (`digitize.py`) can be held to it.
Started 8 Dec 2026 after the owner asked Claude to learn the craft before changing the engine again.

Read this before changing the engine. Run `rule_check.py` on a job to see which rules it breaks.
When a rule here turns out wrong (a client's sew-out, the owner's hand digitizer), correct it here first.

**Nothing in this project has been sewn.** Numbers below are what the sources teach, or what the engine is set to.
Where the two differ, it says so.

## Where the rules come from

| Source | What it gave |
|---|---|
| Hatch Embroidery 4 lessons (the owner's playlist, 37 videos; the teaching ones are "Digitizing: introduction to the basics", "Auto-digitizing", "Digitizing a patch", stitch types, connectors, knockout, stitch effects, lettering) | The working method: stitch type by shape, angle across the narrow side, overlaps, sequence, fewer trims, simplify small designs. The other videos are feature tours. |
| Wilcom EmbroideryStudio online help (`docs.wilcom.com/embroiderystudio/28/en/OnlineHelp/`: Quality/stabilizing, Quality/quality, Quality/connectors, Digitizing/stitches, Digitizing/properties, Automatic/automatic) | Underlay types by column width, pull compensation by fabric, auto split, shortening, smart corners, connectors, what auto-digitizing does and its limits. Many default values are only in screenshots: treat a number not listed here as unknown. |
| Wilcom and Hatch blogs (stitch spacing, push and pull compensation, minimizing trims, connectors, Auto Fabric) | Density, pull values, trim rules. |
| Ink/Stitch documentation (satin column, fill stitch, running stitch, push/pull tutorial) | An open implementation of the same ideas, with parameters. |
| Trade guides: Impressions (Erich Campbell), ASI (Steve Freeman), Printing Impressions, AMANN, Custom Ink design tips, EduTech Wiki | Minimum sizes, small lettering, what bad automatic files look like. |

### Video lessons (9 Dec 2026)

The owner asked Claude to find the best lessons on YouTube (Hatch first, Wilcom second) and learn how a person
takes one design from nothing to a finished file. 24 lessons, about 9 hours, were read as transcripts: what the
teachers **say**. What they only show on screen without saying it is not in here.

| | Lesson | What it gave |
|---|---|---|
| Y1 | OML Embroidery (Sue Brown): [Hatch Embroidery: How to digitize a logo for a customer! Step by Step](https://www.youtube.com/watch?v=j8nx9m4cP6k), 47 min | The fullest Hatch walk-through of a customer's logo: sizing, lettering, satin columns, overlaps, outlines, checking. **Start here.** |
| Y2 | Sakura Apparel: [Best In-Depth Embroidery Digitizing Tutorial, Hatch](https://www.youtube.com/watch?v=u1NU-ZUl1QY), 38 min | A character: satin silhouette outline, tatami per colour, triple run for inner lines, a hole cut under what lies on top. |
| Y3 | KC Apparel and Design: [Digitizing Your First Logo the Easy Way, Hatch v3](https://www.youtube.com/watch?v=P3kbSgsPJPY), 37 min | Auto-digitize, then repair by hand: letters cut apart, angle lines added, corners, small text set in a stock font. |
| Y4 | fiercekittenz: [Hatch Embroidery Program: Beginner Digitizing Tutorial](https://www.youtube.com/watch?v=6cJnwNoHEIc), 33 min | Background first, details in travel order, holes under top objects, start and stop points. |
| Y5 | Lashley Creations: [Let's Digitize a Bee!](https://www.youtube.com/watch?v=QZU1qzQ_D-k), 36 min | One limb in three stitch types (tatami, satin, run), connector runs hidden under later colours, thin lines redrawn thicker. |
| Y6 | TheEmbroideryHomie: [Digitizing a Simple Embroidery Design Using Wilcom](https://www.youtube.com/watch?v=xqTZ57nS9SI), 24 min | A duck in Wilcom: outlines as satin columns, fills drawn to the middle of the outline, outlines last. |
| Y7 | easydigitize: [How to Digitize Your Own Logo: Using Hatch](https://www.youtube.com/watch?v=R9nZS8CXIPA), 13 min | Click-to-fill, then by hand: close holes, switch to satin, reshape overlaps, add the outline. |
| Y8 | Little Comfy Goods: [How to use Hatch Embroidery 3, A Beginners Guide](https://www.youtube.com/watch?v=uycT6fQR7aw), 31 min | A leaf: fills in sequence with a short run linking each, angles set per piece. |
| Y9, Y10 | Embroidery Legacy: [How to Digitize a Logo](https://www.youtube.com/watch?v=xEJNP10o0wQ), 18 min; [How to Digitize SIMPLE Designs](https://www.youtube.com/watch?v=nc1l6Kk8MtQ), 14 min | Logo in satin columns with overlaps and tie-offs; a 1 inch flower entirely in satin, parts 1.1 to 5.2 mm wide. |
| Y11, Y12 | Wilcom: [Digitizing for embroidery with EmbroideryStudio](https://www.youtube.com/watch?v=NAq0OakWnRU), 9 min; [Simple embroidery digitizing tutorial](https://www.youtube.com/watch?v=Oy1rRVoFmeU), 12 min | The maker's own order of work. |
| Y13, Y14 | Embroidery Legacy: [Embroidery Digitizing 101](https://www.youtube.com/watch?v=qoZg1c6UwEI), 21 min; [Free Digitizing 101 Course](https://www.youtube.com/watch?v=3xpLqGkHHQM), 17 min | The three stitch types and their limits, density, underlay, pull, trims. |
| Y15 | Embroidery Legacy: [Master Digitizing the Satin Stitch](https://www.youtube.com/watch?v=WH-RlNIHKOs), 21 min | Satin: widths, points placed opposite each other, turning, travel and trims inside lettering. |
| Y16 | Embroidery Legacy: [How to Digitize Small Embroidery Designs](https://www.youtube.com/watch?v=XuM0-09FtJU), 17 min | What to change when a design is small. |
| Y17, Y18, Y19 | Embroidery Legacy: [Embroidery Medic: Clean Logos 101](https://www.youtube.com/watch?v=pHEsUIwDuyU), 22 min; [Why This Logo Puckers](https://www.youtube.com/watch?v=nLnYwLh9e44), 29 min; [Fix These Digitizing Mistakes](https://www.youtube.com/watch?v=bhju-sCb8sg), 13 min | Bad files taken apart: gaps, trims, stacked density, fill direction, push and pull. |
| Y20 | Embroidery Legacy: [How to Resize Embroidery Designs](https://www.youtube.com/watch?v=_7Wp_CN6Y6w), 13 min | Why a finished stitch file only resizes by about 10 %. |
| Y21, Y22, Y23 | Romero Threads: [The Ultimate Embroidery Cheat Sheet](https://www.youtube.com/watch?v=n2s8V8Zaois), 24 min; [The Perfect Underlay Settings](https://www.youtube.com/watch?v=Pl6laTxbbIg), 17 min; [Push Pull Compensation](https://www.youtube.com/watch?v=5cyU0iYY4kI), 34 min | Numbers: satin widths, underlay by column width, pull values. |
| Y24 | OML Embroidery (Sue Brown): [Hatch: How to change stitch angles](https://www.youtube.com/watch?v=YwGwc82zKYY), 6 min | Angles: a leaf as two halves with mirrored angles, the seam reads as the vein. |

## 0. From artwork to finished file: the order a digitizer works in

The same order runs through every walk-through above. The right-hand column is what the engine does at that step
when a job is started, and where it does not yet.

| Step | The digitizer | The engine |
|---|---|---|
| 1. Size first | Sets the artwork to the size it will be sewn, then measures the thinnest line and the smallest letter before drawing anything. What is under about 1 mm is made thicker, turned into run stitch or left out, and the customer is told. Shading, 3D effects and an outline with a drop shadow do not survive a small size (Y1); colour blends and the smallest details are left out and thin veins redrawn thicker (Y5, Y10). | The order size in mm sets everything. `rule_check.py` "Detail against size" and the app's size note say what is too fine and from which size it is clean. Lines are never thinner than `MIN_OUTLINE`; under 0.7 mm they are run stitch. **Not yet:** simplifying the artwork itself for a small size (section 12). |
| 2. Fabric | Chooses the fabric first: it sets underlay, pull compensation and density (Y13, Y18). | `FABRICS` (twill unless the order says otherwise). |
| 3. Read the picture | Decides for every part: fill, column or line; what lies on what; which colour when; where the stitches will run (Y1, Y2, Y9). | `analyse_colour`, `split_comp`, `is_linework`; one thread colour per drawn colour. |
| 4. Back to front | Largest and lowest areas first, then what lies on them, details, lettering, and outlines and borders last (Y2, Y4, Y6, Y11). One lesson sews each black outline straight after the colour it borders so later layers cannot push it (Y2). | `order_items`: by layering, line work last. |
| 5. One object at a time | Outline, stitch type, stitch angle, underlay, then where the needle enters and leaves (Y1, Y4, Y8). | The owner's rule: a running stitch round the outline, the underlay, then the top stitching. |
| 6. Columns | A band, a letter stroke or a border is a satin column: points placed opposite each other down both sides, angle lines so the stitches turn with the shape. Round a corner angle lines are set one after another, so the stitches turn through it smoothly (Y3, Y15). Wider than about 7 mm it is split or becomes a fill. | Lines: `stroke_stitches`. Letters on a ground: `letter_satin`. Since 9 Dec 2026 a shape that is one band up to 7 mm wide: `make_bands.py` (section 2). **Not yet:** a shape that is part band, part body. |
| 7. Overlap and pull | Neighbours overlap: a fill is drawn to the middle of the outline that will cover it; a hole cut in the lower layer is smaller than the object above it (Y4, Y6). Shapes are drawn wider along the stitch for pull, and open ends shorter for push (Y19, Y23). | 0.7 mm overlap under whatever is stitched later; pull compensation on satin. **Not yet:** shortening open ends for push, pull compensation on open fill edges. |
| 8. Join up | The next object starts where the last one stopped. Connecting runs are laid where a later colour will cover them. A trim only when the jump is too long to hide (Y4, Y5, Y15, Y17). | `link_blocks`, `NO_TRIM`. |
| 9. Check | Plays the stitch-out in the stitch player, looks for gaps, long stitches and needless trims, then sews a sample and edits from it (Y1, Y13). | The app plays the stitch-out when a job finishes; realistic view; `rule_check.py`. **No sew-out here:** nothing in this project has been sewn. |

Numbers the lessons gave that were not in the rules yet (they do not always agree; see section 11):

| What | Value | Lesson |
|---|---|---|
| Run stitch length | Never under 0.5 mm; 1 to 1.5 mm and longer is comfortable; at most 5 to 7 mm on clothing (the machine jumps and trims at 12.1 mm) | Y14 |
| Fill stitch length | 4 to 6 mm, never less | Y14 |
| Satin width | Narrowest: 0.5 mm, and a thinner line is drawn wider than the artwork (Y5); a 0.5 mm satin sinks into the fabric, so at least 1 mm, and about 1.5 mm to be safe, more on terry cloth (Y13, Y14); not under 1.5 mm (Y21). Longest stitch: 5 to 7 mm on clothing and up to 12 mm on things that are not worn (Y13, Y14); 7 to 9 mm (Y21) | Y5, Y13, Y14, Y21 |
| Satin underlay by width | About 1.5 mm: centre run only. Near 4 mm: edge run, then zig-zag. 6 to 8 mm: double zig-zag. Less under a satin border that lies on a fill | Y22 |
| Centre run | 2.2 mm stitches, never under 0.8 mm; 1.8 mm under lettering below 5 mm tall | Y22 |
| Edge run inset | 0.35 mm, 0.7 mm on tight curves | Y22 |
| Fill underlay | 4 mm stitches, rows up to 6 mm apart, never 1 mm; a double layer runs 45 degrees each way | Y22 |
| Pull compensation defaults | 0.17 mm in Wilcom, 0.2 mm (0.008 in) in Hatch. 0.17 mm still left gaps where two fills of different angle met: they were drawn past the artwork on the pull sides | Y2, Y21, Y23 |
| A trim | Costs the time of about 120 stitches (section 7 has 70, from a trade guide) | Y13, Y14 |
| Layers | Two or three layers of stitching at most on one spot; lower layers are thinned or cut away | Y4, Y17 |
| Fill direction | Neighbouring fills at different angles; the object on top angled differently from the fill under it | Y4, Y5, Y23 |

What the lessons say automatic digitizing gets wrong, in Hatch itself (Y3, Y4, Y7): one stitch direction for a whole
object, joined letters stitched as one lump, odd ends on columns, far too many trims, no overlap and no pull
compensation, a border turned into a fill. Every one of them is then repaired by hand. These are the faults to
hold this engine to (section 9).

## 1. Size decides what can be sewn

Thread is about 0.4 mm thick (40 wt). A design is drawn with that pen, and nothing finer.

| Rule | Value |
|---|---|
| Narrowest satin column | 1.0 mm is safe, 0.8 mm with care. Never narrower than the needle. |
| Thinner lines | Run stitch (one thread, about 0.4 mm) or triple run (about 0.6 mm), or left out. |
| Gaps and counters | Need 0.8 to 1.0 mm to stay open. Lines closer than about 0.5 mm merge. |
| Lettering | Under about 4 to 5 mm tall needs special care: centre-run underlay or none, less density, 60 wt thread and a small needle. |
| Small designs | Simplify. Do not split a small design into many tiny objects with tiny stitches. A 2 mm patch of a few stitches can knot or break thread. |

The order size is for the **whole picture**. A sheet of four logos ordered at 40 mm sews each logo at about 13 mm.

Engine: `MIN_OUTLINE = 1.1` (lines are never stitched narrower), `MIN_SATIN = 0.5`, `LEGIBLE_MM = 4.0`.
Lines under 0.7 mm wide become run stitch; short thin pieces under 0.9 mm are stitched at their real width.
Since 9 Dec 2026 a fleck that is not a line, under 1 mm2 and thinner than the thread is left out (`fleck`), and the
fill round it runs across it; a dot with real width (a nostril, a full stop) is kept.
`rule_check.py` measures how much of a job is finer than 1.0 mm lines and 0.8 mm gaps, and the size from which it
would be clean ("Detail against size").

Open: the owner has not yet decided whether 1.1 mm should come down to 1.0 or 0.8 mm (asked 8 Dec 2026).

## 2. Stitch type follows the shape

| Shape | Stitch |
|---|---|
| Fine detail, thin outline | Run or triple run. Hatch's triple run in the lessons: 2.5 mm stitches, shortening to 0.8 mm on curves. About 1.8 mm on tight curves. |
| A column 1 to 7 mm wide: borders, lettering, tails, leaves | Satin, turning with the shape. Above about 7 mm the stitch is split (auto split). |
| Anything wider | Tatami fill, about 4 mm stitches. |

- One object, one stitch type: a leg in satin on a body in tatami reads as a mistake.
- The "blob" rule: a satin too wide for its place (an eyelash at 1.5 to 2 mm beside the eye) becomes a triple run.
- Delete the run-stitch outlines an automatic tool puts round everything unless the artwork has them.

Engine: lines up to about 2.6 mm wide are satin along their centre line (`stroke_stitches`). Small shapes under
120 mm2 and up to 7.5 mm across are satin across their short side (`blob_satin`). Everything else is tatami.
Since 9 Dec 2026 the sliver left along a solid shape's edge when it is taken apart is the shape's own edge, not a
line stitched on top of it (`HUG_SHARE`; the apple logo had a strip sewn along its side).
A thin part left over when a large shape is taken apart (`split_comp`) is such a line when it is under 1.2 mm
wide, or up to 3 mm wide and of even width (`is_linework`: the 90th percentile of its width at most 1.3 times the
median; letters and flames swell and pinch and are not lines). Anything else goes back into the fill.
Since 9 Dec 2026 (`make_outer.py`) a long outline round the outside of the design is a line up to 4 mm wide also
where it swells and tapers (`is_border`: at least 20 mm long, width varying up to 1.6 times, the page along 35 %
of it; 4 mm because 1.6 x 4 mm keeps its widest stitch under the 6.8 mm at which satin is split). A border is
satin in every lesson, and `build_passes` stitches it last. Before, the black outline round the duck's hair tufts
was a satin border at 40 mm and a ragged strip of fill at 70 mm (its width varies 1.3 to 1.4 times, a hair's
breadth either side of the even-width limit), and the 3.3 mm rim of the 90 mm duck was a satin only by accident.
Since 9 Dec 2026 (`make_bands.py`) a free shape that is one long column (a swoosh, a beak, a tail, a ring) is a
satin that turns with the shape, edge to edge, the way the column tool is used in every lesson (Y3, Y15). It is
stitched by the machinery that already did letters (`letter_satin`). What counts as a band is `is_band`:

- not a line (those are stitched along their centre line already) and no wider than 7 mm (`BAND_MAX`);
- its centre line is at least 3 times as long as the shape is wide (`BAND_LONG`), and so is each of its columns;
- at most 3 columns (`BAND_CHAINS`): a shape with many arms stays a fill;
- no openings except a ring's own middle: a face with eyes is a fill, not columns wound round each eye;
- its edges are edges of the artwork: at most 15 % of its outline may be a cut inside its own colour (`BAND_CUT`).
  A piece divided off a larger area of the same thread stays a fill like the rest, or the join shows;
- it is not too wide for satin: at most 5 % of its stitches may be longer than 6.8 mm (`BAND_SPLIT`), the length
  from which the engine divides every stitch (`SPLIT_LEN`). Satin that is partly divided looks patchy. The swoosh
  at 40 mm has 4 % such stitches and is satin; the duck's tongue at 70 mm has 7 % and stays a fill;
- the columns cover the shape (at most 5 % bare, `BAND_MISS`) without spilling over its edge.

A shape that fails any of these stays what it was: a small straight piece keeps its straight satin
(`blob_satin`), the rest is a tatami fill stitched across its narrow side (section 3).
**Gap:** a shape that is part band and part body (a head with hair tufts, a bird with a wing) is still one fill.
A digitizer cuts it into objects by hand first (section 12).

## 3. Stitch direction

- Across the narrow side of the shape: short stitches, no need to split them, smooth long edges.
- Neighbouring objects get different angles, so light separates them.
- A shape stitched on a filled ground is angled at least 45 degrees off the ground's rows, or it sinks in.
- Rows should not meet a long edge at a small angle: the row ends then step along the edge about 1 mm apart and
  it looks saw-toothed. Across an edge (smooth, like a satin) or along it is clean. (Seen here on the fox's ears,
  9 Dec 2026; it is the "saw-toothed edges" fault of section 9.)

Engine: every fill of a colour takes that colour's angle from `FILL_ANGLES`. Since 9 Dec 2026 (`across_angle`) a fill
that is one column is stitched across its long axis: at least 3 times longer than wide, no wider than 12 mm on
average, and at least half of its outline running along its length (swoosh 75 %, a bar 81 %, the duck's beak 63 %).
A piece that is long only as a group keeps the colour's angle (the fox's two ears are one piece: 16 %).

## 4. Underlay

| Under | Underlay |
|---|---|
| Narrow satin (under about 2 to 3 mm) | Centre run. |
| Wider satin | Edge run, then zig-zag or double zig-zag. |
| Fill | Edge run round the outline, then tatami underlay across the top stitching, 3 to 4 mm apart. |
| Small lettering | Centre run only, or none. Never edge run. |

Keep underlay at least 0.4 mm inside the edge. Prefer more underlay to more density.

Engine: fills get an edge run 0.5 mm inside (`EDGE_RUN_INSET`) and, above 15 mm2, underlay 1.9 mm apart with 3.5 mm
stitches at 45 degrees to the top. Satin columns get a centre run under 1.6 mm, zig-zag under 2.0 mm, edge walk plus
zig-zag from 2.0 mm. This follows the rule.

## 5. Pull compensation and overlaps

Thread pulls a shape narrower along the stitch and pushes it longer across. The file is drawn wider to make up.

| Fabric | Guideline (Wilcom) | Engine (`FABRICS`, per side, capped) |
|---|---|---|
| Drill, cotton, twill | 0.20 mm | 0.15 |
| Pique | | 0.25 |
| T-shirt knit | 0.35 mm | |
| Fleece | 0.40 mm | 0.35 |
| Lettering | 0.2 to 0.3 mm | as its fabric |

- Colours that meet must overlap, never just touch, or a gap opens when it is sewn. The patch lesson laps the inner
  run 0.1 mm under the border for exactly this.

Engine: a shape reaches 0.7 mm under whatever is stitched after it (`overlap`). Satin gets pull compensation.
**Difference:** a tatami fill gets none on an open edge, so a sewn fill will come out a little narrower along its
rows than drawn. Left as it is until a sew-out says how much; the preview cannot show pull.

## 6. Density

- 40 wt thread: not denser than 0.40 mm between rows. Satin about 0.40 to 0.45 mm.
- Less density on small lettering.
- Do not stack layers: stitching over stitching makes a hard lump, puckers and breaks needles. Cut the lower shape
  away under the upper one, leaving only the overlap.

Engine: twill satin 0.42 mm, fill 0.40 mm. Lower shapes are cut away under later ones except the 0.7 mm overlap.

## 7. Sequence, connectors and trims

- Big areas first, details and outlines last, working from the middle outwards.
- One thread in one stop where the layering allows it. Every extra colour change stops the machine.
- Put the end of one object next to the start of the next. Hide travel runs under stitching that comes later.
- A move under about 2 mm is not trimmed (Wilcom's blog trims above 2 mm; one trade guide says under 1.2 mm never
  needs one; under 3 mm it is rarely seen). Each trim costs the time of about 70 stitches.
- Tie in after a trim or colour change, tie off before one.
- "Most embroidery uses 5 to 6 colours": merge near-identical colours.

Engine: `order_items` and `link_blocks` order the pieces and hide travel under later, darker thread. Target is 6 trims
per 1,000 stitches or fewer; the hand-digitized reference has 2.2. Since 9 Dec 2026 a move under 1.5 mm that cannot be
hidden is one stitch, not a trim (`NO_TRIM`). Between 1.5 and 2 mm the engine still trims: a joining stitch that long
can show where it crosses another colour. Since 9 Dec 2026 a thread that has both line work and a border round the
outside of the design is threaded once for the two: its line work goes last of the line work, directly before the
border (`build_passes`). Since 9 Dec 2026 (`make_ontop.py`) no connecting run lies across a finished fill. A fill is
stitched part by part, and the thread runs from one part to the next under rows that are still to come. Parts that no
row joins to the body (a tip beyond a thin neck, a sliver of a rim) used to be stitched after it and were reached over
the finished rows: a line of thread in full view, 79 mm of it on the duck at 70 mm, one across the yellow face. Now
such parts are stitched first and the body last (`plan_sections`), and a run that would still lie on finished rows for
more than 6 mm is a trim instead (`ONTOP_MAX`, the measure `Linker` already used between objects). **Gap:** a colour
that is both solid shapes and line work is still stitched in two stops (the duck: black and orange).

## 8. Corners, curves and ends

- On the inside of a curve every other stitch is shortened so thread does not pile up.
- A column that runs out to a point is stitched to a point, not ended blunt.
- Sharp corners are capped or mitred rather than turned.
- Stitches under about 0.3 to 0.5 mm are filtered out.

Engine: `satin_along` shortens inside curves. Keylines taper to a point. Since 9 Dec 2026 a satin line that runs out
to a point follows it down to 0.5 mm (`tip_floor`: the taper must be at least 1.5 mm long and keep narrowing);
an even line still ends at the 1.1 mm minimum.
Since 9 Dec 2026, in a band (section 2): round a tight bend the stitches turn more slowly than the centre line
does (`ease_turn`: at most 0.7 of the rate at which they would pivot on the inside edge, `BAND_TURN`), so they fan
round the bend and none crosses another. It is what the lessons do by hand with a few angle lines set round the
corner (Y3, Y15). `one_way` holds an edge still where it would still double back. A blunt end (a bar) is
stitched square instead of into one of its corners (`blunt_end`).

## 9. What automatic digitizing gets wrong

The makers say it themselves: automatic output is a start, not a substitute for a digitizer. The usual faults:
closed counters, pinched letters, columns of uneven width, saw-toothed satin edges, too many trims, too many tiny
objects, outlines round everything, stacked density. `rule_check.py` looks for the ones a stitch plan can show.

**The soft edge of a picture is not a colour.** The outermost pixels of a shape are a blend of its colour and the
page's. When the design also has an ink of about that blend (a dark grey line inside a black shield on a white or
clear page; a pink beside a red), tracing reads the edge as that ink: a hairline of it all round the shape. A
digitizer never draws it. From about 70 mm the engine stitched it: on the duck badge at 90 mm 32 grey runs and
satins lay outside the black border, each with its trims, and the notches they cut put steps in the border's satin
(needle points up to 0.68 mm outside the outline; the owner saw "stitches going out of the outline border").
Since 9 Dec 2026 (`make_fringe.py`, `page_fringe`) a strip that lies along the page, has no solid pixel of its own,
is no thicker than a soft edge and whose colour is a blend of the page's and of the shape's behind it is that
shape's edge. A real border of that colour has a solid middle and stays. The strip is drawn where it always was and
only filled with the shape's colour: nothing else in the design moves (section 13 tells why that matters).
**Gap:** the same blend between two inks inside the design (a grey between a black and a white shape, a brown
between an orange beak and a black outline) is only caught where the palette test or `clean_tails` sees it.

## 10. The check

    .venv/bin/python rule_check.py <job id or folder> [...]

| Check | Rule | Section |
|---|---|---|
| Detail against size | No more than 5 % of the design in lines under 1.0 mm or gaps under 0.8 mm; names the size from which it is clean | 1 |
| Tiny pieces | No pieces under 1.5 mm2 | 1 |
| Trims on short moves | No trim on a move under 1.5 mm | 7 |
| Colour stops | Each thread once where layering allows | 7 |
| Small stitches | Under 5 % of stitches below 0.5 mm | 8 |
| Stitch direction | Long, narrow fills are stitched across | 3 |
| Line width | No line stitched more than 0.4 mm and a quarter wider than drawn (a 3 mm satin band carries 0.3 mm of pull compensation by rule) | 1 |
| Underlay | Every fill over 15 mm2 and every satin from 1.5 mm has underlay | 4 |

The app shows these with a job's other checks.

Line width, corrected on 9 Dec 2026: the drawn width of a piece was taken as twice its area over its perimeter,
which is only right for a long thin line or a closed ring. A short wide satin bar (the test badge's 26 x 6.3 mm
bar, new with the curved satin) came out as 5.1 mm and was reported as stitched too wide. An open strip is now
measured as the short side of the rectangle with its area and perimeter (`_width`). The count fell on every job
it was tried on (duck 40 mm 10 to 6, 70 mm 8 to 7, 90 mm 15 to 13, Ship 70 mm 18 to 14); what is left are lines
drawn thinner than the narrowest satin (section 11, item 2).

## 11. To settle with a sew-out or the hand digitizer

1. Pull compensation on open fill edges (section 5).
2. The narrowest satin: 1.1, 1.0 or 0.8 mm (section 1). The lessons do not agree either: 0.5 mm (Y5), at least
   1 mm and 1.5 mm to be safe (Y13, Y14), 1.5 mm (Y21).
3. Whether the realistic view should show stitches as planned (as now, like Hatch) or as sewn, pulled in.
4. The widest satin before it is split or becomes a fill: 5 to 7 mm on clothing and up to 12 mm on things that
   are not worn (Y13, Y14), 7 to 9 mm (Y21). The engine stops at 7 mm (`BAND_MAX`). Long satin stitches snag on
   clothing, so this depends on the product.
5. Outlines: each black outline straight after the colour it borders (Y2), or all outlines last (Y4, Y6, Y11).
   The engine sews line work last.
6. Pull compensation to start from: 0.17 mm (Wilcom's default) or 0.2 mm (Hatch's). The engine's is calibrated on
   the bull logo (section 5).
7. Resizing a finished design. One lesson (Y20) calls every percentage quoted for it (5 to 30 %) wrong: it
   depends on the kind of file and on how it was digitized. Here every size is digitized afresh from the artwork,
   so the question does not arise; it is the reason the app offers "Try it at ... mm" instead of scaling.

## 12. What the engine still cannot do (by rule)

1. Cutting a shape into objects. Since 9 Dec 2026 a shape that is one band is a turning satin (section 2). A shape
   that is part band and part body (the duck's head with its tufts, the bird with its wing and beak, a ribbon
   wider than 7 mm) is still one fill in one direction. A digitizer draws those as several objects, each with its
   own angle. The largest remaining difference from hand work. The same goes for a rim that is joined to a
   ground of its own thread: up to about 85 mm the duck's black rim outside the grey keyline is one fill with
   the black ground (the keyline is thin enough to be stitched on top of the fill, `fill_thin_holes`), so the
   shield's edge is the ends of the fill rows, where a digitizer lays a satin border on the fill. From there to
   about 109 mm the keyline cuts the rim off and the rim is a satin border (`is_border`); above that it is too
   wide for satin and a fill again.
2. One stop per thread when a colour is both a solid shape and line work (section 7).
3. Merging a small piece into its neighbour. Flecks thinner than the thread are left out (section 1); a piece of
   0.4 mm and more but under 1.5 mm2 is still an object of its own with a few stitches.
4. Pull compensation on the open edges of fills (section 5).
5. Painted or textured artwork (fur, shading): it comes out as loose strands. `rule_check.py` says so on the job
   ("Detail against size": the bear illustration at 50 mm is about half too fine and clean only from about 200 mm).
6. A fill edge that runs nearly along the rows shows the row ends as small steps (the apple's shoulder at 33 mm).
   Nearly all of them lie within 0.3 mm of the outline, so the numbers do not see them; a close-up does. Until
   9 Dec a strip of satin hid this on part of some shapes by accident (`make_hug.py` took the strip out, because
   it showed as a rope with two loose ends). Hand work answers it with the stitch angle and an edge finish.
7. Push. The open end of a column is not drawn shorter to allow for the stitches pushing outwards (Y19, Y23).
8. Fill angles are chosen from six fixed angles, among them 0 and 90 degrees (`FILL_ANGLES`). The lessons give
   neighbouring fills different angles on purpose and keep away from the fabric's own grain.
9. Simplifying the artwork for a small size: thickening what is under 1 mm, turning it into run stitch or
   leaving it out, as every digitizer does before drawing (section 0, step 1). The engine says what is too
   fine and from which size it is clean; it does not redraw. An owner's decision is open on this.
10. Small detail as run stitch, with the number of passes over a line giving its weight (Y16).
11. A leaf as two halves with different stitch directions, so that the line where they meet is the vein
    (Y10, Y24).
12. Fixed limits. The engine chooses by widths in millimetres (1.2, 2.6, 3, 4 and 7 mm) and by ratios held to a
    hundredth (1.3, 1.6), so one artwork is built differently from size to size, and a part that sits near a
    limit flips on a tenth of a millimetre: the duck's rim is fill, satin and fill again between 80 and 110 mm.
    A digitizer decides once per shape and keeps the decision at every size. Until the engine does, test every
    change at sizes between the jobs' sizes (section 13).
13. The garment colour. A plain coloured panel behind the design (a mock-up on a shirt colour: the Ship job of
    9 Dec, a pink square with a thin white frame) is taken for ink and stitched: 50,800 of that job's 76,300
    stitches at 175 mm are the pink square. The engine only drops the colour that lies along the border of the
    picture (`separate_colours`), and here that is the white frame. A digitizer never stitches the garment.
    For SVG artwork the engine already leaves out a full-size backing rectangle (`read_svg`); for pictures it
    has no such rule. Tried by hand on 9 Dec (jobs "Ship, pink left out", client "Jack's test": the engine's
    own reading of the artwork with the pink made clear, at the scale of the 70 and of the 175 mm job):
    6,200 stitches instead of 13,900 and 24,900 instead of 76,300, with the lettering as before. (Those test
    jobs lose a few thin white lines beside the cleared background, the rigging: a clear picture is laid on
    white, so thin white next to it counts as page. A rule inside the engine, dropping the panel's label
    after the colours are separated, would keep them.) It cannot be
    told from the picture alone whether such a panel is the garment or a patch that is meant to be stitched,
    so it would need a choice on the order form. Put to the owner the same day and refused: the engine draws
    what the picture shows and never removes a background; artwork that needs it arrives already cut out.
    This item is closed, and stitching the square is the intended result.
14. Illustrations with fine drawing (the Ship's boat: windows, railings, rigging, hull lettering). At 70 mm they
    are under 1 mm and cannot be sewn as drawn at any tracing quality; a digitizer redraws them simpler
    (item 9). `rule_check.py` says so on the job ("Detail against size"). The engine also keeps only the
    colours that fill enough flat area (`detect_palette`): the boat comes out in black, white and blue, its
    teal windows, grey shading and orange crane merged into them, at every size and with paid tracing too
    (section 14). Right for a logo, where a soft edge must not become a thread; poor for an illustration.

## 13. How a change to the engine was checked (9 Dec 2026)

The five changes above (`make_stagefix.py`, `make_hug.py`, `make_across.py`, `make_tips.py`, `make_tidy.py` in
`diag/h2h/lead/`) were run over every stored job and 21 extra cases (the duck from 30 to 100 mm, the fox, the bear,
four single logos at two sizes) before and after, and every changed case was looked at in the thread preview.
Two first versions were wrong and were caught there, not by the numbers alone: stitching "across" a piece that was
only long as a group (fox ears), and leaving flecks out without letting the fill close over them (bear).
The scripts are in `out/review-2026-12-08/rules-work/reg/` (`run_cases.py`, `compare.py`, `sheet3.py`); the
before / after pictures shown to the owner are in `out/review-2026-12-09/`. Installed 9 Dec 2026; the seven stored
jobs were run again and each stitch file is the one that was tested.

### The four later changes (9 Dec 2026, later the same day)

`make_bands.py`, `make_fringe.py`, `make_ontop.py` and `make_outer.py` (in that order on top of `make_tidy.py`)
were checked the same way: every stored job (11 by then) and 19 extra cases, before and after, and a thread
picture of every case that changed. What the pictures caught and the numbers did not:

- `make_bands.py` took four trials. The fox's ears were stitched as a bent column and lost their points (a column
  must be 3 times as long as it is wide). The tulip's small petals and the painted bear's pumpkin went wrong
  (shapes `blob_satin` already stitches, and shapes with openings, stay as they were). A satin beside the fill of
  the rest of its own area showed the join (`BAND_CUT`). Satin with some of its stitches divided looked patchy
  (`BAND_SPLIT`).
- `make_fringe.py`, first version, gave the soft-edge strips to the shape before the tracing. Every stored job
  looked right. The duck at 35 and 45 mm did not: without the strips the traced outline had other outermost
  points, the scale of the whole design moved by 0.1 %, and parts that sit near a limit were decided afresh (the
  beak fell back from satin to a flat fill, a hair tuft came out with a bare gap). The installed version traces
  exactly what was traced before and only fills the strips with the shape's colour. A script confirmed it: the
  same paths, canvas and size with the fix on and off (the duck: 278 paths, 71 of them recoloured, 1.8 % of the
  picture).
- `make_ontop.py`, first version, only trimmed: no thread on top of a fill any more, but 3 to 16 more trims on
  each duck. Stitching the small parts of a fill first removes the same runs for far fewer.
- `make_outer.py` exists because of a close-up at 50 mm, a size no job has. With its soft edge counted the
  outline round the duck's tufts measured 1.4 mm instead of 1.1 mm, failed the even-width test by a hundredth and
  became a ragged strip of fill; at 70 mm it passed by as little. Its first version kept the 3 mm limit of a
  line; the close-up of the 90 mm job then showed the rim (3.3 mm) as a flat fill with stepped row ends where the
  installed engine had a satin. With 4 mm it is a satin border. `border_scan.py` (same folder as the other
  scripts) lists the leftovers the wider limit turns into borders without stitching anything: the 90 and 100 mm
  duck, nothing else in 15 stored jobs and 19 extra cases, so every other stitch file is the tested one.

Two rules for the next change, both learned here:

1. **A change must move only what it means to move.** Before looking at stitches, compare what it should not
   touch: the traced paths, the canvas size, the stitch files of the cases it has no business with.
2. **Test between the job sizes.** The engine decides by fixed limits (1.2 mm, 3 mm, 7 mm, 1.3 times), so the
   same artwork is built differently at 35, 45 and 50 mm, and a part near a limit flips on a tenth of a
   millimetre. The duck from 30 to 100 mm is the cheapest test of that.

## 14. Paid tracing: tried on 9 Dec 2026, removed on 10 Dec 2026

*Removed from the app on 10 Dec 2026 on the owner's word: the engine works directly on the client's file, and the
team sends the highest resolution it has. The app sends nothing to any outside service. What follows is the
record of the trial; the code is kept only in `out/review-2026-12-09/engine-test-logs/probes/`.*

*Tried later the same day and taken out again: Recraft V4.1 Pro Vector through OpenRouter; see the end of this
section.*

The owner asked for it: "the vectorizer that we are using for free here is giving very false art". What it is
and what it is not:

- `app/vectorizer_ai.py` sends the customer's picture to Vectorizer.AI (https://vectorizer.ai/api/documentation)
  and gets back the same picture redrawn as clean shapes: flat colours, hard edges, about 1,600 px. The engine
  then digitizes that picture instead of the customer's file. Nothing in the engine changes; the job's checks
  still compare the stitches with the customer's own picture. The redrawn picture stays in the job folder
  (`artwork_vectorized.png`), so running a job again costs nothing. Stray clear pixels in it (a seam where two
  shapes meet, a clear line along one edge of the picture) are filled from their neighbours first
  (`close_seams`): the engine would read each as background showing through.
- It is switched per job on the order form ("Redraw the artwork with Vectorizer.AI first"), on by default when
  the account can pay. One job is 1 API credit (about 0.20 USD on the smallest plan: 50 credits for 9.99 USD a
  month). The keys are in `.env` (never in git). `VECTORIZER_AI_MODE=test` in `.env` makes the calls free and
  watermarked, for trying the connection only.
- On 9 Dec 2026 the owner's account was on the Web App plan ("Unlimited Web Images"), which has no API credits:
  the API answers 402 for real calls, and the app says so on the order form. Until an API plan is added the
  switch is off. With the Web App plan a picture can still be redrawn by hand on their website and uploaded as
  the job's artwork.
- What it helps: small or soft artwork (the 350 px duck is enlarged nearly three times before tracing, and its
  soft edge was read as a colour of its own, `make_fringe.py`), JPEG noise, colours that blend at the edges.
  On a sharp picture (the Ship, 922 px) the redrawn lettering is the same shape as the customer's.
- What it does not change: which stitch type a shape gets, the order, the trims, the size limits of thread
  (sections 1 to 8), the garment colour stitched as a fill and detail too fine for the size (section 12, items
  13 and 14). On the Ship job those two, not the tracing, are what makes the result dull.
- Measured on 9 Dec 2026 with the free test pictures (their watermark lies across them): the engine reads the
  same thread colours from the redrawn picture as from the customer's own (Ship: pink, white, black, blue; the
  duck: the same colours bar one small shade). The colours of an illustration that `detect_palette` merges away
  (the boat's teal windows, grey shading, orange crane) do not come back with paid tracing: that is the
  engine's palette step, not the tracer. Picture: `out/review-2026-12-09/12-paid-tracing-test-pictures.png`.
- Proved the same day through the app's own job runner in a scratch folder: a test-mode call, the picture kept,
  a second run without a call, and the fall-back with its warning when the account refuses (the stitch file
  then equals the job without the switch).
- Not measured yet: a stitched comparison of the same job with and without it needs API credits (the free test
  picture carries a watermark across the design).

### Recraft V4.1 Pro Vector, through OpenRouter (9 Dec 2026): tried and removed

The owner asked for it ("Add this vectorizer, I have credit on this"). What it is, from OpenRouter's own
records (https://openrouter.ai/recraft/recraft-v4.1-pro-vector, read on 9 Dec 2026): an image model that takes
a text instruction and at most one source picture and returns an SVG; 0.30 USD per picture; a failed picture is
not billed. It is not a tracer. It draws the picture again, so it can move, simplify or change things that a
tracer cannot: a letter, a shape, a colour.

- `app/recraft_vector.py` sends the customer's picture (a clear background is laid on a plain page first) with
  the instruction to redraw it unchanged in flat colours. The SVG is kept (`artwork_recraft.svg`) and painted
  as a picture with hard edges (`artwork_recraft.png`, 1,600 px; gradients become their mean colour); the
  engine digitizes that picture like any customer's picture, so the page rule and the palette rule are the
  same as always. The painter was checked against rsvg-convert on a stored vector file: the same cover, edges
  apart.
- Chosen per job on the order form ("Redraw the artwork first"); never the default. The job carries a warning
  to compare the two pictures, and "Artwork covered" still measures the stitches against the customer's own
  picture, so a redraw that moved things shows up there.
- The whole path was proved with a stand-in answer (no call, nothing spent): without a key the job runs on
  the engine's own tracing and says so; with an answer the first run pays and a second run reads the kept
  picture. What the real thing did: the next point.
- **The real thing, tried on 9 Dec 2026 with the owner's key (two pictures, 0.60 USD): it does not copy.**
  The duck (350 px, clear background) came back as another duck: a navy shield for the black one, a different
  head, beak and eyes, and a "!" that is in no picture of ours. The Ship (922 px), asked with `strength` 0.15
  under `provider.options.recraft` (OpenRouter accepted the request; its API description does not list the
  setting, so whether it was used is not known), kept its layout and its large lettering, but the word TITAN
  in the arc became "THAN" and the boat is another boat, in orange, pink, maroon and yellow. A changed word
  on a customer's logo is the worst mistake a digitizer can send out, and no check of ours reads words.
  Stitched (jobs `56d2c3c489`, `b71c25e5de`): duck at 90 mm 19,893 stitches and 40 trims (the client's
  picture: 18,805 and 74); Ship at 70 mm 15,400 stitches, 91 trims and 8 colour changes (13,891, 88 and 4).
  "Artwork covered" stayed low on both (1.2 % and 0.4 %): it measures where stitches lie, not what they
  draw, so it does not catch a redraw. The owner's verdict the same day: not good.
- **Removed from the app the same day, on the owner's word.** The order form is back to the single
  Vectorizer.AI switch. What is written above describes the trial; `recraft_vector.py` is kept only in
  `out/review-2026-12-09/engine-test-logs/probes/`, the two test jobs in `out/review-2026-12-09/recraft-test/jobs/`.
  The rule that comes out of it: a service that draws the artwork again is not a vectorizer. Since 10 Dec 2026
  nothing stands between the customer's artwork and the stitches, not even the engine's own tracing step
  (section 15); a better file from the customer is the only remedy for poor artwork.

## 15. A picture is read from its own pixels: no tracing step (10 Dec 2026)

The owner, 10 Dec 2026: "before adding the paid vectorizer, we used to have an inbuilt vectorizer as well of
the app. I want that to remove as well." Everything below is simulated; nothing has been sewn.

**Before.** Picture, colours separated, every edge fitted with curves by vtracer, written as an SVG (the
"Vector master"), that SVG drawn again on the working grid (16 pixels per mm), stitches.
**Now** (`make_direct.py`, engine `engines/direct`). Picture, colours separated, laid on the working grid as
it is (`read_picture`: `flat_layers`, `lay_layers`), stitches. Nothing is fitted or redrawn. There is no
`design_vector.svg`, no "Vector master" in the app and no vtracer in `requirements.txt`. A vector file the
client sends (SVG) is still read as it is.

**What was kept from the old step, and why.** The engine decides by fixed widths: a long line under 0.5 mm is
not stitched, a line under 0.25 mm on a ground is left out, an even ring is a border, and so on (sections 1
and 2). Those limits were set on shapes as the old step drew them, and it drew them a little bolder than the
picture. Read the picture without that and the decisions at the limits flip:

- The first version gave each grid pixel the colour that had the most of it. Unbiased, and it lost the letter
  N of a 30 mm "MANSAB", an arch round an emblem, the blue outline round "N UP" on the Ship at 58 mm, and 90
  of the bear's 111 elements. Cause: drawing a traced outline (`cv2.fillPoly`) covers every pixel the edge
  touches, so every shape had always been about half a grid pixel (0.03 mm) bolder per side. Kept: a layer
  paints every grid pixel it reaches into.
- The second thing shows only when a picture is enlarged (more than one grid pixel to a picture pixel). The
  outline ran through the outer corners of a slanted edge's pixel staircase, and round an opening the same
  way. Measured on test shapes against a plain reading (`out/review-2026-12-10/direct/dbg/tracer_bias.py`,
  source pixels per side): slanted straight edges 0.3 to 0.5 further out and their openings 0.2 to 0.5
  larger; level and upright edges not moved at all; round shapes 0.1 to 0.3 further in, their openings up to
  0.2 larger. On the Ship at 175 mm a rigging line one pixel wide was 0.58 mm that way and 0.44 mm as drawn:
  under the 0.5 mm limit, so the line was not stitched. Kept, for enlarged pictures only: each layer is laid
  as filled shapes one inside the other, outer edges `SOURCE_BOLD` (0.4 source pixels) further out and
  openings that much larger. A thin line is bolder on both sides; a ring keeps its width.
- One number for every angle is a compromise. Level, upright and round edges of an enlarged picture are up
  to half a source pixel bolder than they were (0.1 mm on a 950 pixel picture at 175 mm). A single boldness
  for edges and openings alike was tried first and rejected: at 0.25 the rigging line was lost, at 0.4 the
  openings closed and the Ship at 220 mm broke into 180 elements instead of 100.
- The lesson, for the next change: how a shape is read is part of the engine. A change to the reading of
  0.03 mm moves decisions; measure the old reading on test shapes before replacing it.

**What it costs.** Fitted curves hid the pixels of a small picture. Without them a small picture at a large
size shows its pixels a little: one pixel of a 1,000 pixel picture at 200 mm is 0.2 mm (the picture is
blurred by half a pixel first, so a staircase comes out as a slope, not as steps). A sharp picture of 2,000
pixels or more has finer pixels than the working grid at any size up to 125 mm and loses nothing; the order
form asks for that. The extra boldness starts at the size where one picture pixel is one grid pixel (a
1,000 pixel design at 62.5 mm), so a job just above that size is read 0.025 mm bolder per side than one just
below it.

**The 15 stored cases, old engine to new** (stitches, trims, outline accuracy in %; the app's own re-run gave
the same stitch files as the test, file for file):

| Job | Size | Stitches | Trims | Outline accuracy |
|---|---|---|---|---|
| fox `0617aec2dd` | 30 mm | 2,093 to 2,113 | 9 to 9 | 99.9 to 99.3 |
| duck `24885d6ed5` | 40 mm | 5,513 to 5,660 | 29 to 29 | 97.5 to 96.6 |
| duck `0789189e0c` | 70 mm | 13,152 to 13,059 | 56 to 49 | 97.6 to 98.4 |
| duck `0bb5628b60` | 90 mm | 18,805 to 18,800 | 74 to 84 | 96.9 to 98.0 |
| four logos `1b7fd81fb0` | 40 mm | 1,893 to 1,879 | 15 to 13 | 80.2 to 81.3 |
| four logos `349ab2631c` | 100 mm | 7,451 to 7,579 | 18 to 16 | 97.3 to 96.7 |
| `38dcae7373` | 30 mm | 1,010 to 1,009 | 12 to 12 | 86.5 to 87.3 |
| MANSAB `d098a25715` | 30 mm | 413 to 429 | 10 to 11 | 97.3 to 95.4 |
| badge `f7fbffd3a1` | 60 mm | 4,869 to 4,850 | 6 to 5 | 99.96 to 99.86 |
| bear `e78d028039` | 50 mm | 6,567 to 6,351 | 104 to 99 | 74.2 to 74.6 |
| Ship `7df81b4ef6` | 70 mm | 13,891 to 13,553 | 88 to 73 | 82.4 to 82.5 |
| Ship `57d69d322e` | 175 mm | 75,850 to 76,649 | 148 to 167 | 94.9 to 95.1 |
| Ship, pink left out `4a1c8a5a46` | 58 mm | 6,210 to 5,043 | 61 to 70 | 89.8 to 86.1 |
| Ship, pink left out `5c7076e4e3` | 145 mm | 24,858 to 25,612 | 119 to 118 | 94.5 to 94.9 |
| Ship, pink left out `816d3e24b9` | 220 mm | 43,036 to 43,857 | 140 to 136 | 97.3 to 97.6 |

By eye (pictures `out/review-2026-12-10/01` to `06`, each at the job's own size): the ducks, the logos, the
badge and the Ship at 175 and 220 mm look the same; on the Ship at 220 mm the small lettering on the hull
reads better. Not the same:

- Ship, pink left out, 58 mm: the blue under the lettering used to be stitched as a fill under every word
  and is now an outline run round some letters and missing round "UP". The blue outline is 0.3 mm wide at
  that size, under what the engine stitches as a line; the old step's uneven edge made the engine take it
  for a ground. Too small a size for this artwork either way (checklist: detail against size).
- Bear, 50 mm (painted artwork, section 12): about the same number of pieces, built differently in places;
  the hat on the left was one curved satin and is now a rougher fill.
- Ship, 175 mm: 19 more trims; duck, 90 mm: 10 more. Small pieces of blended colour between two inks are a
  little bolder and more of them are stitched. A rule that such a blend is not a thread colour would remove
  them (seen when testing: without any boldness the duck at 70 mm fell from 56 trims to 31); not built.

Test material: `out/review-2026-12-10/direct/` (`run_jobs.py`, `runs/`, `pairs/`, the earlier versions'
runs, `dbg/`); every stored job as the old engine left it: `jobs-before/` there.
