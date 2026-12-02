import json, sys
from pathlib import Path
root = Path(__file__).resolve().parents[3] / "out" / "h2h"
for side, case in (("ours", "tiger"), ("theirs", "tiger"), ("ours", "saints"), ("theirs", "saints"), ("hand", "bull")):
    d = json.loads((root / side / (case + "_stitches.json")).read_text())
    print(side, case, "top keys", list(d.keys()), "colour keys", list(d["colours"][0].keys()))
    for i, c in enumerate(d["colours"]):
        n = sum(len(b) for b in c["blocks"])
        tiny = sum(1 for b in c["blocks"] if len(b) <= 12)
        print("   stop %2d rgb %-16s art %-16s name %-28s blocks %4d points %6d tiny %3d" % (
            i + 1, tuple(c["rgb"]), tuple(c.get("art_rgb", [])), str(c.get("name", ""))[:28], len(c["blocks"]), n, tiny))
    print("   distinct threads:", len({tuple(c["rgb"]) for c in d["colours"] if c["blocks"]}),
          " stops:", sum(1 for c in d["colours"] if c["blocks"]), " blocks:", sum(len(c["blocks"]) for c in d["colours"]))
