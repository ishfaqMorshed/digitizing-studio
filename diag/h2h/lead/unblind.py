"""Unblind the three judges: python unblind.py <workflow result json> -> votes and marks per tool."""
import hashlib, json, sys
from collections import Counter, defaultdict

def order(case):
    flip = int(hashlib.sha256(("thread-7:" + case).encode()).hexdigest(), 16) % 2
    return ("theirs", "ours") if flip else ("ours", "theirs")

NAME = {"ours": "Studio", "theirs": "Digitizer"}
d = json.load(open(sys.argv[1]))
blind = d.get("blind") or d.get("result", {}).get("blind")
votes = defaultdict(list)
marks = defaultdict(lambda: defaultdict(list))
faults = defaultdict(lambda: defaultdict(list))
for j in blind:
    for r in j["designs"]:
        a, b = order(r["design"])
        ch = r["choice"]
        tool = NAME[a] if ch == "A" else NAME[b] if ch == "B" else ch
        votes[r["design"]].append((j["tag"], tool, r["sure"]))
        for crit in ("edges", "satin", "fills", "lettering", "faithful"):
            for side, pre in ((a, "a_"), (b, "b_")):
                v = r[pre + crit]
                if v and v > 0:
                    marks[NAME[side]][crit].append(v)
                    marks[(r["design"], NAME[side])][crit].append(v)
        faults[r["design"]][NAME[a]] += r["faults_a"]
        faults[r["design"]][NAME[b]] += r["faults_b"]
tally = Counter()
print("%-12s %-34s %s" % ("design", "votes (judge1, judge2, judge3)", "majority"))
for design, v in votes.items():
    c = Counter(t for _, t, _ in v)
    top, n = c.most_common(1)[0]
    maj = top if n >= 2 else "split"
    tally[maj] += 1
    print("%-12s %-34s %s" % (design, ", ".join(t for _, t, _ in v), maj))
print("\nmajority over %d designs: %s" % (len(votes), dict(tally)))
print("all single votes: %s" % dict(Counter(t for v in votes.values() for _, t, _ in v)))
print("\nmean marks (1-5) over all designs and judges:")
for crit in ("edges", "satin", "fills", "lettering", "faithful"):
    s, g = marks["Studio"][crit], marks["Digitizer"][crit]
    print("  %-10s Studio %.2f (n=%d)   Digitizer %.2f (n=%d)" % (crit, sum(s) / max(1, len(s)), len(s), sum(g) / max(1, len(g)), len(g)))
json.dump({k: {t: f for t, f in v.items()} for k, v in faults.items()}, open("diag/h2h/lead/blind_faults.json", "w"), indent=1)
