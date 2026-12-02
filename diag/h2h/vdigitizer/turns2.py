#!/usr/bin/env python3
"""vdigitizer: how does a DST turn its fill rows? (second, direction-based reading; my own code)

    .venv/bin/python diag/h2h/vdigitizer/turns2.py <file.dst> ...

Rows are found by direction, not by stitch length. Walk along a run; the row direction d is set by a stitch of 2 mm or more.
Every following stitch is ALONG (cos > 0.7 to d), BACK (cos < -0.7) or ACROSS (anything else: it runs along the edge).
A turn = ALONG ... [ACROSS stitches] ... BACK, where the BACK part again holds a stitch of 2 mm or more, and the two rows lie
less than 0.6 mm apart (a fill, not two satin stitches). Per turn I count the ACROSS stitches (a separate link stitch) and
take the shortest stitch touching the turning point(s).
"""
import sys
from collections import Counter

import numpy as np
import pyembroidery as pe


def runs_of(path):
    pat = pe.read(str(path))
    runs, cur, block = [], [], 0
    for x, y, c in pat.stitches:
        c &= pe.COMMAND_MASK
        if c == pe.STITCH:
            cur.append((x / 10.0, y / 10.0))
            continue
        if len(cur) > 3:
            runs.append((block, np.array(cur)))
        cur = []
        if c in (pe.COLOR_CHANGE, pe.STOP):
            block += 1
    if len(cur) > 3:
        runs.append((block, np.array(cur)))
    return runs


def analyse(path):
    out = []
    for block, p in runs_of(path):
        v = np.diff(p, axis=0)
        L = np.hypot(v[:, 0], v[:, 1])
        ok = L > 1e-6
        u = np.where(ok[:, None], v / np.maximum(L, 1e-9)[:, None], 0.0)
        n = len(L)
        i = 0
        while i < n:
            if L[i] < 2.0:
                i += 1
                continue
            d = u[i]
            j = i + 1
            while j < n and ok[j] and float(u[j] @ d) > 0.7:      # rest of this row
                j += 1
            last = j - 1                                           # last ALONG stitch
            k = j
            while k < n and (not ok[k] or abs(float(u[k] @ d)) <= 0.7) and k - j < 4:   # ACROSS (or zero-length) stitches
                k += 1
            if k < n and float(u[k] @ d) < -0.7:
                m = k
                has_long = False
                while m < n and ok[m] and float(u[m] @ d) < -0.7:
                    has_long |= L[m] >= 2.0
                    m += 1
                # the pass must be a real row both ways (2 or more stitches), which leaves satin zig-zag out
                if has_long and (last - i + 1 >= 2 or m - k >= 2):
                    a, b = p[last + 1], p[k]
                    dd = b - a
                    across = abs(float(dd[0] * -d[1] + dd[1] * d[0]))
                    # distance between the two rows: start of BACK row against the line of the ALONG row
                    q = p[k + 1] - p[last]
                    pitch = abs(float(q[0] * -d[1] + q[1] * d[0]))
                    if pitch < 0.6:
                        touching = [L[last]] + [L[x] for x in range(j, k)] + [L[k]]
                        out.append(dict(block=block, links=k - j, link_len=[float(L[x]) for x in range(j, k)], shortest=float(min(touching)),
                                        pitch=pitch, rows=(last - i + 1, m - k)))
                i = k
            else:
                i = j
    return out


def report(path):
    T = analyse(path)
    print("\n%s   %d fill-row turns" % (path, len(T)))
    for blk in sorted({t["block"] for t in T}) + ["all"]:
        S = [t for t in T if blk == "all" or t["block"] == blk]
        if len(S) < 10:
            continue
        k = Counter(min(t["links"], 2) for t in S)
        sh = np.array([t["shortest"] for t in S])
        ll = np.array([x for t in S for x in t["link_len"]] or [0.0])
        print("   colour block %-3s %4d turns | no link stitch (ONE turning point) %4d = %5.1f %% | one link %4d | more %3d | link length median %.2f mm"
              " | shortest stitch at the turn: under 0.3 mm %4d (%4.1f %%), 0.3-0.5 mm %4d (%4.1f %%) | row pitch median %.2f mm" % (
                  blk, len(S), k[0], 100.0 * k[0] / len(S), k[1], k[2], float(np.median(ll)), int((sh < 0.3).sum()), 100.0 * (sh < 0.3).mean(),
                  int(((sh >= 0.3) & (sh < 0.5)).sum()), 100.0 * ((sh >= 0.3) & (sh < 0.5)).mean(), float(np.median([t["pitch"] for t in S]))))


if __name__ == "__main__":
    for f in sys.argv[1:]:
        report(f)
