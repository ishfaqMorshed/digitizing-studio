#!/usr/bin/env python3
"""Machine-file hygiene: read every out/h2h/<side>/<case>.dst back (raw 3-byte records AND pyembroidery) and report
what a machine or Hatch would see.

    .venv/bin/python diag/h2h/bseq/dst_hygiene.py [case ...] [--dir out/h2h/x-bseq/whatever --side ours]

Per file: header (ST, CO, extents, AX/AY), record counts, stitch count against the plan, how a trim is written,
longest stitch / stitches over 12.1 mm / over 7 mm, zero-length stitches, stitches under 0.5 mm, jump runs
(count, records per run, longest single jump record, total jump travel), start and end position, and whether every
run between trims begins and ends with lock stitches (two or more stitches of 1 mm or less that go back over each other).
"""
import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
import pyembroidery as pe

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib


def bit(b, n):
    return (b >> n) & 1


def decode(b0, b1, b2):
    x = bit(b2, 2) * 81 - bit(b2, 3) * 81 + bit(b1, 2) * 27 - bit(b1, 3) * 27 + bit(b0, 2) * 9 - bit(b0, 3) * 9 \
        + bit(b1, 0) * 3 - bit(b1, 1) * 3 + bit(b0, 0) - bit(b0, 1)
    y = bit(b2, 5) * 81 - bit(b2, 4) * 81 + bit(b1, 5) * 27 - bit(b1, 4) * 27 + bit(b0, 5) * 9 - bit(b0, 4) * 9 \
        + bit(b1, 7) * 3 - bit(b1, 6) * 3 + bit(b0, 7) - bit(b0, 6)
    if b2 & 0b11110011 == 0b11110011:
        kind = "end"
    elif b2 & 0b11000011 == 0b11000011:
        kind = "stop"
    elif b2 & 0b10000011 == 0b10000011:
        kind = "jump"
    else:
        kind = "stitch"
    return x, -y, kind          # y down, units 0.1 mm


def read_raw(path):
    data = Path(path).read_bytes()
    head = data[:512].decode("latin1")
    hdr = {}
    for line in head.split("\r"):
        if len(line) > 3 and line[2] == ":":
            hdr[line[:2]] = line[3:].strip()
    recs = []
    for i in range(512, len(data) - 2, 3):
        r = decode(data[i], data[i + 1], data[i + 2])
        recs.append(r)
        if r[2] == "end":
            break
    return hdr, recs, len(data)


def is_lock(steps):
    """steps: list of (dx, dy) in mm of the first (or last) few stitches of a run. A lock = at least two stitches of
    1 mm or less of which one goes back over the other (direction reversed)."""
    small = [(dx, dy) for dx, dy in steps if 0 < math.hypot(dx, dy) <= 1.0]
    for (ax, ay), (bx, by) in zip(steps, steps[1:]):
        la, lb = math.hypot(ax, ay), math.hypot(bx, by)
        if 0 < la <= 1.0 and 0 < lb <= 1.0 and (ax * bx + ay * by) < -0.5 * la * lb:
            return True
    return False


def analyse(path, plan=None):
    hdr, recs, size = read_raw(path)
    x = y = 0
    pos = [(0, 0)]
    for dx, dy, k in recs:
        x += dx
        y += dy
        pos.append((x, y))
    kinds = [k for _, _, k in recs]
    n = dict((k, kinds.count(k)) for k in ("stitch", "jump", "stop", "end"))
    # runs of stitches and runs of jumps
    stitch_len, zero, runs, jump_runs = [], 0, [], []
    cur, jr = [], []
    for i, (dx, dy, k) in enumerate(recs):
        if k == "stitch":
            if jr:
                jump_runs.append(jr)
                jr = []
            cur.append(i)
        else:
            if cur:
                runs.append(cur)
                cur = []
            if k == "jump":
                jr.append(i)
            elif jr:
                jump_runs.append(jr)
                jr = []
    if cur:
        runs.append(cur)
    if jr:
        jump_runs.append(jr)
    for r in runs:
        for j, i in enumerate(r):
            L = math.hypot(recs[i][0], recs[i][1]) / 10
            if j == 0:
                if L == 0:
                    zero += 1            # needle down where the jump ended
                continue                 # the first record of a run is the landing stitch, not a stitch length
            stitch_len.append(L)
            if L == 0:
                zero += 1
    sl = np.array(stitch_len) if stitch_len else np.zeros(1)
    # trims as written: jump runs of 3 or more records (pyembroidery's reader and most machines: 3 jumps = trim)
    trim_runs = [jr for jr in jump_runs if len(jr) >= 3]
    short_jump_runs = [jr for jr in jump_runs if len(jr) < 3]
    inplace = 0                           # trims written as +2,+2 / -4,-4 / +2,+2 on the spot
    for jr in trim_runs:
        d = [(recs[i][0], recs[i][1]) for i in jr[:3]]
        if d == [(2, -2), (-4, 4), (2, -2)] or d == [(2, 2), (-4, -4), (2, 2)]:
            inplace += 1
    jl = [math.hypot(recs[i][0], recs[i][1]) / 10 for jr in jump_runs for i in jr]
    net = []
    for jr in jump_runs:
        a, b = pos[jr[0]], pos[jr[-1] + 1]
        net.append(math.dist(a, b) / 10)
    # lock stitches at the start and end of every run
    lock_in = lock_out = 0
    first_small, last_small = [], []
    for r in runs:
        st = [(recs[i][0] / 10, recs[i][1] / 10) for i in r[1:]]
        lock_in += int(is_lock(st[:5]))
        lock_out += int(is_lock(st[-5:]))
    first = next((i for i, k in enumerate(kinds) if k == "stitch"), None)
    last = max((i for i, k in enumerate(kinds) if k == "stitch"), default=None)
    xs = [p[0] for p, k in zip(pos[1:], kinds) if k == "stitch"]
    ys = [p[1] for p, k in zip(pos[1:], kinds) if k == "stitch"]
    cx, cy = (min(xs) + max(xs)) / 20, (min(ys) + max(ys)) / 20
    p = pe.read(str(path))
    cmd = [s[2] & pe.COMMAND_MASK for s in p.stitches]
    out = dict(file_kb=round(size / 1024, 1), header=dict(LA=hdr.get("LA"), ST=hdr.get("ST"), CO=hdr.get("CO"), AX=hdr.get("AX"), AY=hdr.get("AY"),
                                                         ext="+X%s -X%s +Y%s -Y%s" % (hdr.get("+X"), hdr.get("-X"), hdr.get("+Y"), hdr.get("-Y"))),
               records=n, header_ST_matches=int(hdr.get("ST", "0")) == n["stitch"] + n["jump"] + n["stop"] + n["end"] or int(hdr.get("ST", "0")),
               pe_stitches=cmd.count(pe.STITCH), pe_trims=cmd.count(pe.TRIM), pe_colour_changes=cmd.count(pe.COLOR_CHANGE),
               stitch_runs=len(runs), jump_runs=len(jump_runs), trim_runs_3plus=len(trim_runs), bare_jump_runs_under3=len(short_jump_runs),
               trims_written_in_place_2_4_2=inplace,
               longest_stitch_mm=round(float(sl.max()), 2), stitches_over_12_1=int((sl > 12.1).sum()), stitches_over_7=int((sl > 7.0).sum()),
               zero_len_inside_runs=int((sl == 0).sum()), zero_len_landing=zero - int((sl == 0).sum()),
               under_0_5_pct=round(100 * float((sl < 0.5).mean()), 2), under_0_5=int((sl < 0.5).sum()), under_0_3=int((sl < 0.3).sum()),
               longest_jump_record_mm=round(max(jl), 2) if jl else 0, jump_travel_mm=round(sum(net)), longest_move_mm=round(max(net), 1) if net else 0,
               jump_records_per_run_max=max(len(jr) for jr in jump_runs) if jump_runs else 0,
               start_mm=[round(pos[first + 1][0] / 10 - cx, 1), round(pos[first + 1][1] / 10 - cy, 1)] if first is not None else None,
               origin_to_centre_mm=[round(-cx, 1), round(-cy, 1)],
               last_stitch_mm=[round(pos[last + 1][0] / 10 - cx, 1), round(pos[last + 1][1] / 10 - cy, 1)] if last is not None else None,
               end_mm=[round(pos[-1][0] / 10 - cx, 1), round(pos[-1][1] / 10 - cy, 1)], end_equals_origin=pos[-1] == (0, 0),
               runs_with_lock_in=lock_in, runs_with_lock_out=lock_out,
               runs_tiny_le12=sum(1 for r in runs if len(r) <= 12), size_mm=[round((max(xs) - min(xs)) / 10, 1), round((max(ys) - min(ys)) / 10, 1)])
    if plan is not None:
        nb = sum(len(c["blocks"]) for c in plan)
        npnt = sum(len(b) for c in plan for b in c["blocks"])
        out.update(plan_blocks=nb, plan_points=npnt, dst_minus_plan=n["stitch"] - npnt, per_block_extra=round((n["stitch"] - npnt) / max(1, nb), 2))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cases", nargs="*")
    ap.add_argument("--dir", default="")
    ap.add_argument("--side", default="")
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    names = a.cases or [c["name"] for c in json.loads((lib.ROOT / "h2h" / "cases.json").read_text())]
    res = {}
    for case in names:
        for side in ([a.side] if a.side else ["ours", "theirs"]):
            d = Path(a.dir) if a.dir else lib.OUT / side
            f = d / (case + ".dst")
            if not f.exists():
                continue
            try:
                plan = lib.load_plan(side, case, d)
            except FileNotFoundError:
                plan = None
            res.setdefault(case, {})[side] = analyse(f, plan)
    (lib.X / ("dst_hygiene%s.json" % ("_" + a.tag if a.tag else ""))).write_text(json.dumps(res, indent=1))
    keys = ["pe_stitches", "plan_points", "per_block_extra", "pe_trims", "trim_runs_3plus", "bare_jump_runs_under3", "trims_written_in_place_2_4_2",
            "longest_stitch_mm", "stitches_over_12_1", "stitches_over_7", "zero_len_inside_runs", "under_0_5_pct", "longest_jump_record_mm",
            "jump_travel_mm", "longest_move_mm", "runs_with_lock_in", "runs_with_lock_out", "stitch_runs", "end_equals_origin"]
    short = ["stitch", "plan", "x/blk", "trims", "3+jmp", "bare", "2-4-2", "longest", ">12.1", ">7", "zero", "<0.5%", "jmpRec", "jumpmm", "maxmove", "lockIn", "lockOut", "runs", "endAt0"]
    print("%-11s %-4s " % ("design", "tool") + " ".join("%7s" % s for s in short))
    for case, sides in res.items():
        for side, m in sides.items():
            print("%-11s %-4s " % (case, "S" if side == "ours" else "D") + " ".join("%7s" % m.get(k) for k in keys))


if __name__ == "__main__":
    main()
