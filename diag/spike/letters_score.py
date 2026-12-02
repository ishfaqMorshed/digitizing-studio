"""Lettering scorer for saints, independent of the engine: reads only <out>/saints_stitches.json and
bench_ref, and uses bench.py's own simulation. usage: letters_score.py out/bench/<name> [...]"""
import sys, json, importlib.util
from pathlib import Path
import numpy as np, cv2
from scipy import ndimage as ndi
spec = importlib.util.spec_from_file_location("bench", "bench.py"); bench = importlib.util.module_from_spec(spec); spec.loader.exec_module(bench)
ref = bench.load_module(bench.REF / "digitize.py", "digitize_ref")
P = ref.PPM
case = {c["name"]: c for c in json.load(open("bench_ref/cases.json"))}["saints"]
lab, pal, _ = ref.read_svg(bench.REF / "saints_vector.svg", case["width_mm"], case["height_mm"], set())
idx = lambda rgb: bench.nearest(pal, rgb)
SIL, GOLD, BLK = idx((206, 206, 206)), idx((253, 190, 12)), idx((0, 0, 0))
names = {i: ref.colour_name(q) + "#%02x%02x%02x" % tuple(q) for i, q in enumerate(pal)}
sil = lab == SIL
L, n = ndi.label(sil, structure=np.ones((3, 3)))
sizes = ndi.sum(sil, L, range(1, n + 1)) / P ** 2
letters = [k + 1 for k in range(n) if sizes[k] >= 20]              # the 15 letters
letter_mask = np.isin(L, letters)
holes, nh = ndi.label(ndi.binary_fill_holes(letter_mask) & ~letter_mask)
hsz = ndi.sum(np.ones_like(holes), holes, range(1, nh + 1)) / P ** 2
counters = [k + 1 for k in range(nh) if hsz[k] >= 1.5]
# thin gold near the letters = the keyline
gold = lab == GOLD
k5 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * int(0.6 * P) + 1,) * 2)
thin_gold = gold & ~(cv2.dilate(cv2.morphologyEx(gold.astype(np.uint8), cv2.MORPH_OPEN, k5), k5) > 0)
near_letters = cv2.dilate(letter_mask.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * int(1.2 * P) + 1,) * 2)) > 0
keyline = thin_gold & near_letters

def score(out):
    out = Path(out)
    data = json.loads((out / "saints_stitches.json").read_text())
    seq = data["colours"]
    shift = np.array([lab.shape[1] / P / 2 - data["centre"][0], lab.shape[0] / P / 2 - data["centre"][1]])
    top = bench.simulate(lab.shape, seq, shift, pal, P)
    # pass index of the top thread
    order = np.full(lab.shape, -1, np.int32)
    r = int(0.2 * P); ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    for pi, c in enumerate(seq):
        layer = np.zeros(lab.shape, np.uint8)
        for b in c["blocks"]:
            cv2.polylines(layer, [np.round((np.array(b) + shift) * P).astype(np.int32)], False, 1, thickness=2)
        order[cv2.morphologyEx(layer, cv2.MORPH_CLOSE, ker) > 0] = pi
    res = {}
    a_let = letter_mask.sum() / P ** 2
    res["letter area drawn mm2"] = round(a_let, 1)
    res["letter area with silver on top %"] = round(100 * (letter_mask & (top == SIL)).mean() / letter_mask.mean(), 2)
    lost = letter_mask & (top != SIL)
    res["letter area lost to (mm2)"] = {(names[k] if k >= 0 else "bare"): round(float((lost & (top == k)).sum()) / P ** 2, 1) for k in np.unique(top[lost])}
    spill = (top == SIL) & ~sil
    res["silver thread outside drawn silver mm2"] = round(float(spill.sum()) / P ** 2, 1)
    res["  of which on black / gold artwork mm2"] = [round(float((spill & (lab == BLK)).sum()) / P ** 2, 1), round(float((spill & (lab == GOLD)).sum()) / P ** 2, 1)]
    # who draws the silver|black edge: the thread stitched later at the edge
    own = tot = 0
    for dy, dx in ((0, 1), (1, 0)):
        A, B = lab[:lab.shape[0] - dy, :lab.shape[1] - dx], lab[dy:, dx:]
        for a_is_sil in (True, False):
            m = ((A == SIL) & (B == BLK)) if a_is_sil else ((A == BLK) & (B == SIL))
            ys, xs = np.nonzero(m)
            sy, sx = (ys, xs) if a_is_sil else (ys + dy, xs + dx)
            by, bx = (ys + dy, xs + dx) if a_is_sil else (ys, xs)
            keep = letter_mask[sy, sx]
            sy, sx, by, bx = sy[keep], sx[keep], by[keep], bx[keep]
            # look 0.25 mm to each side of the edge
            oy, ox = (sy - by), (sx - bx)
            d = int(0.25 * P)
            s2y, s2x = np.clip(sy + oy * d, 0, lab.shape[0] - 1), np.clip(sx + ox * d, 0, lab.shape[1] - 1)
            b2y, b2x = np.clip(by - oy * d, 0, lab.shape[0] - 1), np.clip(bx - ox * d, 0, lab.shape[1] - 1)
            ok = (top[s2y, s2x] == SIL) & (top[b2y, b2x] == BLK)
            own += int((ok & (order[s2y, s2x] > order[b2y, b2x])).sum()); tot += len(sy)
    res["silver|black edge length mm"] = round(tot / P, 0)
    res["  drawn by the letter's own stitches %"] = round(100 * own / max(tot, 1), 1)
    # counters
    rows = []
    kk = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * int(0.6 * P) + 1,) * 2)
    for h in counters:
        hm = holes == h
        art_open = hm & (lab == BLK)
        zone = cv2.dilate(hm.astype(np.uint8), kk) > 0
        sim_open = zone & (top == BLK)
        ys, xs = np.nonzero(hm)
        rows.append((int(xs.mean() / P), int(ys.mean() / P), float(round(art_open.sum() / P ** 2, 1)), float(round(sim_open.sum() / P ** 2, 1)),
                     int(round(100 * (sim_open.sum() / max(art_open.sum(), 1) - 1)))))
    res["counters (x mm, y mm, drawn black mm2, stitched black mm2, change %)"] = sorted(rows)
    # stitch direction per letter, as seen: angle of the last silver stitch laid over each point
    ang = np.zeros(lab.shape, np.uint8)
    for c in seq:
        if bench.nearest(pal, c["rgb"]) != SIL: continue
        for blk in c["blocks"]:
            a = np.round((np.array(blk) + shift) * P).astype(np.int32)
            for p0, p1 in zip(a[:-1], a[1:]):
                th = (np.degrees(np.arctan2(float(p1[1] - p0[1]), float(p1[0] - p0[0]))) % 180.0)
                cv2.line(ang, (int(p0[0]), int(p0[1])), (int(p1[0]), int(p1[1])), int(th) + 1, thickness=int(0.4 * P))
    coh, main = [], []
    for k in letters:
        v = ang[(L == k) & (top == SIL) & (ang > 0)].astype(float) - 1
        if v.size < 50: coh.append(0.0); continue
        z = np.exp(2j * np.radians(v)).mean()
        coh.append(abs(z)); main.append((np.degrees(np.angle(z)) / 2) % 180)
    res["visible stitch direction per letter: coherence min / median (1 = one direction)"] = [round(min(coh), 2), round(float(np.median(coh)), 2)]
    res["letters with coherence under 0.9"] = int(sum(1 for v in coh if v < 0.9))
    res["main direction of each letter, degrees"] = [int(round(m)) for m in main]
    # keyline
    res["keyline (thin gold by the letters) drawn mm2"] = round(float(keyline.sum()) / P ** 2, 1)
    res["  with gold on top %"] = round(100 * float((keyline & (top == GOLD)).sum()) / max(keyline.sum(), 1), 1)
    und = keyline & (top != GOLD)
    res["  not gold: shows instead (mm2)"] = {(names[k] if k >= 0 else "bare"): round(float((und & (top == k)).sum()) / P ** 2, 1) for k in np.unique(top[und])}
    gsp = (top == GOLD) & ~gold & near_letters
    res["gold thread off the drawn gold, by the letters mm2 (on silver / on black)"] = [round(float((gsp & (lab == SIL)).sum()) / P ** 2, 1), round(float((gsp & (lab == BLK)).sum()) / P ** 2, 1)]
    gb = [b for c in seq if bench.nearest(pal, c["rgb"]) == GOLD for b in c["blocks"]]
    res["gold blocks / of 12 stitches or fewer"] = [len(gb), sum(1 for b in gb if len(b) <= 12)]
    design = lab != -1
    bare = design & (top == -1)
    res["bare fabric by artwork colour mm2"] = {names[k]: round(float((bare & (lab == k)).sum()) / P ** 2, 1) for k in np.unique(lab[bare])}
    res["passes"] = [c["name"] + ":%d blocks" % len(c["blocks"]) for c in seq]
    return res

if __name__ == "__main__":
    print("artwork: %d letters, %d counters, keyline %.1f mm2" % (len(letters), len(counters), keyline.sum() / P ** 2))
    for o in sys.argv[1:]:
        print("\n== " + o)
        for k, v in score(o).items():
            print("  %-70s %s" % (k, v))
