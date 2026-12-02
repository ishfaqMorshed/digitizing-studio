"""Thread count and ink recovery on every synthetic design, straight out of separate_colours.
    synth_test.py [--stress] [--short] <engine dir> [<engine dir> ...]

Three sets (see fx.py): the original author's 14 designs, the reviewer's 12, and the designs added in the fix
round. Pass rule: fx.evaluate (the author's rule, unchanged).  After the table it lists
  * every failing design/copy with the reason,
  * SIZE INVARIANCE: designs whose colour count differs between the full-size, half-size and JPEG 75 copies.
--stress uses the harsher copies (JPEG 50, JPEG 30, quarter size, quarter-size JPEG 75).
--short prints the totals only."""
import sys
sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent))
import fx


def report(engine, stress=False, short=False):
    entries = fx.synth(stress); res = fx.run(engine, entries)
    cols = [v for v, _ in (fx.STRESS if stress else fx.VARIANTS)]
    req = [c for c in cols if stress or c in fx.REQUIRED]
    table, fails, sets = {}, [], {}
    for e, r in zip(entries, res):
        table.setdefault((e["set"], e["design"]), {})[e["variant"]] = (e, r)
        if r["why"]:
            fails.append((e, r))
    print("engine %s%s" % (engine, "   (stress copies)" if stress else ""))
    if not short:
        print("%-9s %-22s %-6s" % ("set", "design", "want") + "".join("%-14s" % c for c in cols))
    tot = {}
    for (s, d), row in table.items():
        e0 = next(iter(row.values()))[0]
        line = "%-9s %-22s %-6d" % (s, d, e0["expected"])
        for c in cols:
            if c not in row:
                line += "%-14s" % "-"; continue
            e, r = row[c]; ok = not r["why"]
            line += "%-14s" % ("%d %s" % (r["n"], "ok" if ok else "FAIL"))
            for scope in ([("all", s)] + ([("req", s)] if c in req else [])):
                t = tot.setdefault(scope, [0, 0]); t[0] += ok; t[1] += 1
        if not short:
            print(line)
    for s in dict.fromkeys(k[1] for k in tot):
        a, b = tot[("req", s)], tot[("all", s)]
        print("  %-9s pass %3d of %3d on %s%s" % (s, a[0], a[1], "the copies shown" if stress else "full/half/JPEG 75",
                                                  "" if stress else ";  %3d of %3d with half-size JPEG 75" % (b[0], b[1])))
    a = [sum(tot[("req", s)][i] for s in dict.fromkeys(k[1] for k in tot)) for i in (0, 1)]
    b = [sum(tot[("all", s)][i] for s in dict.fromkeys(k[1] for k in tot)) for i in (0, 1)]
    print("  %-9s pass %3d of %3d%s" % ("TOTAL", a[0], a[1], "" if stress else " required;  %3d of %3d with half-size JPEG 75" % (b[0], b[1])))
    if not short:
        print("%d design/copy combinations fail" % len(fails))
        for e, r in fails:
            print("  %-9s %-22s %-13s %d colours: %s" % (e["set"], e["design"], e["variant"], r["n"], "; ".join(r["why"])))
    if not stress:
        bad = []
        for (s, d), row in table.items():
            n = {c: row[c][1]["n"] for c in fx.REQUIRED if c in row}
            if len(set(n.values())) > 1:
                bad.append("  %-9s %-22s %s" % (s, d, "  ".join("%s %d" % kv for kv in n.items())))
        print("SIZE INVARIANCE (same colour count at full size, half size and JPEG 75): %d of %d designs differ" % (len(bad), len(table)))
        if not short:
            print("\n".join(bad) if bad else "  none")
    return table


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    for eng in args:
        report(eng, "--stress" in sys.argv, "--short" in sys.argv); print()
