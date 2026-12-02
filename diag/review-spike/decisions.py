"""Print the ground decision an engine run actually took, read from <run>/<case>_worksheet.json and
<case>_stitches.json (what the engine did, not a re-enactment of its rule)."""
import json, sys
from pathlib import Path
run = Path(sys.argv[1])
for ws in sorted(run.glob("*_worksheet.json")):
    case = ws.name[:-len("_worksheet.json")]
    s = json.loads(ws.read_text())
    st = json.loads((run / (case + "_stitches.json")).read_text())
    dec = s.get("decisions", [])
    fields = [r for r in dec if r["kind"] == "field"]
    g = [r for r in fields if r["decision"] == "ground"]
    best_no = max([r for r in fields if r["decision"] != "ground"], key=lambda r: r["ratio"], default=None)
    pieces = [r for r in dec if r["kind"] == "piece"]
    cand = [r for r in pieces if "margin_inside" in r]
    det = [r for r in pieces if "margin_inside" not in r]
    sib = [r for r in dec if r["kind"] == "siblings"]
    shp = [r for r in dec if r["kind"] == "shape"]
    on = [r for r in shp if r["decision"] == "on the ground"]
    off = [r for r in shp if r["decision"] != "on the ground"]
    passes = ["%s:%d" % (c["name"], len(c["blocks"])) for c in st["colours"]]
    print("%-13s grounds %d  %s | best refused field %s | nearest inside-one: cand max %.2f, detail min %.2f | set-in: on min %.2f, off max %.2f | sib %s | cc %d trims %d" % (
        case, len(g),
        "; ".join("%s ratio %.2f margin %+.2f shapes_in_field %d panel %.0f mm2 in %d" % (r["colour"], r["ratio"], r["margin"], r["shapes_in_field"], r.get("panel_mm2", 0), r.get("panel_pieces", 0)) for r in g) or "-",
        ("%s %.2f (dark %.0f, shapes %d)" % (best_no["colour"], best_no["ratio"], best_no["dark_mm2"], best_no["shapes_in_field"])) if best_no else "none",
        max([r["inside_one"] for r in cand] or [0]), min([r["inside_one"] for r in det] or [9]),
        min([r["set_in_dark"] for r in on] or [9]), max([r["set_in_dark"] for r in off] or [0]),
        ", ".join("%s %.2f" % (r["colour"], r["seed_share"]) for r in sib) or "-",
        s["colour_changes"], s["trims"]))
    print("              passes:", " > ".join(passes))
    for n in s.get("notes", []):
        if n.startswith("Ground"):
            print("              note:", n[:150])
