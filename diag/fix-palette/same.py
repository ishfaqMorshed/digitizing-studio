"""Do two engines give the same label map and palette?  Over the whole corpus (every synthetic design and copy,
the stress copies, the three real sources and their 70+ degraded copies).   same.py <engine A> <engine B> [-v]
The signature compared is a hash of the label map and the palette out of separate_colours."""
import sys
sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent))
import fx
if __name__ == "__main__":
    a, b = [x for x in sys.argv[1:] if not x.startswith("-")][:2]
    tot = [0, 0]
    for tag, entries in (("synthetic", fx.synth(False)), ("synthetic stress", fx.synth(True)), ("real and copies", fx.real())):
        ra, rb = fx.run(a, entries), fx.run(b, entries)
        diff = [(e, x, y) for e, x, y in zip(entries, ra, rb) if x["sig"] != y["sig"]]
        tot[0] += len(entries) - len(diff); tot[1] += len(entries)
        print("%-17s %3d of %3d images identical (label map and palette)" % (tag, len(entries) - len(diff), len(entries)))
        for e, x, y in diff:
            print("    %-9s %-44s %d colours %s%s" % (e["set"], e["path"].split("/")[-1], x["n"], "-> %d" % y["n"] if x["n"] != y["n"] else "(same count)",
                  ("   " + " ".join(x["cols"]) + "  |  " + " ".join(y["cols"])) if "-v" in sys.argv else ""))
    print("TOTAL %d of %d identical: %s vs %s" % (tot[0], tot[1], a, b))
