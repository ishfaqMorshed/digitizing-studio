#!/usr/bin/env python3
"""vdigitizer (checker): the harness's render_pair.main() unchanged, pointed at MY folders.

    PYTHONDONTWRITEBYTECODE=1 nice -n 10 <ED python> diag/h2h/vdigitizer/vrender.py --only tiger --sides ours,blend,theirs --suffix _vdigitizer [--crop ...]

Same renderer, same frame as the lead's pairs. Differences, all made in memory:
  - frames, metrics and the output folder 'pairs' are the ones under out/h2h/x-vdigitizer (so nothing is written outside it);
  - 'ours', 'theirs' and 'hand' are read from the lead's folders, every other side from out/h2h/x-vdigitizer/<side>;
  - the thread renderer is kept in ONE process (it would start helper processes above 25,000 stitches).
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(ROOT / "h2h"))
import common  # noqa: E402

REAL = common.OUT
MY = REAL / "x-vdigitizer"
common.OUT = MY
import render_pair as RP  # noqa: E402
from digitizer import trueview  # noqa: E402

_render_blocks = trueview.render_blocks


def one_process(*a, **k):
    k["workers"] = 1
    return _render_blocks(*a, **k)


trueview.render_blocks = one_process


def blocks_of(case, side, frame):
    base = REAL if side in ("ours", "theirs", "hand") else MY
    f = base / side / (case + "_stitches.json")
    if side not in frame["sides"] or not f.exists():
        return None
    sc, (sx, sy) = frame["sides"][side]["scale"], frame["sides"][side]["shift"]
    out = []
    for c in json.loads(f.read_text())["colours"]:
        sews = [[(x * sc + sx, y * sc + sy) for x, y in b] for b in c["blocks"] if len(b) > 1]
        if sews:
            out.append((tuple(int(v) for v in c["rgb"]), sews))
    return out


RP.blocks_of = blocks_of
RP.NAMES.update({
    "ours": "Studio (as shipped)", "theirs": "Digitizer 1.4.7 (as shipped)", "hand": "Hand-digitized",
    "base": "Digitizer, my run (no fix)", "blend": "Digitizer + blend fix", "shapes": "Digitizer + shape fixes",
    "dot": "Digitizer + dot rule fix", "halo": "Digitizer + halo fix", "inner": "Digitizer, inner background = thread",
    "innerc": "Digitizer + own-colour rule", "link": "Digitizer + shared row ends", "linkall": "Digitizer + shared row ends (every turn)",
    "linkouter": "Digitizer + shared row ends (outer point)", "allfix": "Digitizer + all confirmed fixes",
    "s_on_d": "HYBRID: Studio stitches on Digitizer shapes", "d_on_s": "HYBRID: Digitizer stitches on Studio shapes",
    "d_on_s_dot": "HYBRID: Digitizer stitches (+dot fix) on Studio shapes",
})
if __name__ == "__main__":
    RP.main()
