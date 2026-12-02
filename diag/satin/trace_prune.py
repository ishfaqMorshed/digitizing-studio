"""Print every pruning decision of letter_branches for one letter of the saints case at a given size."""
import sys, inspect
sys.path.insert(0, sys.argv[1])
import numpy as np
from scipy import ndimage as ndi
import digitize as d
src = inspect.getsource(d.letter_branches).replace("def letter_branches(m, dt):", "def lb(m, dt):")
src = src.replace("                if L < 1.2 * wb + 0.2 * PPM:\n                    drop.append(tw)",
                  "                if L < 1.2 * wb + 0.2 * PPM:\n                    drop.append(tw); print('  (a) stub', tuple(map(int, tw[0])), tuple(map(int, tw[-1])), L, round(wb,1), 'twigs', len(twigs), 'others', len(others))")
src = src.replace("                        drop.append(tw)\n                elif", "                        drop.append(tw); print('  (b) serif', tuple(map(int, tw[0])), tuple(map(int, tw[-1])), 'L', L, 'lat %.1f fwd %.1f hw %.1f thin %s near %s twigs %d others %d' % (lat, fwd, hw, thin, near, len(twigs), len(others)))\n                elif")
src = src.replace("                    drop.append(tw)                  # a corner spur", "                    drop.append(tw); print('  (c) corner', tuple(map(int, tw[0])), tuple(map(int, tw[-1])), L, round(wb,1))  # a corner spur")
src = src.replace("                for q in pp[:k]:\n                    skel[q] = False", "                print('  wedge cut', tuple(map(int, pp[0])), '->', tuple(map(int, pp[k])), 'k', k, 'of', len(pp), 'body %.1f' % body)\n                for q in pp[:k]:\n                    skel[q] = False")
src = src.replace("        if not drop:\n            break", "        print('iteration: branches', len(branches), 'dropping', len(drop))\n        if not drop:\n            break")
ns = dict(d.__dict__); exec(src, ns)
masks = []
orig = d.letter_satin
def spy(m, fab, off, spacing, facing=None):
    masks.append((m.copy(), off)); return orig(m, fab, off, spacing, facing)
d.letter_satin = spy
W = float(sys.argv[3])
d.digitize("samples/saints_input.png", "out/dev/satin/trace", width_mm=W, height_mm=W, fabric="fleece", bold=0.05, placement="left-chest", machine="Tajima")
m, off = masks[int(sys.argv[2])]
dt = ndi.distance_transform_edt(m)
br = ns["lb"](m, dt)
print("final:", [(tuple(map(int, p[0])), tuple(map(int, p[-1])), len(p)) for p in br])
