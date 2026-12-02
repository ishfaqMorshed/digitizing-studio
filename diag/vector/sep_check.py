"""Is the label map out of separate_colours faithful to the source pixels (pristine inputs)?"""
import sys; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from common import *
dg = load()
for name in ("saints", "bull", "frog"):
    case = CASES[name]
    rgb, alpha = dg.load_image(str(ROOT/case["image"]))
    lab, pal = dg.separate_colours(rgb, alpha)
    d = np.stack([np.linalg.norm(rgb.astype(np.float32) - c.astype(np.float32), axis=2) for c in pal], axis=2)
    near = d.argmin(axis=2); solid = d.min(axis=2) < 12
    design = lab != -1
    mism = design & solid & (lab != near)
    mm = (case.get("width_mm") or case.get("height_mm")) / (np.ptp(np.nonzero(design.any(0))[0]) + 1 if case.get("width_mm") else np.ptp(np.nonzero(design.any(1))[0]) + 1)
    print("== %s: 1 px = %.4f mm; design px %d; solid-colour px (within 12 RGB of a palette colour) %.1f%%; of those, label differs from nearest colour: %d px (%.4f%%)" % (
        name, mm, design.sum(), 100*(solid & design).sum()/design.sum(), mism.sum(), 100*mism.sum()/max((solid & design).sum(), 1)))
    for k, c in enumerate(pal):
        m = lab == k
        if not m.any(): continue
        cc, n = ndi.label(m, structure=np.ones((3, 3)))
        has_solid = ndi.maximum(solid & m & (near == k), cc, range(1, n+1)) > 0
        sizes = ndi.sum(m, cc, range(1, n+1))
        ph = ~np.asarray(has_solid, bool)
        print("    %-16s %7d px in %4d pieces | phantom pieces (no pixel of the real colour): %4d, %6d px = %.2f mm2, largest %.3f mm2" % (
            tuple(int(v) for v in np.round(c)), m.sum(), n, ph.sum(), sizes[ph].sum(), sizes[ph].sum()*mm*mm, (sizes[ph].max() if ph.any() else 0)*mm*mm))
