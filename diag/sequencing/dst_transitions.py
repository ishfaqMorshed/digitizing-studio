"""List every break in stitching in a DST: raw jump-record count, distance, whether pyembroidery calls it a trim."""
import sys, math
import pyembroidery as pe
from pyembroidery import DstReader
def raw(path):
    # read without trim interpolation: count raw jump records between stitches
    p = pe.EmbPattern()
    with open(path, "rb") as f:
        f.seek(512)
        DstReader.dst_read_stitches(f, p, {"trim_at": None, "trim_distance": None, "clipping": False}) if False else None
    return p
for path in sys.argv[1:]:
    p = pe.read(path)                       # default: 3+ consecutive jumps -> TRIM
    names = {pe.STITCH: "S", pe.JUMP: "J", pe.TRIM: "T", pe.COLOR_CHANGE: "C", pe.END: "E", pe.STOP: "P"}
    seq = [(x / 10, y / 10, c & pe.COMMAND_MASK) for x, y, c in p.stitches]
    print(path, "trims", sum(1 for s in seq if s[2] == pe.TRIM), "cc", sum(1 for s in seq if s[2] == pe.COLOR_CHANGE))
    i, colour, run = 0, 0, 0
    last = None
    out = []
    while i < len(seq):
        x, y, c = seq[i]
        if c == pe.STITCH:
            run += 1; last = (x, y); i += 1; continue
        j = i; cmds = []
        while j < len(seq) and seq[j][2] != pe.STITCH:
            cmds.append(names.get(seq[j][2], "?")); j += 1
        nxt = seq[j][:2] if j < len(seq) else None
        d = math.hypot(nxt[0] - last[0], nxt[1] - last[1]) if (nxt and last) else 0
        s = "".join(cmds)
        out.append((colour, run, s, d))
        print("  colour %d: after %5d stitches -> %-14s gap %.1f mm  %s" % (colour, run, s if len(s) < 14 else s[:11] + "..", d,
              "COLOUR CHANGE" if "C" in s else ("TRIM" if "T" in s else "jump, no trim")))
        if "C" in s: colour += 1
        run = 0; i = j
