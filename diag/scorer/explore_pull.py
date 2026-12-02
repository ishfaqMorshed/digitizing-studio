"""Scratch: effect of a junction filter on the pull measurement (hand file and baseline)."""
import sys, json
sys.path.insert(0, ".")
import numpy as np, pyembroidery as pe
from scipy import ndimage as ndi
import qa, bench
ref = bench.load_module(bench.REF / "digitize.py", "digitize_ref")
P = ref.PPM

def rows_ext(lab, a, b, col):
    h, w = lab.shape
    d = b - a; L = np.hypot(d[:, 0], d[:, 1]); u = d / np.maximum(L, 1e-9)[:, None]
    mid = (a + b) / 2; px = np.round(mid * P).astype(int)
    ok = (px[:, 0] >= 0) & (px[:, 0] < w) & (px[:, 1] >= 0) & (px[:, 1] < h)
    k = np.full(len(a), -1); k[ok] = lab[px[ok, 1], px[ok, 0]]; ok &= k >= 0
    if col is not None: ok &= k == col
    t = np.arange(0, int(8 * P * 2)) * 0.5 / P
    ext = np.zeros((len(a), 2)); good = ok.copy()
    for s, sgn in enumerate((1.0, -1.0)):
        qx = np.round((mid[:, None, 0] + sgn * u[:, None, 0] * t) * P).astype(int)
        qy = np.round((mid[:, None, 1] + sgn * u[:, None, 1] * t) * P).astype(int)
        inb = (qx >= 0) & (qx < w) & (qy >= 0) & (qy < h)
        inside = np.zeros(qx.shape, bool)
        inside[inb] = lab[qy[inb], qx[inb]] == np.broadcast_to(k[:, None], qx.shape)[inb]
        first = np.argmax(~inside, axis=1); good &= (~inside).any(axis=1); ext[:, s] = t[first]
    # local width from the distance transform of the colour under the midpoint
    dts = {}
    wl = np.zeros(len(a))
    for kk in np.unique(k[good]):
        dts[kk] = ndi.distance_transform_edt(lab == kk) / P
        s = good & (k == kk)
        wl[s] = 2 * dts[kk][px[s, 1], px[s, 0]]
    return ext[good], L[good], wl[good]

def table(ext, L, wl, label):
    drawn = ext.sum(1)
    print(label)
    for name, sel in (("all", np.ones(len(L), bool)), ("drawn <= 1.3*local+0.2", drawn <= 1.3 * wl + 0.2),
                      ("ext ratio <= 2", np.maximum(ext[:, 0], ext[:, 1]) <= 2 * np.minimum(ext[:, 0], ext[:, 1]) + 0.15)):
        out = []
        for lo, hi in qa.PULL_BINS:
            s = sel & (drawn >= lo) & (drawn < hi)
            out.append("%+.2f(%d)" % (np.median((L[s] - drawn[s]) / 2), s.sum()) if s.sum() >= 15 else "n=%d" % s.sum())
        print("   %-26s" % name, "  ".join(out))

lab, pal, _ = ref.read_svg("bench_ref/bull_vector.svg", 67.0, None, set())
# hand
p = pe.read(str(qa.HAND_DST)); ys, xs = np.where(lab != -1)
cx, cy = (xs.min() + xs.max()) / 2 / P, (ys.min() + ys.max()) / 2 / P; bb = p.bounds()
off = np.array([cx - (bb[0] + bb[2]) / 20, cy - (bb[1] + bb[3]) / 20])
A, B, A2, B2 = [], [], [], []; seg = []
def flush():
    if len(seg) >= 4:
        pts = np.array(seg) + off; kind, L = qa.classify(pts)
        adv = np.hypot(*(pts[2:] - pts[:-2]).T); dense = np.zeros(len(L), bool)
        dense[1:-1] = (adv[:-1] <= qa.SATIN_DENSE_MAX_MM) & (adv[1:] <= qa.SATIN_DENSE_MAX_MM)
        A.append(pts[:-1][(kind == 1) & dense]); B.append(pts[1:][(kind == 1) & dense])
        A2.append(pts[:-1][kind == 1]); B2.append(pts[1:][kind == 1])
for x, y, c in p.stitches:
    if c & pe.COMMAND_MASK == pe.STITCH: seg.append((x / 10, y / 10))
    else:
        flush(); seg = [(x / 10, y / 10)] if c & pe.COMMAND_MASK == pe.JUMP else []
flush()
table(*rows_ext(lab, np.concatenate(A2), np.concatenate(B2), None), "HAND all satin (hand_pull.py method)")
table(*rows_ext(lab, np.concatenate(A), np.concatenate(B), None), "HAND dense top satin")
for run, case in (("baseline", "bull"), ("baseline", "saints"), ("x-practice/pull", "bull")):
    c = qa.load_cases()[case]
    lab2, pal2, _ = ref.read_svg(bench.REF / (c.get("vector", case) + "_vector.svg"), c.get("width_mm"), c.get("height_mm"), set())
    data = json.loads(open("out/bench/%s/%s_stitches.json" % (run, case)).read())
    shift = np.array([lab2.shape[1] / P / 2 - data["centre"][0], lab2.shape[0] / P / 2 - data["centre"][1]])
    plan = qa.Plan(data["colours"], shift, pal2)
    sel = (plan.kind == 1) & plan.dense
    table(*rows_ext(lab2, plan.a[sel], plan.b[sel], plan.col[sel]), "%s %s dense top satin, own colour" % (run, case))
    sel = (plan.kind == 1)
    table(*rows_ext(lab2, plan.a[sel], plan.b[sel], None), "%s %s all satin, any colour (hand_pull.py method, from json)" % (run, case))
