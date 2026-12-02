import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
for case in sys.argv[1:] or ["tiger", "saints", "monogram", "frog", "bull", "fqs", "text_lowres"]:
    t = json.loads((ROOT / "out/h2h/x-bsatin" / (case + "_trace.json")).read_text())
    n = area = sat_area = 0
    nreg = 0
    rows = []
    for r in t["regions"]:
        if r["kind"] != "satin" or not r["path"].startswith("turning"):
            continue
        sat_area += r["area"]
        g = r.get("gaps") or {}
        if g.get("n"):
            nreg += 1
            n += g["n"]; area += g["area"]
            rows.append((g["area"], r["id"], r["path"], r["width"], r["area"], g["n"], g["spots"][:3]))
    rows.sort(reverse=True)
    print("%s: turning-satin regions cover %.0f mm2; %d hole patches (uncovered spots over 0.6 mm2, sewn as tatami under-patches), %.1f mm2 = %.2f%% of the satin area, in %d regions" % (
        case, sat_area, n, area, 100 * area / max(sat_area, 1e-9), nreg))
    for a, oid, path, w, ra, k, spots in rows[:6]:
        print("    %-4s %-15s w=%.2f area=%7.1f  patches %2d  %.1f mm2 (%.1f%%)  e.g. %s" % (oid, path, w, ra, k, a, 100 * a / ra, spots))
