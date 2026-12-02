"""Step 1 acceptance: a block that clean_block shrinks to one point must never reach build_pattern.

    python diag/p1/test_crash_guard.py [engine_folder ...]     (default: baseline and p1-foundation)

Two checks per engine, both in-process (the engine file is not changed):
  A. build_pattern() called directly with a one-point block (the web app calls it when it
     re-exports a stored stitch plan).
  B. a full digitize() of the bull in which link_blocks is wrapped so that every pass gets one
     extra degenerate block (3 points inside 0.1 mm -> clean_block returns a single point) and the
     FIRST pass consists of that block only. Expected: no exception, no block under 2 points in
     <out>_stitches.json, and the emptied pass is dropped (one colour change fewer)."""
import importlib.util, json, sys, tempfile, traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load(folder):
    spec = importlib.util.spec_from_file_location("eng_" + Path(folder).name.replace("-", "_"), Path(folder) / "digitize.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def check(folder):
    eng = load(folder)
    res = {}
    try:
        eng.build_pattern([((0, 0, 0), "black", [[(1.0, 1.0)], [(0.0, 0.0), (2.0, 0.0), (4.0, 0.0)]])], (0.0, 0.0))
        res["A build_pattern with a one-point block"] = "ok"
    except Exception as e:
        res["A build_pattern with a one-point block"] = "CRASH %s: %s" % (type(e).__name__, e)
    orig, calls = eng.link_blocks, [0]

    def wrapped(blocks, own, cover):
        out = orig(blocks, own, cover)
        p = out[0][0] if out else (10.0, 10.0)
        bad = [(p[0], p[1]), (p[0] + 0.10, p[1]), (p[0] + 0.02, p[1])]
        assert len(eng.clean_block(bad)) == 1
        calls[0] += 1
        return [bad] if calls[0] == 1 else out + [bad]

    eng.link_blocks = wrapped
    with tempfile.TemporaryDirectory() as tmp:
        try:
            sheet = eng.digitize(str(ROOT / "samples/bull_input.png"), str(Path(tmp) / "bull"), width_mm=67,
                                 machine="Tajima", placement="left-chest")
            plan = json.loads((Path(tmp) / "bull_stitches.json").read_text())
            short = sum(1 for c in plan["colours"] for b in c["blocks"] if len(b) < 2)
            res["B digitize with degenerate blocks"] = ("ok: passes called %d, passes written %d, colour changes %d, "
                                                        "blocks under 2 points in the plan %d"
                                                        % (calls[0], len(plan["colours"]), sheet["colour_changes"], short))
        except Exception as e:
            res["B digitize with degenerate blocks"] = "CRASH %s: %s (%s)" % (
                type(e).__name__, e, traceback.format_exc().strip().splitlines()[-2].strip())
    return res


if __name__ == "__main__":
    for f in (sys.argv[1:] or ["engines/baseline", "engines/p1-foundation"]):
        print(f)
        for k, v in check(ROOT / f).items():
            print("   %-40s %s" % (k, v))
