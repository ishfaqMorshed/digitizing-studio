"""Source artwork vs reference vector, label by label, in the 16 px/mm work frame."""
import sys; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from common import *
dg = load()
PPM = dg.PPM
out = ROOT/"diag/vector"
res = {}
for name in ("saints", "bull", "frog"):
    case = CASES[name]
    rgb, alpha = dg.load_image(str(ROOT/case["image"]))
    lab0, pal0 = dg.separate_colours(rgb, alpha)
    vec = ROOT/"bench_ref"/(name + "_vector.svg")
    labv, palv, size = dg.read_svg(vec, case.get("width_mm"), case.get("height_mm"), set())
    frame = svg_frame(vec, case.get("width_mm"), case.get("height_mm"))
    labs = labels_to_work(lab0, len(pal0), frame, labv.shape)
    labs = remap_palette(labs, pal0, palv)
    np.savez_compressed(out/("%s_labels.npz" % name), labs=labs, labv=labv, palv=np.array(palv), frame=np.array(frame))
    srcw = warp_to_work(rgb, frame, labv.shape, cv2.INTER_CUBIC, (255,255,255))
    Image.fromarray(srcw).save(out/("%s_src_work.png" % name))
    Image.fromarray(colourise(labv, palv)).save(out/("%s_vec_work.png" % name))
    Image.fromarray(colourise(labs, palv)).save(out/("%s_srclab_work.png" % name))
    design = (labs != -1) | (labv != -1)
    diff = labs != labv
    # distance of each differing pixel from the nearest edge of the SOURCE label map
    e = np.zeros(labs.shape, bool); e[:, 1:] |= labs[:, 1:] != labs[:, :-1]; e[1:] |= labs[1:] != labs[:-1]
    depth = ndi.distance_transform_edt(~e) / PPM
    n = float((labs != -1).sum())
    print("== %s  size %.1fx%.1f mm  %.3f work px per src px (1 src px = %.4f mm)" % (name, size[0], size[1], frame[2]*frame[4], frame[4]*frame[2]/PPM))
    print("   palette vec:", palv)
    print("   differing px: %.3f%% of design; beyond 0.1mm %.3f%%, 0.2mm %.3f%%, 0.3mm %.3f%%" % (
        100*diff.sum()/n, 100*(diff & (depth > 0.1)).sum()/n, 100*(diff & (depth > 0.2)).sum()/n, 100*(diff & (depth > 0.3)).sum()/n))
    print("   mean edge shift %.3f mm ; p99.5 depth %.2f mm; max %.2f mm" % (diff.sum()/max(e.sum(),1)/PPM, np.percentile(depth[diff], 99.5), depth[diff].max()))
    # per colour: area in source vs vector
    for k, c in enumerate(palv):
        a, b = (labs == k).sum()/PPM**2, (labv == k).sum()/PPM**2
        print("   colour %d %-16s src %8.2f mm2  vec %8.2f mm2  (%+.2f, %+.2f%%)  lost %.2f gained %.2f" % (k, c, a, b, b-a, 100*(b-a)/max(a,1e-9),
              ((labs==k)&(labv!=k)).sum()/PPM**2, ((labs!=k)&(labv==k)).sum()/PPM**2))
    print("   bg: src %.2f vec %.2f" % ((labs==-1).sum()/PPM**2, (labv==-1).sum()/PPM**2))
    # blobs of difference deeper than 0.15 mm
    deep = diff & (depth > 0.15)
    lbl, nn = ndi.label(ndi.binary_dilation(deep, iterations=2) & diff)
    objs = ndi.find_objects(lbl)
    blobs = []
    for i, sl in enumerate(objs, 1):
        m = lbl[sl] == i
        area = m.sum()/PPM**2
        ys, xs = np.nonzero(m)
        cy, cx = ys.mean()+sl[0].start, xs.mean()+sl[1].start
        sv = np.bincount(labs[sl][m] + 1).argmax() - 1; vv = np.bincount(labv[sl][m] + 1).argmax() - 1
        blobs.append((area, depth[sl][m].max(), cx/PPM, cy/PPM, int(sv), int(vv)))
    blobs.sort(reverse=True)
    print("   %d difference blobs deeper than 0.15 mm; top 25 (area mm2, max depth mm, x mm, y mm, src label -> vec label):" % len(blobs))
    for b in blobs[:25]:
        print("     %.3f  %.2f  (%.1f, %.1f)  %d -> %d" % b)
    res[name] = blobs
    # difference picture
    pic = (0.35 * colourise(labs, palv) + 0.65 * 255).astype(np.uint8)
    pic[diff & (depth <= 0.15)] = (255, 170, 0)
    pic[diff & (depth > 0.15)] = (230, 0, 160)
    Image.fromarray(pic).save(out/("%s_srcvec_diff.png" % name))
