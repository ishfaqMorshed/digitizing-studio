"""Histogram of shape sizes per colour in a saved proxy label map: shapes.py tag"""
import sys
import numpy as np
from scipy import ndimage as ndi
tag = sys.argv[1]
lab = np.load('diag/paint/paint-colour/proxy_muuu_127_%s_lab.npy' % tag)
PPM = 16
edges = [0, 1, 2, 4, 8, 16, 50, 1e9]
tot = np.zeros(len(edges) - 1, int)
print('colour   ' + ''.join('%8s' % ('<%g' % e) for e in edges[1:-1]) + '     big   | free-standing')
for k in range(lab.max() + 1):
    cc, n = ndi.label(lab == k, structure=np.ones((3, 3)))
    size = np.bincount(cc.ravel(), minlength=n + 1)[1:] / PPM ** 2
    h = np.histogram(size, edges)[0]
    tot += h
    # free-standing: components whose ring is mostly background
    free = 0
    for i, sl in enumerate(ndi.find_objects(cc), 1):
        sl = tuple(slice(max(0, s.start - 2), s.stop + 2) for s in sl)
        m = cc[sl] == i
        ring = ndi.binary_dilation(m, iterations=2) & ~m
        free += (lab[sl][ring] < 0).mean() > 0.9
    print('%-8d ' % k + ''.join('%8d' % v for v in h) + '   | %d' % free)
print('all      ' + ''.join('%8d' % v for v in tot), ' total', tot.sum())
