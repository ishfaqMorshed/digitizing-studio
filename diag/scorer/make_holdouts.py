#!/usr/bin/env python3
"""Build the hold-out set: frozen input copies, frozen reference vectors, bench_ref/cases_holdout.json.

    python diag/scorer/make_holdouts.py          (run once; re-running reproduces the same files)

Everything is produced with the FROZEN reference engine (bench_ref/digitize.py), never an engine
under test. Existing files in bench_ref/ are not touched; this only adds
    bench_ref/cases_holdout.json
    bench_ref/saints_rot90_vector.svg
and input copies under diag/scorer/holdout_inputs/ whose SHA-256 is stored in the case list, so
bench_holdout.py can refuse an input that is not the frozen one.

Which reference vector a case is scored against:
  * a different SIZE or FABRIC or OPTION of an existing artwork -> the existing frozen vector
    (the vector is size-free: bench.py rescales it to the ordered size; checked below by tracing
    again at the new size and comparing the path data);
  * the ROTATED artwork -> a new vector traced by the frozen engine from the rotated image;
  * a DEGRADED COPY of the artwork (half size, JPEG) -> the existing clean vector. The question
    there is whether the engine still recovers the artwork, so the truth is the clean artwork,
    not the frozen engine's own reading of the damaged copy (as diag/vector/variant_bench.py).
"""
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import bench  # noqa: E402

REF = ROOT / "bench_ref"
INP = ROOT / "diag" / "scorer" / "holdout_inputs"
VAR = ROOT / "diag" / "vector" / "variants"
ref = bench.load_module(REF / "digitize.py", "digitize_ref")


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def trace(image, svg, width_mm=None, height_mm=None):
    """Stage 1 of the frozen reference engine: image -> vector."""
    rgb, alpha = ref.load_image(str(image))
    lab0, pal0 = ref.separate_colours(rgb, alpha)
    ref.vectorize(lab0, pal0, Path(svg), width_mm, height_mm)


def paths_of(svg):
    return re.findall(r"<path[^>]*/>", Path(svg).read_text())


def main():
    INP.mkdir(parents=True, exist_ok=True)
    tmp = INP / "_tmp"
    tmp.mkdir(exist_ok=True)
    base = {c["name"]: c for c in json.loads((REF / "cases.json").read_text())}

    # 1. the frozen vectors are size-free: trace again at the hold-out size and compare path data
    for name, image, kw in (("saints", "samples/saints_input.png", dict(width_mm=70, height_mm=70)),
                            ("saints", "samples/saints_input.png", dict(width_mm=100, height_mm=100)),
                            ("bull", "samples/bull_input.png", dict(width_mm=80)),
                            ("frog", "samples/frog_input.webp", dict(height_mm=50))):
        t = tmp / (name + "_check.svg")
        trace(ROOT / image, t, **kw)
        same = paths_of(t) == paths_of(REF / (name + "_vector.svg"))
        print("frozen trace of %-6s at %-36s path data identical to bench_ref/%s_vector.svg: %s" % (name, kw, name, same))
        if not same:
            raise SystemExit("reference vector is not size-free; hold-out sizes need their own vectors")

    # 2. inputs
    src = Image.open(ROOT / "samples" / "saints_input.png")
    rot = INP / "saints_rot90.png"
    if not rot.exists():
        src.transpose(Image.ROTATE_90).save(rot)                 # lossless quarter turn, counter-clockwise
    for f in ("saints_half.png", "saints_jpg75.jpg"):
        if not (INP / f).exists():
            shutil.copyfile(VAR / f, INP / f)                    # the specialists' variants, frozen here
    vec = REF / "saints_rot90_vector.svg"
    if not vec.exists():
        trace(rot, vec, 88, 88)
    print("rotated reference: %d paths (upright reference %d)" % (len(paths_of(vec)), len(paths_of(REF / "saints_vector.svg"))))

    # 3. the case list
    s, b, f = base["saints"], base["bull"], base["frog"]
    rot_crop = lambda c: [c[1], round(1 - c[2], 2), c[3], round(1 - c[0], 2)]   # (x, y) -> (y, 1 - x)
    rel = lambda p: str(Path(p).relative_to(ROOT))

    def case(name, image, vector, args, crops, size, note, expect=None, like=None):
        c = dict(name=name, vector=vector, image=rel(image), image_sha256=sha(image))
        c.update(size)
        c.update(args=args, crops=crops, note=note)
        if expect:
            c["expect"] = expect
        if like:                                                 # the main benchmark case it should behave like
            c["like"] = like
        return c

    sa = dict(s["args"])
    saints_png = ROOT / s["image"]
    cases = []
    for mm in (70, 80, 100):
        cases.append(case("saints_%d" % mm, saints_png, "saints", dict(sa, width_mm=mm, height_mm=mm), s["crops"],
                          dict(width_mm=mm, height_mm=mm), "size sweep: every size-dependent rule must give the same structure"))
    cases.append(case("saints_rot90", rot, "saints_rot90", sa, {k: rot_crop(v) for k, v in s["crops"].items()},
                      dict(width_mm=88, height_mm=88), "quarter turn: fill angles, row order and scan order must not change the result",
                      like="saints"))
    cases.append(case("saints_pique", saints_png, "saints", dict(sa, fabric="pique"), s["crops"],
                      dict(width_mm=88, height_mm=88), "same order on pique instead of fleece"))
    cases.append(case("saints_half", INP / "saints_half.png", "saints", sa, s["crops"], dict(width_mm=88, height_mm=88),
                      "750 px copy of the artwork, scored against the clean reference", like="saints"))
    cases.append(case("saints_jpg75", INP / "saints_jpg75.jpg", "saints", sa, s["crops"], dict(width_mm=88, height_mm=88),
                      "JPEG quality 75 copy of the artwork, scored against the clean reference", like="saints"))
    cases.append(case("bull_80", ROOT / b["image"], "bull", dict(b["args"], width_mm=80), b["crops"], dict(width_mm=80),
                      "bull at 80 mm"))
    cases.append(case("frog_50", ROOT / f["image"], "frog", dict(f["args"], height_mm=50), f["crops"], dict(height_mm=50),
                      "frog at 50 mm"))
    cases.append(case("saints_text", saints_png, "saints", dict(sa, text="STORY BOOK SAINTS"), s["crops"],
                      dict(width_mm=88, height_mm=88),
                      "the option the web app really sent; every letter is over 10 mm tall (the re-set rule is for "
                      "lettering under 6 mm), so the wording must be ignored with a warning, not re-set across the design",
                      expect=dict(text_ignored=True), like="saints"))
    out = REF / "cases_holdout.json"
    out.write_text("[\n" + ",\n".join("  " + json.dumps(c) for c in cases) + "\n]\n")
    shutil.rmtree(tmp)
    print("wrote %s with %d cases" % (rel(out), len(cases)))
    for c in cases:
        print("   %-13s vector %-13s image %s" % (c["name"], c["vector"], c["image"]))


if __name__ == "__main__":
    main()
