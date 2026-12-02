"""Vector fidelity against the SOURCE artwork (not against the engine's own vector).  src_truth.py <engine> [<engine> ...]
For each case: run that engine's stage 1 (separate_colours + vectorize), rasterise with read_svg, and compare with the
source label map resampled into the same frame."""
import sys, time; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from common import *
base = load()
for engine in sys.argv[1:]:
    dg = load(engine); P = dg.PPM
    O = ROOT/"diag/vector/truth"/engine.split("/")[-1]; O.mkdir(parents=True, exist_ok=True)
    print("##", engine)
    for name in ("saints", "bull", "frog"):
        case = CASES[name]
        rgb, alpha = base.load_image(str(ROOT/case["image"]))
        lab0, pal0 = base.separate_colours(rgb, alpha)          # the same separation for every engine
        vec = O/(name + "_vector.svg")
        if hasattr(dg, "TRACE_LOG"): dg.TRACE_LOG.clear()
        t0 = time.time(); dg.vectorize(lab0, pal0, vec, case.get("width_mm"), case.get("height_mm")); dt = time.time() - t0
        labv, palv, size = dg.read_svg(vec, case.get("width_mm"), case.get("height_mm"), set())
        frame = list(svg_frame(vec, case.get("width_mm"), case.get("height_mm")))
        import re as _re
        frame[4] = float(_re.search(r'width="([0-9.]+)mm"', vec.read_text()[:600]).group(1)) / lab0.shape[1]   # mm per SOURCE pixel, whatever the viewBox
        labs = remap_palette(labels_to_work(lab0, len(pal0), frame, labv.shape), pal0, palv)
        diff = labs != labv
        e = np.zeros(labs.shape, bool); e[:, 1:] |= labs[:, 1:] != labs[:, :-1]; e[1:] |= labs[1:] != labs[:-1]
        depth = ndi.distance_transform_edt(~e)/P
        n = float((labs != -1).sum())
        holes = (labs != -1) & (labv == -1) & (depth > 0.1)
        print("  %-7s differs %.3f%% | beyond 0.1mm %.3f%% (%.2f mm2) | 0.2mm %.3f%% (%.2f mm2) | 0.3mm %.3f%% | max %.2f mm | fabric holes>0.1mm deep %.2f mm2 | paths %d | %.1fs" % (
            name, 100*diff.sum()/n, 100*(diff & (depth > 0.1)).sum()/n, (diff & (depth > 0.1)).sum()/P**2, 100*(diff & (depth > 0.2)).sum()/n, (diff & (depth > 0.2)).sum()/P**2,
            100*(diff & (depth > 0.3)).sum()/n, depth[diff].max(), holes.sum()/P**2, vec.read_text().count("<path"), dt))
        if hasattr(dg, "TRACE_LOG"):
            print("          layer fits:", [(c, o["mode"] + str(o["splice_threshold"]), d) for c, o, d in dg.TRACE_LOG])
        print("          area vs source: " + "  ".join("%s %+.1f%%" % (tuple(int(v) for v in c), 100*((labv == k).sum() - (labs == k).sum())/max((labs == k).sum(), 1)) for k, c in enumerate(palv)))
        np.savez_compressed(O/(name + "_labels.npz"), labs=labs, labv=labv, palv=np.array(palv))
