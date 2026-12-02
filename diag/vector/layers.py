"""Per-layer fidelity of vtracer: trace each colour layer exactly as vectorize() does, rasterise the
resulting paths back at SOURCE resolution x S (supersampled), and measure how far the traced edge
strays from the mask edge. Usage: layers.py <case> [key=value vtracer overrides]"""
import sys, re, tempfile, os; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from common import *
import vtracer
from svgelements import SVG, Shape, Path as SvgPath, Move, Line, Close
dg = load()
S = 4
def trace(layer, **kw):
    opts = dict(colormode="binary", mode="spline", filter_speckle=4, corner_threshold=60, length_threshold=4.0,
                max_iterations=10, splice_threshold=45, path_precision=3)
    opts.update(kw)
    d = tempfile.mkdtemp()
    Image.fromarray(np.where(layer, 0, 255).astype(np.uint8)).save(d + "/l.png")
    vtracer.convert_image_to_svg_py(d + "/l.png", d + "/l.svg", **opts)
    return d + "/l.svg"
def raster(svgpath, shape, S=S):
    svg = SVG.parse(svgpath)
    out = np.zeros((shape[0]*S, shape[1]*S), np.uint8)
    nseg = 0
    for e in svg.elements():
        if not isinstance(e, Shape): continue
        sp = e if isinstance(e, SvgPath) else SvgPath(e)
        rings = []
        for sub in sp.as_subpaths():
            pts = []
            for seg in sub:
                if isinstance(seg, Move): continue
                nseg += 1
                if not pts and seg.start is not None: pts.append((seg.start.x, seg.start.y))
                if isinstance(seg, (Line, Close)): pts.append((seg.end.x, seg.end.y))
                else: pts.extend(map(tuple, seg.npoint(np.linspace(0, 1, 33)[1:])))
            if len(pts) >= 3: rings.append(np.array(pts, float))
        # pixel (i,j) of the source covers [j,j+1]x[i,i+1]; supersampled pixel centre c covers coordinate (c+0.5)/S
        cv2.fillPoly(out, [np.round((r*S - 0.5) * 16).astype(np.int32) for r in rings], 1, shift=4)
    return out > 0, nseg
def main():
    name = sys.argv[1]
    kw = {}
    for a in sys.argv[2:]:
        k, v = a.split("="); kw[k] = float(v) if "." in v else (int(v) if v.lstrip("-").isdigit() else v)
    case = CASES[name]
    rgb, alpha = dg.load_image(str(ROOT/case["image"]))
    lab, pal = dg.separate_colours(rgb, alpha)
    ys, xs = np.where(lab != -1); bw = xs.max()-xs.min()+1
    mm = (case.get("width_mm")/bw) if case.get("width_mm") else case["height_mm"]/(ys.max()-ys.min()+1)
    if case.get("width_mm") and case.get("height_mm"): mm = min(case["width_mm"]/bw, case["height_mm"]/(ys.max()-ys.min()+1))
    order = sorted((k for k in range(len(pal)) if (lab == k).any()), key=lambda k: -(lab == k).sum())
    rank = np.full(len(pal)+1, -1)
    for r, k in enumerate(order): rank[k] = r
    above = rank[lab]
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
    print("%s: 1 src px = %.4f mm; opts %s" % (name, mm, kw))
    tot_seg = 0
    comp = np.full((lab.shape[0]*S, lab.shape[1]*S), -1, np.int32)
    for r, k in enumerate(order):
        m = lab == k
        layer = m | ((cv2.dilate(m.astype(np.uint8), ker) > 0) & (above > r))
        svgp = trace(layer, **kw)
        ras, nseg = raster(svgp, lab.shape); tot_seg += nseg
        comp[ras] = k
        big = cv2.resize(layer.astype(np.uint8), None, fx=S, fy=S, interpolation=cv2.INTER_NEAREST) > 0
        diff = ras != big
        e = np.zeros(big.shape, bool); e[:, 1:] |= big[:, 1:] != big[:, :-1]; e[1:] |= big[1:] != big[:-1]
        depth = ndi.distance_transform_edt(~e) / S * mm
        lost, gained = (big & ~ras), (~big & ras)
        # components lost entirely
        cc, n = ndi.label(layer, structure=np.ones((3,3)))
        sizes = ndi.sum(layer, cc, range(1, n+1))
        small = cv2.resize(ras.astype(np.uint8), (lab.shape[1], lab.shape[0]), interpolation=cv2.INTER_AREA) > 0
        kept = ndi.sum(small & layer, cc, range(1, n+1))
        gone = [(int(s), s*mm*mm) for s, kp in zip(sizes, kept) if kp == 0]
        print("  layer %d rgb %-14s area %8.1f mm2  segs %5d  lost %6.2f gained %6.2f mm2 | dev>0.10mm %6.3f mm2, >0.2 %6.3f, >0.3 %6.3f | max dev %.2f mm | comps %d, vanished %d %s" % (
            r, tuple(int(v) for v in np.round(pal[k])), layer.sum()*mm*mm, nseg, lost.sum()/S/S*mm*mm, gained.sum()/S/S*mm*mm,
            (diff & (depth > 0.10)).sum()/S/S*mm*mm, (diff & (depth > 0.2)).sum()/S/S*mm*mm, (diff & (depth > 0.3)).sum()/S/S*mm*mm,
            depth[diff].max() if diff.any() else 0, n, len(gone), ["%.3fmm2" % g[1] for g in gone][:8]))
    # composite vs source labels
    big = cv2.resize(lab.astype(np.int16), None, fx=S, fy=S, interpolation=cv2.INTER_NEAREST).astype(np.int32)
    diff = comp != big
    e = np.zeros(big.shape, bool); e[:, 1:] |= big[:, 1:] != big[:, :-1]; e[1:] |= big[1:] != big[:-1]
    depth = ndi.distance_transform_edt(~e) / S * mm
    n = float((big != -1).sum())
    print("  COMPOSITE vs source labels: differing %.3f%% of design | beyond 0.1mm %.4f%% | 0.2mm %.4f%% | 0.3mm %.4f%% | mean edge shift %.4f mm | max %.2f mm | total segments %d" % (
        100*diff.sum()/n, 100*(diff & (depth > 0.1)).sum()/n, 100*(diff & (depth > 0.2)).sum()/n, 100*(diff & (depth > 0.3)).sum()/n,
        diff.sum()/max(e.sum(), 1)/S*mm, depth[diff].max(), tot_seg))
    for k in order:
        a, b = (big == k).sum()/S/S*mm*mm, (comp == k).sum()/S/S*mm*mm
        print("    colour %-14s src %8.2f vec %8.2f  %+6.2f%%" % (tuple(int(v) for v in np.round(pal[k])), a, b, 100*(b-a)/a))
    return comp, big
if __name__ == "__main__":
    main()
