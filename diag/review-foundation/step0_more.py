"""Reviewer: is refactor_only.py behaviour-neutral BEYOND the four benchmark cases?
Runs engines/baseline and engines/p1-foundation/refactor_only.py on option paths the benchmark does
not use (text re-set, thread colours, bold, no base fill, SVG input, other fabrics and sizes, fuzz
cards) and compares <out>_stitches.json and .dst byte for byte, and the worksheet as parsed JSON."""
import hashlib, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from rev_common import ROOT, HERE, load_engine

base = load_engine(ROOT / "engines/baseline", "s0_base")
ref = load_engine(ROOT / "engines/p1-foundation/refactor_only.py", "s0_ref")
S = ROOT / "samples"
RUNS = [("frog_text_threads", S / "frog_input.webp", dict(height_mm=72.1, machine="Brother PE800", placement="patch", text="GO FROGS",
                                                          thread_colours=["#000000", "#ffffff", "#7ac943", "#ff7bac", "#662d91", "#c1272d"])),
        ("bull_bold_nobase_threads", S / "bull_input.png", dict(width_mm=67.0, placement="left-chest", thread_colours=["#cc0000", "#000000", "#ffffff"], bold=0.3, base_fill=False)),
        ("bull_svg_towel_90", ROOT / "bench_ref/bull_vector.svg", dict(width_mm=90.0, placement="towel")),
        ("bull_40_sleeve", S / "bull_input.png", dict(height_mm=40, placement="sleeve")),
        ("frog_50", S / "frog_input.webp", dict(height_mm=50, machine="Brother PE800", placement="patch")),
        ("saints_text_70_pique", S / "saints_input.png", dict(width_mm=70, height_mm=70, machine="Tajima", placement="left-chest", fabric="pique", bold=0.05, text="STORY BOOK SAINTS")),
        ("saints_100_towel", S / "saints_input.png", dict(width_mm=100, height_mm=100, fabric="towel"))]
RUNS += [("fuzz_%02d" % i, HERE / "guard" / ("fuzz_%02d.svg" % i), dict(fabric="cap", bold=0.1)) for i in range(0, 40, 4)]
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()[:12]
bad = 0
for name, image, kw in RUNS:
    oa, ob = HERE / "step0" / "base" / name, HERE / "step0" / "ref" / name
    sa, sb = base.digitize(str(image), str(oa), **kw), ref.digitize(str(image), str(ob), **kw)
    same_plan = sha(str(oa) + "_stitches.json") == sha(str(ob) + "_stitches.json")
    same_dst = sha(str(oa) + ".dst") == sha(str(ob) + ".dst")
    same_sheet = sa == sb
    bad += not (same_plan and same_dst and same_sheet)
    print("%-28s plan %s  dst %s  worksheet %s   (%d stitches, %d trims)" % (name, "IDENT" if same_plan else "DIFF", "IDENT" if same_dst else "DIFF",
                                                                           "IDENT" if same_sheet else "DIFF", sa["stitches"], sa["trims"]))
print("=> %s" % ("ALL IDENTICAL" if not bad else "%d RUNS DIFFER" % bad))
