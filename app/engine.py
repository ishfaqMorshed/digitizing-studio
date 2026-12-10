"""Job engine for the web app: runs the pipeline for one order and prepares everything the
review screen shows (stitches for the player, checks, exports, worksheet)."""
import io
import json
import re
import time
import traceback
import zipfile
from pathlib import Path

import pyembroidery as pe
import numpy as np
from PIL import Image, ImageDraw, ImageFont

import digitize as d
import rule_check

# the nine machine formats the stitch library can write today
FORMATS = [
    ("dst", "Tajima and most commercial machines"),
    ("pes", "Brother, Babylock"),
    ("pec", "Brother, Babylock (older)"),
    ("jef", "Janome, Elna"),
    ("exp", "Melco, BERNINA"),
    ("vp3", "Husqvarna Viking, Pfaff"),
    ("xxx", "Singer"),
    ("u01", "Barudan"),
    ("tbf", "Tajima, with colour data"),
]
FORMAT_IDS = [f for f, _ in FORMATS]
# What each format keeps of the thread colours (checked 9 Dec 2026 by writing a job and reading every file back).
# "exact": each thread's own colour. "chart": the nearest colour of the maker's fixed thread chart. "none": the file
# holds stitches and colour stops only, so Hatch and every other program show their own default colours for it;
# that is the format, not a fault in the file (Wilcom: "Colors in machine files").
FORMAT_COLOURS = dict(dst="none", exp="none", u01="none", pes="exact", vp3="exact", xxx="exact", tbf="exact",
                      pec="chart", jef="chart")
# PES version 6 stores every thread's own colour and name. Version 1, the library's default, stores only an index
# into Brother's chart: the duck's navy came back black and its yellow came back orange.
WRITE_SETTINGS = {"pes": {"version": 6}}
STATUSES = ["Processing", "Needs review", "Approved", "Delivered", "Failed"]
PLACEMENTS = ["left-chest", "cap-front", "back", "sleeve", "patch", "towel"]


def read_json(path, default=None):
    path = Path(path)
    return json.loads(path.read_text()) if path.exists() else default


def write_json(path, obj):
    tmp = Path(str(path) + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, default=float))
    tmp.replace(path)


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", (name or "design").lower()).strip("-") or "design"


def pattern_for(job_dir):
    """Rebuild the stitch pattern of a finished job from its stored stitch plan."""
    data = read_json(Path(job_dir) / "design_stitches.json")
    seq = [(tuple(c["rgb"]), c["name"], [[tuple(p) for p in b] for b in c["blocks"]]) for c in data["colours"]]
    return d.build_pattern(seq, tuple(data["centre"])), seq


def process_data(st, el):
    """Stitch plan with the design-making process: every block's points tagged with the element they belong to and
    what they are for (outline run, underlay, top, travel), and each element's exact outline and accuracy. Coordinates
    are in the machine file's frame (mm from the design centre), like player_data."""
    cx, cy = st["centre"]
    colours, xs, ys = [], [], []
    for c, tags in zip(st["colours"], el["tags"]):
        segs = []
        for b in c["blocks"]:
            flat = []
            for x, y in b:
                flat += [round(x - cx, 2), round(y - cy, 2)]
                xs.append(x - cx)
                ys.append(y - cy)
            segs.append(flat)
        colours.append({"hex": "#%02x%02x%02x" % tuple(c["rgb"]), "name": c["name"], "segments": segs, "tags": tags})
    shift = lambda pts: [[round(x - cx, 3), round(y - cy, 3)] for x, y in pts]
    elements = [dict(e, outline=[shift(r) for r in e["outline"]], misses=[shift(r) for r in e["misses"]]) for e in el["elements"]]
    return {"colours": colours, "elements": elements, "stages": el.get("stages"),
            "bounds": [min(xs), min(ys), max(xs), max(ys)] if xs else [0, 0, 1, 1]}


def player_data(job_dir):
    """Stitches as the machine will sew them, colour by colour, for the canvas and stitch player. When the engine
    recorded the design-making process, the stitch plan comes with it (elements, outlines, stages)."""
    st, el = read_json(Path(job_dir) / "design_stitches.json"), read_json(Path(job_dir) / "design_elements.json")
    if st and el and len(el.get("tags", [])) == len(st.get("colours", [])):
        return process_data(st, el)
    pat, seq = pattern_for(job_dir)
    colours = [{"hex": "#%02x%02x%02x" % rgb, "name": name, "segments": []} for rgb, name, _ in seq]
    ci, seg = 0, []
    for x, y, c in pat.stitches:
        c &= pe.COMMAND_MASK
        if c == pe.STITCH:
            seg.extend((round(x / 10, 2), round(y / 10, 2)))
            continue
        if len(seg) >= 4:
            colours[ci]["segments"].append(seg)
        seg = []
        if c == pe.COLOR_CHANGE:
            ci = min(ci + 1, len(colours) - 1)
    if len(seg) >= 4:
        colours[ci]["segments"].append(seg)
    b = pat.bounds()
    return {"colours": colours, "bounds": [b[0] / 10, b[1] / 10, b[2] / 10, b[3] / 10]}


TRIMS_PER_1000 = 6.0     # trims per 1,000 stitches: the hand-digitized reference has 2.2, good automatic jobs 2.4 to 4.1
BARE_MAX_PCT = 1.5       # share of the customer's artwork that may be left without any stitch (good jobs: 0 to 0.6 %)


def artwork_bare(job_dir, order):
    """Share (in %) of the customer's ORIGINAL artwork that ends up without any stitch. The edge-match
    check compares the stitches with the pipeline's own simplified drawing, so it cannot see what the
    simplification threw away; this one looks at the uploaded image itself. None when it cannot be
    measured (vector artwork, or the picture cannot be laid over the stitches)."""
    try:
        art = Path(job_dir) / order["artwork"]
        if art.suffix.lower() == ".svg":
            return None
        import paint_bench as pb
        cut = None
        if d.TEXTURED[0]:                            # a photo or mock-up: the border-colour test below would count cloth
            rgb, alpha = d.load_image(str(art))      # texture as artwork, so the design is the engine's own cut-out
            lab, _ = d.separate_colours(rgb, alpha)
            cut = Path(job_dir) / "design_cutout.tmp.png"
            Image.fromarray(np.dstack([rgb, np.where(lab != d.BG, 255, 0).astype(np.uint8)])).save(cut)
            art = cut
        case = dict(name="design", image=str(art.resolve()), frozen=False,
                    args=dict(width_mm=order.get("width_mm") or None, height_mm=order.get("height_mm") or None))
        try:
            _, design = pb.target(case)
        finally:
            if cut is not None:
                cut.unlink(missing_ok=True)
        seq = [c for c in read_json(Path(job_dir) / "design_stitches.json")["colours"] if c["blocks"]]
        shift, _ = pb.register(design, seq)
        cover = pb.paint(design.shape, seq, shift) >= 0
        return 100.0 * float((design & ~cover).sum()) / max(1.0, float(design.sum()))
    except Exception:
        traceback.print_exc()
        return None


def outline_check(acc):
    """Every element's stitched edge against its exact outline (read from the artwork). The goal is 100 %: the check
    passes only when every element's outline is within the tolerance all the way round."""
    if not acc or not acc.get("elements_judged"):
        return None
    below = acc["elements_judged"] - acc["elements_at_100"]
    return dict(name="Outline accuracy",
                value="%.1f%% of all outlines within %.1f mm; %d of %d elements at 100%%" % (
                    acc["accurate_pct"], acc["tolerance_mm"], acc["elements_at_100"], acc["elements_judged"]),
                target="every element at 100% (see the Elements list)", ok=bool(below == 0))


def checks(sheet, pat, bare=None):
    """Automatic checks against the quality bar in the PRD. ok = True / False / None (information only)."""
    steps = []
    prev = None
    for x, y, c in pat.stitches:
        if c & pe.COMMAND_MASK == pe.STITCH:
            if prev is not None:
                steps.append(((x - prev[0]) ** 2 + (y - prev[1]) ** 2) ** 0.5 / 10)
            prev = (x, y)
        else:
            prev = None
    n = max(len(steps), 1)
    short = 100.0 * sum(1 for v in steps if v < 0.3) / n
    longest = max(steps) if steps else 0.0
    m = sheet.get("edge_match", {})
    within = m.get("match_within_tolerance_pct")
    out = [
        dict(name="Edge match", value="%.2f%% within %.1f mm of the artwork" % (within, m.get("tolerance_mm", 0.3)),
             target="99.5% or more", ok=bool(within >= 99.5)) if within is not None else None,
        outline_check(sheet.get("outline_accuracy")),
        dict(name="Longest stitch", value="%.1f mm" % longest, target="8 mm or less", ok=bool(longest <= 8.0)),
        dict(name="Very short stitches", value="%.2f%% under 0.3 mm" % short, target="under 0.5%", ok=bool(short < 0.5)),
        dict(name="Artwork covered", value="%.1f%% of the artwork has no stitches" % bare,
             target="under %.1f%%" % BARE_MAX_PCT, ok=bool(bare < BARE_MAX_PCT)) if bare is not None else None,
        dict(name="Trims", value="%s (%.1f per 1,000 stitches)" % (sheet.get("trims"), 1000.0 * (sheet.get("trims") or 0) / max(1, sheet.get("stitches") or 1)),
             target="%g per 1,000 stitches or fewer" % TRIMS_PER_1000,
             ok=bool(1000.0 * (sheet.get("trims") or 0) / max(1, sheet.get("stitches") or 1) <= TRIMS_PER_1000)),
        dict(name="Thread colours", value="%d threads, %d colour changes" % (len({c["hex"] for c in sheet.get("colours", [])}), sheet.get("colour_changes", 0)),
             target="needle count not checked yet", ok=None),
        dict(name="Hoop fit", value="%.1f x %.1f mm" % (sheet.get("width_mm", 0), sheet.get("height_mm", 0)),
             target="hoop profiles arrive in Release 2", ok=None),
    ]
    return [c for c in out if c]


def digitizer_checks(job_dir):
    """The digitizer's checklist (rule_check.py; the rules are in DIGITIZING_RULES.md): what a hand digitizer would
    not accept in this stitch plan. Each finding names its first few pieces, so it can be looked up in the Elements
    list. A job never fails to finish because of this list."""
    try:
        out = []
        for c in rule_check.findings(job_dir):
            value = c["value"]
            if c["ok"] is False and c.get("detail"):
                value += ": " + "; ".join(c["detail"][:3]) + (" ..." if len(c["detail"]) > 3 else "")
            out.append(dict(name=c["name"], value=value, target=c["target"], ok=c["ok"]))
            if c.get("size"):                        # "Detail against size": the numbers behind the app's size note
                out[-1]["size"] = c["size"]
        return out
    except Exception:
        traceback.print_exc()
        return []


def run_job(job_dir):
    """Run the pipeline for the order stored in job_dir. Always leaves job.json in a final state."""
    job_dir = Path(job_dir)
    job, order = read_json(job_dir / "job.json"), read_json(job_dir / "order.json")
    job.update(status="Processing", error=None)
    write_json(job_dir / "job.json", job)
    t0 = time.time()
    try:
        art = job_dir / order["artwork"]             # the customer's own file, as it was uploaded
        sheet = d.digitize(str(art), str(job_dir / "design"),
                           width_mm=order.get("width_mm") or None, height_mm=order.get("height_mm") or None,
                           machine=order.get("machine") or None, software=order.get("software") or None,
                           fabric=order.get("fabric") or None, placement=order.get("placement") or None,
                           thread_colours=order.get("thread_colours") or None, text=order.get("text") or None,
                           bold=float(order.get("bold") or 0), base_fill=bool(order.get("base_fill", True)))
        pat, _ = pattern_for(job_dir)
        seconds = round(time.time() - t0, 1)         # the pipeline's own time, before the checks
        result = dict(sheet=sheet, checks=checks(sheet, pat, artwork_bare(job_dir, order)) + digitizer_checks(job_dir),
                      seconds=seconds, format=d.machine_format(order.get("machine")))
        write_json(job_dir / "result.json", result)
        im = Image.open(job_dir / "design_preview.png").convert("RGB")
        im.thumbnail((320, 320))
        im.save(job_dir / "design_thumb.png")
        job.update(status="Needs review", stitches=sheet["stitches"], width_mm=sheet["width_mm"],
                   height_mm=sheet["height_mm"], colours=len({c["hex"] for c in sheet["colours"]}), trims=sheet["trims"])
    except SystemExit as e:                      # the pipeline's own message for bad input
        job.update(status="Failed", error=str(e))
    except Exception as e:
        traceback.print_exc()
        job.update(status="Failed", error="%s: %s" % (type(e).__name__, e))
    job["updated"] = time.strftime("%Y-%m-%d %H:%M")
    write_json(job_dir / "job.json", job)
    return job


def worksheet_pdf(job_dir):
    """One-page production worksheet as PDF."""
    job_dir = Path(job_dir)
    job, order, result = (read_json(job_dir / n) for n in ("job.json", "order.json", "result.json"))
    sheet = result["sheet"]
    W, H, M = 1240, 1754, 80                       # A4 at 150 dpi
    page = Image.new("RGB", (W, H), "white")
    dr = ImageDraw.Draw(page)
    f = lambda size: ImageFont.load_default(size=size)
    ink, quiet, rule = (25, 25, 25), (110, 110, 110), (205, 205, 205)
    dr.text((M, M), job["name"], fill=ink, font=f(44))
    dr.text((M, M + 58), "Production worksheet   |   %s   |   job %s" % (job.get("client") or "no client", job["id"]),
            fill=quiet, font=f(22))
    dr.line((M, M + 100, W - M, M + 100), fill=rule, width=2)
    pv = Image.open(job_dir / "design_preview.png").convert("RGB")
    pv.thumbnail((W - 2 * M, 760))
    page.paste(pv, ((W - pv.width) // 2, M + 124))
    y = M + 124 + pv.height + 36
    facts = [("Size", "%.1f x %.1f mm  (%.2f x %.2f in)" % (sheet["width_mm"], sheet["height_mm"],
                                                           sheet["width_mm"] / 25.4, sheet["height_mm"] / 25.4)),
             ("Stitches", format(sheet["stitches"], ",")), ("Colour changes", str(sheet["colour_changes"])),
             ("Trims", str(sheet["trims"])), ("Fabric", str(sheet.get("fabric") or "-")),
             ("Placement", str(order.get("placement") or "-")), ("Machine", str(order.get("machine") or "-")),
             ("Machine format", result["format"].upper())]
    col = (W - 2 * M) // 2
    for i, (k, v) in enumerate(facts):
        x, yy = M + (i % 2) * col, y + (i // 2) * 40
        dr.text((x, yy), k, fill=quiet, font=f(22))
        dr.text((x + 210, yy), v, fill=ink, font=f(22))
    y += 40 * ((len(facts) + 1) // 2) + 24
    dr.line((M, y, W - M, y), fill=rule, width=2)
    y += 20
    dr.text((M, y), "Colour sequence", fill=ink, font=f(28))
    y += 48
    for c in sheet["colours"]:
        rgb = tuple(int(c["hex"][i:i + 2], 16) for i in (1, 3, 5))
        dr.rectangle((M, y, M + 56, y + 30), fill=rgb, outline=(120, 120, 120))
        dr.text((M + 76, y + 2), "%d.  %s" % (c["order"], c["name"]), fill=ink, font=f(22))
        dr.text((M + 420, y + 2), c["hex"], fill=quiet, font=f(22))
        dr.text((M + 620, y + 2), "%s stitches" % format(c["stitches"], ","), fill=ink, font=f(22))
        y += 42
    notes = list(sheet.get("notes", [])) + list(sheet.get("warnings", []))
    if notes and y < H - 200:
        y += 16
        dr.line((M, y, W - M, y), fill=rule, width=2)
        y += 20
        dr.text((M, y), "Notes", fill=ink, font=f(28))
        y += 46
        for n in notes:
            words, line = n.split(), ""
            for w in words + [None]:
                if w is None or dr.textlength(line + " " + w, font=f(20)) > W - 2 * M:
                    dr.text((M, y), line.strip(), fill=ink, font=f(20))
                    y += 30
                    line = ""
                if w:
                    line += " " + w
            y += 8
    out = job_dir / "worksheet.pdf"
    page.save(out, "PDF", resolution=150.0)
    return out


def export_zip(job_dir, formats):
    """Machine files in the chosen formats, plus worksheet and preview, as one zip."""
    job_dir = Path(job_dir)
    job = read_json(job_dir / "job.json")
    name = slug(job["name"])
    pat, _ = pattern_for(job_dir)
    exp = job_dir / "exports"
    exp.mkdir(exist_ok=True)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for fmt in formats:
            if fmt not in FORMAT_IDS:
                continue
            path = exp / ("%s.%s" % (name, fmt))
            pe.write(pat, str(path), WRITE_SETTINGS.get(fmt))
            z.write(path, path.name)
        z.write(worksheet_pdf(job_dir), name + "_worksheet.pdf")
        if (job_dir / "design_preview.png").exists():
            z.write(job_dir / "design_preview.png", name + "_preview.png")
    return buf.getvalue(), name + ".zip"
