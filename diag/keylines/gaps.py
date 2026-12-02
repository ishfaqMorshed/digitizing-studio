#!/usr/bin/env python3
"""Gaps between separate gold pieces in the working label map (after the vector round trip).
gaps.py <lab.npy> <colour index>  -> how many pieces, and how far each is from its nearest neighbour;
number of groups if gaps up to G mm are bridged."""
import sys, numpy as np
from scipy import ndimage as ndi
PPM = 16
lab = np.load(sys.argv[1]); ci = int(sys.argv[2])
m = lab == ci
lb, n = ndi.label(m, structure=np.ones((3, 3)))
areas = ndi.sum(m, lb, range(1, n + 1)) / PPM ** 2
print("pieces of colour %d: %d (area>=0.25mm2: %d)" % (ci, n, (areas >= 0.25).sum()))
near = []
for k in range(1, n + 1):
    if areas[k - 1] < 0.25: continue
    d = ndi.distance_transform_edt(lb != k)
    other = (lb > 0) & (lb != k) & np.isin(lb, 1 + np.nonzero(areas >= 0.25)[0])
    near.append(d[other].min() / PPM)
near = np.array(near)
print("nearest-neighbour gap mm: median %.2f; <=0.5: %d, <=1.0: %d, <=1.5: %d, <=2.5: %d, of %d" % (np.median(near), (near <= .5).sum(), (near <= 1).sum(), (near <= 1.5).sum(), (near <= 2.5).sum(), len(near)))
big = np.isin(lb, 1 + np.nonzero(areas >= 0.25)[0])
for G in (0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0):
    r = int(round(G / 2 * PPM))
    g = ndi.binary_dilation(big, iterations=r) if r else big
    print("  bridging gaps <= %.1f mm -> %d groups" % (G, ndi.label(g, structure=np.ones((3, 3)))[1]))
