"""Reviewer's independent spot checks of qa.py figures. Does NOT import qa.py.
Run from the workspace root:  .venv/bin/python diag/review-scorer/spot.py
Inputs: diag/review-scorer/bench_baseline (my own bench.py re-run of engines/baseline)."""
import json, math, sys
from pathlib import Path
import numpy as np
import cv2
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import bench
ref = bench.load_module(bench.REF / "digitize.py", "digitize_ref")
P = ref.PPM
RUN = ROOT / "diag" / "review-scorer" / "bench_baseline"
cases = {c["name"]: c for c in json.loads((bench.REF / "cases.json").read_text())}


def load(case):
    c = cases[case]
    lab, pal, size = ref.read_svg(bench.REF / (c.get("vector", case) + "_vector.svg"), c.get("width_mm"), c.get("height_mm"), set())
    data = json.loads((RUN / (case + "_stitches.json")).read_text())
    shift = np.array([lab.shape[1] / P / 2 - data["centre"][0], lab.shape[0] / P / 2 - data["centre"][1]])
    return lab, pal, size, data, shift


def my_sim(shape, seq, shift, pal):
    """My own top-thread map, written from the description, not calling bench.simulate."""
    top = np.full(shape, -1, np.int32)
    r = int(0.2 * P)
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    # cv2 ellipse kernel differs slightly from a Euclidean disc; use cv2's so the definition is the benchmark's
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    for c in seq:
        layer = np.zeros(shape, np.uint8)
        for b in c["blocks"]:
            pts = np.round((np.asarray(b, float) + shift) * P).astype(np.int32)
            for p, q in zip(pts[:-1], pts[1:]):
                cv2.line(layer, (int(p[0]), int(p[1])), (int(q[0]), int(q[1])), 1, thickness=2)
        closed = cv2.erode(cv2.dilate(layer, ker), ker)
        k = min(range(len(pal)), key=lambda i: sum((a - b) ** 2 for a, b in zip(pal[i], c["rgb"])))
        top[closed > 0] = k
    return top


print("=== SPOT 1: own thread on top, saints (qa.py: gold 69.5, silver 89.6, black on others 457.8, gold on others 100.3)")
lab, pal, size, data, shift = load("saints")
top = my_sim(lab.shape, data["colours"], shift, pal)
topb = bench.simulate(lab.shape, data["colours"], shift, pal, P)
print("   my sim equals bench.simulate on %.3f %% of pixels" % (100 * (top == topb).mean()))
for k, rgb in enumerate(pal):
    t = lab == k
    print("   #%02x%02x%02x drawn %7.1f mm2  own on top %5.1f %%  thread on other colours %6.1f mm2" % (
        tuple(rgb) + (t.sum() / P ** 2, 100 * (t & (top == k)).sum() / t.sum(), ((top == k) & ~t & (lab != -1)).sum() / P ** 2)))

print("\n=== SPOT 2: real thread cuts from the raw DST bytes (no pyembroidery)")


def raw_dst(path):
    """Decode DST records by hand. -> list of ('S'|'J'|'C'|'E', dx, dy)."""
    b = Path(path).read_bytes()[512:]
    out = []
    for i in range(0, len(b) - 2, 3):
        b0, b1, b2 = b[i], b[i + 1], b[i + 2]
        if b2 == 0xF3:
            out.append(("E", 0, 0)); break
        dx = dy = 0
        for byte, bit, ax, val in ((b0, 0, 'x', 1), (b0, 1, 'x', -1), (b0, 2, 'x', 9), (b0, 3, 'x', -9),
                                   (b0, 7, 'y', 1), (b0, 6, 'y', -1), (b0, 5, 'y', 9), (b0, 4, 'y', -9),
                                   (b1, 0, 'x', 3), (b1, 1, 'x', -3), (b1, 2, 'x', 27), (b1, 3, 'x', -27),
                                   (b1, 7, 'y', 3), (b1, 6, 'y', -3), (b1, 5, 'y', 27), (b1, 4, 'y', -27),
                                   (b2, 2, 'x', 81), (b2, 3, 'x', -81), (b2, 5, 'y', 81), (b2, 4, 'y', -81)):
            if byte >> bit & 1:
                if ax == 'x': dx += val
                else: dy += val
        if b2 & 0xC3 == 0xC3:
            out.append(("C", dx, dy))
        elif b2 & 0x83 == 0x83:
            out.append(("J", dx, dy))
        else:
            out.append(("S", dx, dy))
    return out


def cuts_raw(path, trim_at=3):
    """A cut = the thread is severed after some sewing: either a colour change/end, or a run of
    >= trim_at consecutive jump records (the DST convention for a trim). Each sewn stretch counts once."""
    rec = raw_dst(path)
    cuts = trims = cc = 0
    sewn = False
    jrun = 0
    trimmed_this_gap = False
    for kind, dx, dy in rec:
        if kind == "S":
            sewn = True; jrun = 0; trimmed_this_gap = False
        elif kind == "J":
            jrun += 1
            if jrun == trim_at:
                trims += 1
                if sewn:
                    cuts += 1; sewn = False
        elif kind in ("C", "E"):
            if kind == "C": cc += 1
            if sewn:
                cuts += 1; sewn = False
            jrun = 0
    return dict(records=len(rec), stitches=sum(1 for r in rec if r[0] == "S"), jump_runs_as_trims=trims, colour_changes=cc, real_cuts=cuts)


for label, p in (("baseline saints (qa 135)", RUN / "saints.dst"), ("baseline bull (qa 22)", RUN / "bull.dst"),
                 ("baseline frog (qa 21)", RUN / "frog.dst"), ("baseline bull_cap (qa 19)", RUN / "bull_cap.dst"),
                 ("hand bull (qa 20)", ROOT / "samples/manual_bull/bull_manual.dst")):
    print("   %-28s %s" % (label, cuts_raw(p)))

print("\n=== SPOT 3: pull overshoot per side on the baseline bull, by a different width estimate")
print("   (drawn width = 2 x distance-to-edge of the stitch's own artwork colour at the stitch midpoint, instead of ray casting;")
print("    satin = block-local zigzag test written here: reverses at both ends, neighbours two apart closer than 0.65 mm)")


def satin_rows(case):
    lab, pal, size, data, shift = load(case)
    rows = []
    dts = {}
    for c in data["colours"]:
        for b in c["blocks"]:
            pts = np.asarray(b, float) + shift
            if len(pts) < 6:
                continue
            v = np.diff(pts, axis=0); L = np.hypot(v[:, 0], v[:, 1])
            u = v / np.maximum(L, 1e-9)[:, None]
            for i in range(2, len(L) - 2):
                if L[i] < 0.5: continue
                if (u[i] * u[i - 1]).sum() > -0.75 or (u[i] * u[i + 1]).sum() > -0.75: continue
                if np.hypot(*(pts[i + 2] - pts[i])) > 0.65 or np.hypot(*(pts[i + 1] - pts[i - 1])) > 0.65: continue
                if np.hypot(*(pts[i + 3] - pts[i + 1])) > 0.65 or np.hypot(*(pts[i] - pts[i - 2])) > 0.65: continue
                mid = (pts[i] + pts[i + 1]) / 2
                px = np.round(mid * P).astype(int)
                if not (0 <= px[1] < lab.shape[0] and 0 <= px[0] < lab.shape[1]): continue
                k = lab[px[1], px[0]]
                if k < 0: continue
                # only stitches of the thread whose own colour lies under the midpoint
                kk = min(range(len(pal)), key=lambda j: sum((a - bb) ** 2 for a, bb in zip(pal[j], c["rgb"])))
                if kk != k: continue
                if k not in dts:
                    dts[k] = ndi.distance_transform_edt(lab == k) / P
                # medial estimate: the largest inscribed half-width within 3 px of the midpoint
                y0, x0 = px[1], px[0]
                win = dts[k][max(0, y0 - 3):y0 + 4, max(0, x0 - 3):x0 + 4]
                rows.append((2 * win.max(), L[i], abs((u[i] * (pts[i + 2] - pts[i])).sum())))
    return np.array(rows)


for case, note in (("bull", "qa: +0.23 +0.17 +0.04 +0.24 +0.24 +0.22 +0.20"), ("saints", "qa: +0.26 +0.11 +0.03 +0.39 +0.38 +0.39 +0.40 +0.48"),
                   ("frog", "qa: +0.01 -0.01 -0.01 +0.13 +0.14 +0.13 +0.30 +0.12")):
    r = satin_rows(case)
    line = []
    for lo, hi in [(0.3, 0.7), (0.7, 1.0), (1.0, 1.2), (1.2, 1.5), (1.5, 2.0), (2.0, 3.0), (3.0, 4.5), (4.5, 7.0)]:
        s = r[(r[:, 0] >= lo) & (r[:, 0] < hi)]
        line.append("%+.2f(n=%d)" % (np.median((s[:, 1] - s[:, 0]) / 2), len(s)) if len(s) >= 15 else "n=%d" % len(s))
    print("   %-7s mine: %s" % (case, "  ".join(line)))
    print("   %-7s %s" % ("", note))
