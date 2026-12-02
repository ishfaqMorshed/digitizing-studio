#!/usr/bin/env python3
"""Machine-file export, Studio's way against Digitizer's rules, on one real Studio stitch plan.

Studio (app/engine.py export_zip, digitize.py) calls pyembroidery's write() with its default settings
for all nine formats. Digitizer (digitizer/export.py) found and fixed format traps during its work with
Hatch on the Windows PC:  PES colour addendum byte order (red and blue swapped in Hatch), JEF losing
every trim unless trims=True, PES written as version 6, explicit tie-off / TRIM / JUMP, design centred
and ending at the centre.  This script writes the bull plan the Studio way, reads each file back with the
same checks as Digitizer's tests/verify_machines.py, then writes JEF and PES again with Digitizer's
settings to show the difference.  Everything goes to out/h2h/x-product/export/.
"""
import json
import sys
from pathlib import Path

import pyembroidery as pe

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "app"))
import digitize as d  # noqa: E402  (Studio's engine, read-only)
import engine  # noqa: E402  (Studio's app engine: FORMAT_IDS)

OUT = ROOT / "out" / "h2h" / "x-product" / "export"
CASE = sys.argv[1] if len(sys.argv) > 1 else "bull"


def counts(pat):
    c = [s[2] & pe.COMMAND_MASK for s in pat.stitches]
    last = [s for s in pat.stitches if (s[2] & pe.COMMAND_MASK) in (pe.STITCH, pe.JUMP, pe.TRIM)]
    x0, y0, x1, y1 = pat.bounds()
    return dict(stitches=c.count(pe.STITCH), trims=c.count(pe.TRIM), jumps=c.count(pe.JUMP), colour_changes=c.count(pe.COLOR_CHANGE),
                threads=len(pat.threadlist), size_mm=[round((x1 - x0) / 10, 1), round((y1 - y0) / 10, 1)],
                centre_off_mm=[round((x0 + x1) / 20, 1), round((y0 + y1) / 20, 1)],
                ends_at_mm=[round(last[-1][0] / 10, 1), round(last[-1][1] / 10, 1)] if last else None,
                colours=[t.hex_color() for t in pat.threadlist])


def pes_addendum_rgb(path, threads):
    raw = Path(path).read_bytes()
    n = len(threads)
    tail = raw[-(3 * n + 2):-2]
    want = b"".join(bytes([t.get_red(), t.get_green(), t.get_blue()]) for t in threads)
    swapped = b"".join(bytes([t.get_blue(), t.get_green(), t.get_red()]) for t in threads)
    return "R,G,B" if tail == want else ("B,G,R (red and blue swapped)" if tail == swapped else "other")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    data = json.loads((ROOT / "out" / "h2h" / "ours" / (CASE + "_stitches.json")).read_text())
    seq = [(tuple(c["rgb"]), c["name"], [[tuple(p) for p in b] for b in c["blocks"]]) for c in data["colours"]]
    pat = d.build_pattern(seq, tuple(data["centre"]))
    src = counts(pat)
    print("Studio pattern (%s) in memory:" % CASE, src)
    res = {"source": src, "studio_default": {}, "digitizer_settings": {}}
    for fmt in engine.FORMAT_IDS:
        p = OUT / ("%s_studio.%s" % (CASE, fmt))
        pe.write(pat, str(p))
        back = pe.read(str(p))
        r = counts(back) if back is not None else {"error": "unreadable"}
        if fmt == "pes" and back is not None:
            r["addendum"] = pes_addendum_rgb(p, pat.threadlist)
            r["version"] = Path(p).read_bytes()[:8].decode("ascii", "replace")
        res["studio_default"][fmt] = r
        print("  %-4s %s" % (fmt, {k: r[k] for k in r if k not in ("colours",)}))
        if "colours" in r and r["colours"] != src["colours"]:
            print("       colours read back: %s   (pattern: %s)" % (r["colours"], src["colours"]))
    # Digitizer's settings for the two traps (digitizer/export.py file_settings + COMMON, PES addendum fix copied)
    common = {"full_jump": True, "explicit_trim": True, "long_stitch_contingency": pe.CONTINGENCY_LONG_STITCH_SEW_TO,
              "tie_on": pe.CONTINGENCY_TIE_ON_NONE, "tie_off": pe.CONTINGENCY_TIE_OFF_NONE, "max_stitch": 121}
    p = OUT / (CASE + "_digitizer_settings.jef")
    pe.write(pat, str(p), dict(common, trims=True))
    r = counts(pe.read(str(p)))
    res["digitizer_settings"]["jef"] = r
    print("  jef with Digitizer's settings (trims=True):", {k: r[k] for k in ("stitches", "trims", "jumps", "colour_changes")})
    import pyembroidery.PesWriter as pw
    orig = pw.write_pes_addendum

    def addendum_rgb(f, color_info):  # copied from digitizer/export.py:17-28
        index_list, rgb_list = color_info
        f.write(bytes(bytearray(index_list)))
        f.write(bytes(bytearray([0x20] * (128 - len(index_list)))))
        for _ in rgb_list:
            f.write(bytes(bytearray([0x00] * 0x90)))
        for c in rgb_list:
            f.write(bytes(bytearray([(c >> 16) & 0xFF, (c >> 8) & 0xFF, c & 0xFF])))
    pw.write_pes_addendum = addendum_rgb
    p = OUT / (CASE + "_digitizer_settings.pes")
    pe.write(pat, str(p), dict(common, version="6"))
    pw.write_pes_addendum = orig
    back = pe.read(str(p))
    r = counts(back)
    r["addendum"] = pes_addendum_rgb(p, pat.threadlist)
    r["version"] = Path(p).read_bytes()[:8].decode("ascii", "replace")
    res["digitizer_settings"]["pes"] = r
    print("  pes with Digitizer's settings (version 6 + addendum fix):", {k: r[k] for k in ("stitches", "trims", "colour_changes", "addendum", "version")})
    (OUT / (CASE + "_export_check.json")).write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
