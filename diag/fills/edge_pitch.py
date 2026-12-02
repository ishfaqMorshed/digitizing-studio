#!/usr/bin/env python3
"""How finely does a tatami fill sample its edge? For the main fill of a DST (first colour block),
find every row turn (needle point where the row direction reverses) and measure the spacing of
consecutive turns on the same side, across the rows.  Usage: edge_pitch.py file.dst [block=0]"""
import sys, math
import numpy as np, pyembroidery as pe
path = sys.argv[1]; blk = int(sys.argv[2]) if len(sys.argv) > 2 else 0
p = pe.read(path)
blocks, cur = [], []
for x, y, c in p.stitches:
    c &= pe.COMMAND_MASK
    if c == pe.STITCH: cur.append((x / 10, y / 10))
    elif c in (pe.COLOR_CHANGE, pe.STOP): blocks.append(cur); cur = []
blocks.append(cur)
a = np.array(blocks[blk])
v = np.diff(a, axis=0); L = np.hypot(v[:, 0], v[:, 1])
long = L > 2.5
ang = np.arctan2(v[long, 1], v[long, 0]) % np.pi
# dominant row direction by length-weighted histogram
h, e = np.histogram(np.degrees(ang), bins=36, range=(0, 180), weights=L[long])
th = math.radians((e[h.argmax()] + e[h.argmax() + 1]) / 2)
u = np.array([math.cos(th), math.sin(th)]); nrm = np.array([-u[1], u[0]])
s = v @ u                                                    # signed advance along the rows
turn = []
for i in range(1, len(v)):
    if abs(s[i - 1]) > 1.0 and abs(s[i]) > 1.0 and s[i - 1] * s[i] < 0 and abs(v[i-1] @ nrm) < 0.6 and abs(v[i] @ nrm) < 0.6:
        turn.append((i, 1 if s[i - 1] > 0 else -1))          # point i is a turn at the +u or -u end
# also turns made of a short edge stitch between two rows: row / short / row
short_turns = 0
for i in range(1, len(v) - 1):
    if L[i] < 1.2 and abs(s[i - 1]) > 1.0 and abs(s[i + 1]) > 1.0 and s[i - 1] * s[i + 1] < 0:
        short_turns += 1
for side in (1, -1):
    idx = [i for i, sd in turn if sd == side]
    q = a[idx] @ nrm
    d = np.abs(np.diff(q)); d = d[(d > 0.05) & (d < 1.5)]
    print("  direct turns on the %s side: %d, spacing across the rows median %.2f mm" % ("+" if side > 0 else "-", len(idx), np.median(d) if len(d) else -1))
print("%s block %d: row direction %.0f deg, %d stitches; turns made with a short stitch along the edge (row, short stitch, row): %d; short-stitch length median %.2f mm"
      % (path.split("/")[-1], blk, math.degrees(th), len(v), short_turns, float(np.median(L[L < 1.2])) if (L < 1.2).any() else 0))
rows_all = [i for i in range(len(v)) if abs(s[i]) > 1.0]
q = np.sort(np.unique(np.round(a[rows_all] @ nrm, 2)))
