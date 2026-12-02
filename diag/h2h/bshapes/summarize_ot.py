"""Print the outline-truth reports as compact tables."""
import json, sys
from pathlib import Path
OUT = Path(__file__).resolve().parent.parent.parent.parent / "out" / "h2h" / "x-bshapes"
for name in sys.argv[1:]:
    r = json.load(open(OUT / (name + "_outline_truth.json")))
    print("=" * 110)
    print("%s  source %.2f px/mm (%.4f mm/px)  Digitizer smooth_mm %s  truth edge points %d  cross-check gap median %.3f mm" % (
        name, r["source_px_per_mm"], r["mm_per_px"], r["digitizer"].get("smooth"), r["edge_points"], r.get("truth_cross_check", {}).get("median_gap_mm", -1)))
    print("  %-3s %7s %8s %8s %8s %8s %8s %8s %7s %9s %9s" % ("set", "samples", "mean|d|", "p95|d|", "offset", "scatter", "p95-off", ">0.1mm%", "noEdge%", "lost>.3%", "lost>1mm%"))
    for k, s in r["sets"].items():
        print("  %-3s %7d %8.3f %8.3f %+8.3f %8.3f %8.3f %8.1f %7.2f %9.2f %9.2f" % (k, s["samples"], s["mean_abs_mm"], s["p95_abs_mm"], s["signed_median_mm"],
              s["scatter_mm"], s["p95_about_median_mm"], s["over_0p1_pct"], s["no_artwork_edge_pct"], s["artwork_edge_without_outline_pct"]["over_0p3mm"], s["artwork_edge_without_outline_pct"]["over_1mm"]))
    print("  smoothness      %8s %9s %9s %8s %9s %9s %9s %9s %8s %8s" % ("len mm", "turn/mm", "noise/mm", "infl/mm", "rough %", "calmRMSum", "calmP95um", "calmTurn", "vert/mm", "seg<.2%"))
    rows = [("art", r.get("artwork_contours"))] + [(k, s["smoothness"]) for k, s in r["sets"].items()]
    for k, m in rows:
        if not m:
            continue
        extra = r["sets"].get(k, {})
        print("  %-15s %8.0f %9.2f %9.2f %8.3f %9.3f %9.1f %9.1f %9.2f %8s %8s" % (k, m["length_mm"], m["turn_deg_per_mm"], m["noise_turn_deg_per_mm"], m["inflections_per_mm"], m["rough_pct"],
              m.get("calm_wobble_rms_um", -1), m.get("calm_wobble_p95_um", -1), m.get("calm_turn_deg_per_mm", -1), extra.get("vertices_per_mm", ""), extra.get("segments_under_0p2mm_pct", "")))
    print("  corners (reference contour corners -> nearest outline)   n  plain-med  corner-med  corner-p90   max   cut>0.15%   sharp n / med / p90")
    for k, s in r["sets"].items():
        c = s.get("corners")
        if c:
            print("  %-3s %54d %9.3f %10.3f %11.3f %6.2f %8.1f     %s / %s / %s" % (k, c["n"], c["plain_median_mm"], c["corner_median_mm"], c["corner_p90_mm"], c["corner_max_mm"], c["corners_cut_over_0p15mm_pct"], c["sharp_n"], c["sharp_median_mm"], c["sharp_p90_mm"]))
    for k, s in r["sets"].items():
        for tag, b in s.get("boxes", {}).items():
            print("  box %-10s %-3s n %6d  mean|d| %.3f  p95|d| %.3f  offset %+.3f  scatter %.3f  p95-off %.3f  >0.1mm %.1f%%" % (tag, k, b["samples"], b["mean_abs_mm"], b["p95_abs_mm"], b["signed_median_mm"], b["scatter_mm"], b["p95_about_median_mm"], b["over_0p1_pct"]))
