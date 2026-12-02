#!/usr/bin/env python3
"""Where is the design over-built? Thread length per 1 mm cell, split by pass, with the benchmark's
own cell grid and 16 mm/mm2 threshold. Usage: density.py <bench out dir> <case> [png]"""
import sys
from pathlib import Path
import math
import cv2
import numpy as np
from collections import Counter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import zoom


def thread_map(shape, blocks, shift, ppm):
    hh, ww = int(math.ceil(shape[0] / ppm)), int(math.ceil(shape[1] / ppm))
    thread = np.zeros((hh, ww))
    for b in blocks:
        a = np.array(b) + shift
        seg = np.diff(a, axis=0)
        L = np.hypot(seg[:, 0], seg[:, 1])
        for i in np.nonzero(L > 0)[0]:
            n = max(1, int(L[i] / 0.25))
            t = (np.arange(n) + 0.5) / n
            px = a[i, 0] + seg[i, 0] * t; py = a[i, 1] + seg[i, 1] * t
            np.add.at(thread, (np.clip(py.astype(int), 0, hh - 1), np.clip(px.astype(int), 0, ww - 1)), L[i] / n)
    return thread


if __name__ == "__main__":
    outdir, case = sys.argv[1], sys.argv[2]
    lab, pal, seq, shift, ppm = zoom.load_case(outdir, case)
    design = lab != -1
    maps = [thread_map(lab.shape, c["blocks"], shift, ppm) for c in seq]
    total = sum(maps)
    hh, ww = total.shape
    inside = cv2.resize(design.astype(np.float32), (ww, hh), interpolation=cv2.INTER_AREA) > 0.5
    over = inside & (total > 16)
    print("cells inside %d, overbuilt %d (%.2f%%), median %.1f, p99 %.1f, max %.1f" % (inside.sum(), over.sum(), 100 * over.sum() / inside.sum(),
          np.median(total[inside]), np.percentile(total[inside], 99), total[inside].max()))
    for n, (c, m) in enumerate(zip(seq, maps)):
        act = inside & (m > 1.0)
        print("  pass %d %-8s %s: covers %4d cells, median thread where present %.1f mm/mm2, p90 %.1f, total thread %.0f mm"
              % (n, c["name"], c["rgb"], act.sum(), np.median(m[act]) if act.any() else 0, np.percentile(m[act], 90) if act.any() else 0, m.sum()))
    # which combination of passes makes the overbuilt cells
    combo = Counter()
    nl = Counter()
    for y, x in zip(*np.nonzero(over)):
        key = tuple(n for n, m in enumerate(maps) if m[y, x] > 2.0)
        combo[key] += 1
        nl[len(key)] += 1
    print("overbuilt cells by number of passes with >2 mm thread in the cell:", dict(sorted(nl.items())))
    print("layers in ALL design cells:", dict(sorted(Counter(int(sum(m[y, x] > 2.0 for m in maps)) for y, x in zip(*np.nonzero(inside))).items())))
    for key, cnt in combo.most_common(12):
        print("  %4d cells: %s" % (cnt, " + ".join("%d:%s" % (n, seq[n]["name"]) for n in key)))
    # single-pass overbuild: cells where one pass alone exceeds 12
    for n, (c, m) in enumerate(zip(seq, maps)):
        print("  pass %d alone >10 mm/mm2 in %d cells, >16 in %d cells" % (n, (inside & (m > 10)).sum(), (inside & (m > 16)).sum()))
    if len(sys.argv) > 3:
        s = 12
        img = np.zeros((hh, ww, 3), np.uint8) + 235
        v = np.clip(total / 24.0, 0, 1)
        img[inside] = np.stack([255 * v, 200 * (1 - v), 80 * (1 - v)], axis=-1)[inside].astype(np.uint8)
        img[over] = (160, 0, 200)
        cv2.imwrite(sys.argv[3], cv2.resize(img[:, :, ::-1], (ww * s, hh * s), interpolation=cv2.INTER_NEAREST))
