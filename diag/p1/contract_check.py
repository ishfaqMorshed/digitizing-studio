"""Contract and option-path smoke test.   python diag/p1/contract_check.py [engine folder]

Compares the engine with engines/baseline: digitize() signature, module names the web app uses,
keys of the returned worksheet and of <out>_stitches.json, the files written, and the round trip the
app does (stored plan -> build_pattern -> same stitch count as the DST the engine wrote). Then runs
the option paths the web app can send: text, thread colours, bold, no base fill, every fabric, an
SVG input, a Brother machine (second file format)."""
import inspect, json, os, sys, tempfile, time
from pathlib import Path
import pyembroidery as pe
sys.path.insert(0, str(Path(__file__).parent))
from tagger import load, ROOT

base = load(ROOT / "engines/baseline")
eng = load(ROOT / (sys.argv[1] if len(sys.argv) > 1 else "engines/p1-foundation"))
ok = True
def check(name, cond, detail=""):
    global ok
    ok &= bool(cond)
    print("   %-4s %s %s" % ("ok" if cond else "FAIL", name, detail))

print("contract")
check("digitize signature", inspect.signature(eng.digitize) == inspect.signature(base.digitize), str(inspect.signature(eng.digitize)))
check("build_pattern signature", inspect.signature(eng.build_pattern) == inspect.signature(base.build_pattern))
for n in ("FABRICS", "PLACEMENT_FABRIC", "MACHINE_FORMATS", "machine_format", "build_pattern", "PPM", "BG"):
    check("module name %s" % n, hasattr(eng, n))
check("PPM, BG, PLACEMENT_FABRIC, MACHINE_FORMATS unchanged", (eng.PPM, eng.BG, eng.PLACEMENT_FABRIC, eng.MACHINE_FORMATS) == (base.PPM, base.BG, base.PLACEMENT_FABRIC, base.MACHINE_FORMATS))
check("FABRICS: same fabrics and keys", {k: sorted(v) for k, v in eng.FABRICS.items()} == {k: sorted(v) for k, v in base.FABRICS.items()},
      "pull caps %s" % {k: v["pull"] for k, v in eng.FABRICS.items()})
check("no environment switches", "environ" not in (ROOT / (sys.argv[1] if len(sys.argv) > 1 else "engines/p1-foundation") / "digitize.py").read_text())

def run(e, tmp, tag, image, **kw):
    out = Path(tmp) / tag / "design"
    t0 = time.time()
    sheet = e.digitize(str(image), str(out), **kw)
    return sheet, out, time.time() - t0

bull = ROOT / "samples/bull_input.png"
with tempfile.TemporaryDirectory() as tmp:
    sb, ob, _ = run(base, tmp, "base", bull, width_mm=67, machine="Brother PE800", placement="left-chest")
    se, oe, _ = run(eng, tmp, "eng", bull, width_mm=67, machine="Brother PE800", placement="left-chest")
    check("worksheet keys", sorted(se) == sorted(sb), "")
    check("worksheet colour entries", all(sorted(c) == sorted(sb["colours"][0]) for c in se["colours"]))
    check("edge_match keys", sorted(se["edge_match"]) == sorted(sb["edge_match"]))
    fb, fe = sorted(p.name for p in ob.parent.iterdir()), sorted(p.name for p in oe.parent.iterdir())
    check("files written", fb == fe, str(fe))
    pb, pl = json.loads((str(ob) + "_stitches.json" and Path(str(ob) + "_stitches.json")).read_text()), json.loads(Path(str(oe) + "_stitches.json").read_text())
    check("stitches.json keys", sorted(pl) == sorted(pb) == ["centre", "colours"] and all(sorted(c) == ["blocks", "name", "rgb"] for c in pl["colours"]))
    seq = [(tuple(c["rgb"]), c["name"], [[tuple(p) for p in b] for b in c["blocks"]]) for c in pl["colours"]]
    pat = eng.build_pattern(seq, tuple(pl["centre"]))
    n = lambda p: [s[2] & pe.COMMAND_MASK for s in p.stitches].count(pe.STITCH)
    check("app round trip: plan -> build_pattern == DST written", n(pat) == n(pe.read(str(oe) + ".dst")) == se["stitches"], "%d stitches" % n(pat))
    check("worksheet note says the pull values are provisional", any("PROVISIONAL" in x for x in se["notes"]), str(se["notes"]))

    print("option paths (bull unless stated)")
    paths = [("text given, no tiny lettering", bull, dict(width_mm=67, placement="left-chest", text="BULLS")),
             ("thread colours", bull, dict(width_mm=67, placement="left-chest", thread_colours=["#cc0000", "#000000", "#ffffff"])),
             ("bold 0.3", bull, dict(width_mm=67, placement="left-chest", bold=0.3)),
             ("no base fill", bull, dict(width_mm=67, placement="left-chest", base_fill=False)),
             ("height only, 40 mm", bull, dict(height_mm=40, placement="sleeve")),
             ("SVG input (bench_ref bull vector)", ROOT / "bench_ref/bull_vector.svg", dict(width_mm=67, placement="left-chest")),
             ("frog with text re-set", ROOT / "samples/frog_input.webp", dict(height_mm=72.1, placement="patch", text="GO FROGS")),
             ("saints as the web order sends it", ROOT / "samples/saints_input.png",
              dict(width_mm=88, height_mm=88, machine="Tajima", placement="left-chest", fabric="fleece", bold=0.05, text="STORY BOOK SAINTS"))]
    paths += [("fabric %s" % f, bull, dict(width_mm=67, fabric=f)) for f in sorted(eng.FABRICS)]
    for i, (name, image, kw) in enumerate(paths):
        try:
            s, o, sec = run(eng, tmp, "p%d" % i, image, **kw)
            plan = json.loads(Path(str(o) + "_stitches.json").read_text())
            L = [((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5 for c in plan["colours"] for blk in c["blocks"] for a, b in zip(blk, blk[1:])]
            check(name, max(L) <= 6.81 and all(len(b) > 1 for c in plan["colours"] for b in c["blocks"]),
                  "%5d stitches, %2d trims, %d colour changes, longest stitch %.2f mm, within-0.3 %.2f, %.1f s"
                  % (s["stitches"], s["trims"], s["colour_changes"], max(L), s["edge_match"]["match_within_tolerance_pct"], sec))
        except BaseException as e:
            check(name, False, "%s: %s" % (type(e).__name__, e))
print("=> %s" % ("ALL OK" if ok else "SOMETHING FAILED"))
