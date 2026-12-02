#!/usr/bin/env python3
"""Platform check of Digitizer's thread charts on this Mac. Imports the real digitizer package
read-only (nothing is written into its folder: the chart folder used here is in my own scratch
folder, and PYTHONDONTWRITEBYTECODE must be set by the caller).

1. Which charts exist on this machine, how many threads each has.
2. Does the Hatch import find anything here? What does pick() return for every machine profile?
3. For every artwork colour of the 17 head-to-head designs: the nearest Brother thread against the
   thread actually assigned (the "two colours never share a thread" rule can push a colour to its
   second or third nearest thread).
4. Mechanism test for a fix that needs no code: a chart file named like the machine's first choice,
   dropped into the chart folder, is picked automatically. Uses the five Madeira Polyneon 40 threads
   stored in the owner's own Tiger.edp (made on the Windows PC), written as a .tch-style import.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
ED = Path("/Users/macbookair/Downloads/Embroidery-Digitizer-Handoff/Embroidery-Digitizer")
sys.path.insert(0, str(ED))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from digitizer import machines, threads  # noqa: E402
from thread_distance import de00, hx  # noqa: E402

OUT = ROOT / "out" / "h2h" / "x-product"
THEIRS = ROOT / "out" / "h2h" / "theirs"


def main():
    res = {}
    empty = OUT / "charts-empty"
    ch = threads.Charts(empty)
    res["charts"] = {n: len(ch.get(n)) for n in ch.names()}
    print("1. charts on this Mac:", res["charts"])
    try:
        print("2. import_hatch ->", ch.import_hatch())
    except ValueError as e:
        res["import_hatch"] = str(e)
        print("2. import_hatch -> ValueError:", e)
    picks = {}
    for m in machines.MACHINES.values():
        c2 = threads.Charts(empty)
        picks[m.id] = (m.charts[0], c2.pick(m.charts))
    res["picks"] = picks
    wrong = [k for k, (want, got) in picks.items() if want != got]
    print("   machine profiles whose first-choice chart is missing here: %d of %d" % (len(wrong), len(picks)))
    for k, (want, got) in picks.items():
        print("     %-16s wants %-24s gets %s" % (k, want, got))

    # 3. nearest against assigned
    rows = []
    for f in sorted(THEIRS.glob("*_stitches.json")):
        case = f.name[:-len("_stitches.json")]
        for c in json.loads(f.read_text())["colours"]:
            near = ch.match("Brother", c["art_rgb"], 3)
            near_rgb = threads._rgb(near[0]["hex"])
            rows.append(dict(case=case, art=hx(c["art_rgb"]), assigned=c.get("name"), assigned_hex=hx(c["rgb"]),
                             nearest="Brother %s %s" % (near[0]["code"], near[0]["name"]), nearest_hex=near[0]["hex"],
                             same=list(c["rgb"]) == near_rgb,
                             dE00_assigned=round(de00(c["art_rgb"], c["rgb"]), 1),
                             dE00_nearest=round(de00(c["art_rgb"], near_rgb), 1),
                             stitches=sum(len(b) for b in c["blocks"])))
    moved = [r for r in rows if not r["same"]]
    res["nearest_vs_assigned"] = dict(colours=len(rows), not_nearest=len(moved), rows=moved)
    print("\n3. colours not given their nearest Brother thread: %d of %d" % (len(moved), len(rows)))
    for r in moved:
        print("     %-11s art %s  assigned %-26s %s dE00 %5.1f | nearest %-24s %s dE00 %5.1f  (%d st)" % (
            r["case"], r["art"], r["assigned"], r["assigned_hex"], r["dE00_assigned"], r["nearest"], r["nearest_hex"],
            r["dE00_nearest"], r["stitches"]))
    import numpy as np
    a = np.array([r["dE00_assigned"] for r in rows])
    n = np.array([r["dE00_nearest"] for r in rows])
    print("   mean dE00 assigned %.1f, if every colour took its nearest Brother thread %.1f (the chart itself is the limit)" % (
        a.mean(), n.mean()))
    res["mean_assigned"], res["mean_nearest"] = round(float(a.mean()), 2), round(float(n.mean()), 2)
    res["over10_assigned"], res["over10_nearest"] = int((a > 10).sum()), int((n > 10).sum())
    print("   over 10: assigned %d, nearest %d" % ((a > 10).sum(), (n > 10).sum()))

    # 4. mechanism test with the owner's own Madeira threads from Tiger.edp
    tiger = json.loads((ED / "output" / "app" / "projects" / "Tiger.edp").read_text())
    mad = [c["thread"] for c in tiger["colors"] if c.get("thread")]
    tch = "\n".join("%s,Madeira Polyneon 40,%s,0,%d,%d,%d" % ((t["code"], t["name"]) + tuple(threads._rgb(t["hex"]))) for t in mad)
    test = OUT / "charts-with-madeira5"
    c3 = threads.Charts(test)
    name, cnt = c3.add("Madeira Polyneon 40.tch", tch)
    got = c3.pick(machines.get("tajima").charts)
    print("\n4. after importing a file named 'Madeira Polyneon 40.tch' (%d threads): pick(tajima) -> %s" % (cnt, got))
    art = [c["art_rgb"] for c in json.loads((THEIRS / "tiger_stitches.json").read_text())["colours"]]
    out = []
    for a_rgb, (th, rgb) in zip(art, c3.threads_for(got, art)):
        b = ch.threads_for("Brother", art)[art.index(a_rgb)]
        out.append(dict(art=hx(a_rgb), madeira="%s %s %s" % (th["code"], th["name"], th["hex"]), dE00_madeira=round(de00(a_rgb, rgb), 1),
                        brother="%s %s %s" % (b[0]["code"], b[0]["name"], b[0]["hex"]), dE00_brother=round(de00(a_rgb, b[1]), 1)))
        print("     art %s -> Madeira %-28s dE00 %4.1f | Brother %-28s dE00 %4.1f" % (
            out[-1]["art"], out[-1]["madeira"], out[-1]["dE00_madeira"], out[-1]["brother"], out[-1]["dE00_brother"]))
    res["tiger_madeira_vs_brother"] = out
    res["tiger_mean"] = dict(madeira=round(sum(o["dE00_madeira"] for o in out) / len(out), 1),
                             brother=round(sum(o["dE00_brother"] for o in out) / len(out), 1))
    print("     tiger mean dE00: Madeira (the Windows PC's chart) %.1f, Brother (this Mac) %.1f" % (
        res["tiger_mean"]["madeira"], res["tiger_mean"]["brother"]))
    (OUT / "chart_check.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
