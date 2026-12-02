"""Every 'same ink or a second ink?' question detect_palette asks, with the numbers behind the answer.
It re-runs the engine's own loop step by step (same constants, same helpers) and checks that it ends with the
same palette as the engine (prints MISMATCH otherwise).
    valley_trace.py <engine> <image> [...]          one line per question
    valley_trace.py <engine> --margins              over the whole corpus: how close the answers come to each limit
Per question: first bin of the entry, the new bin, RGB step (the smaller of: from the first bin, from the entry's
running mean), whether both are near black, the half-way ratio (shown even when the step or the darkness rule
decided, for information), and the decision."""
import sys, json
sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent))
import fx
import numpy as np


def trace(dg, path, merge_dist=30, max_colors=12):
    rgb, alpha = dg.load_image(str(fx.ROOT/path)); flat = fx.flat_mask(rgb)
    px = rgb[flat].astype(np.int64)
    key = (px[:, 0] >> 4) * 256 + (px[:, 1] >> 4) * 16 + (px[:, 2] >> 4)
    uniq, inv, cnt = np.unique(key, return_inverse=True, return_counts=True)
    cents = np.stack([np.bincount(inv, weights=px[:, i]) for i in range(3)], axis=1) / cnt[:, None]
    min_count = max(40, int(1e-4 * rgb.shape[0] * rgb.shape[1]))
    hist = dg._flat_histogram(px); pal, log = [], []
    for i in np.argsort(-cnt):
        if cnt[i] < min_count: break
        c = cents[i]
        near = sorted((p for p in pal if np.linalg.norm(p[0] - c) < merge_dist), key=lambda p: (p[3], np.linalg.norm(p[0] - c)))
        family = None
        for p in near:
            step = min(np.linalg.norm(p[2] - c), np.linalg.norm(p[0] - c)); dark = max(p[2].max(), c.max()) < dg.VALLEY_DARK
            ratio = dg._valley_ratio(hist, p[2], c) if np.linalg.norm(p[2] - c) > 0 else 9.9
            row = dict(seed=p[2].copy(), bin=c.copy(), step=float(step), dark=bool(dark), ratio=float(ratio), n=int(cnt[i]))
            log.append(row)
            if step > dg.VALLEY_MIN_STEP and not dark and ratio < dg.VALLEY_RATIO:
                row["why"] = "SPLIT"; family = p[3] if family is None else family; continue
            row["why"] = "merge: step" if step <= dg.VALLEY_MIN_STEP else "merge: dark" if dark else "merge: valley"
            p[0] = (p[0] * p[1] + c * cnt[i]) / (p[1] + cnt[i]); p[1] += cnt[i]; break
        else:
            pal.append([c, cnt[i], c.copy(), len(pal) if family is None else family])
    pal.sort(key=lambda p: -p[1]); mine = np.array([p[0] for p in pal[:max_colors]])
    theirs = dg.detect_palette(rgb, flat)
    return log, mine.shape == theirs.shape and np.allclose(mine, theirs)


def _job(a):
    eng, e = a; dg = fx.load(eng); log, same = trace(dg, e["path"])
    return [dict(set=e["set"], img=e["path"].split("/")[-1], seed=[round(float(v), 1) for v in r["seed"]], bin=[round(float(v), 1) for v in r["bin"]],
                 step=round(r["step"], 1), dark=r["dark"], ratio=round(r["ratio"], 3), why=r["why"], n=r["n"], same=bool(same)) for r in log]


if __name__ == "__main__":
    eng = sys.argv[1]; dg = fx.load(eng)
    if "--margins" not in sys.argv:
        for path in sys.argv[2:]:
            log, same = trace(dg, path)
            print("== %s%s" % (path, "" if same else "   MISMATCH with engine"))
            for r in log:
                if r["ratio"] < 2 or r["why"] == "SPLIT":
                    print("   first bin %-15s new bin %-15s %6d px  step %5.1f %s ratio %6.3f -> %s" % (fx.fmt(r["seed"]), fx.fmt(r["bin"]), r["n"], r["step"], "dark" if r["dark"] else "    ", r["ratio"], r["why"]))
        sys.exit()
    from concurrent.futures import ProcessPoolExecutor
    entries = fx.synth(False) + fx.synth(True) + fx.real(); rows = []
    with ProcessPoolExecutor(max_workers=6) as ex:
        for r in ex.map(_job, [(eng, e) for e in entries], chunksize=2): rows += r
    (fx.HERE/"_valley_trace.json").write_text(json.dumps(rows))
    bad = sorted({r["img"] for r in rows if not r["same"]})
    print("%d images, %d questions; trace and engine agree on every image: %s" % (len(entries), len(rows), "yes" if not bad else "NO: " + ", ".join(bad)))
    split = [r for r in rows if r["why"] == "SPLIT"]; valley = [r for r in rows if r["why"] == "merge: valley"]
    dark = [r for r in rows if r["why"] == "merge: dark"]; step = [r for r in rows if r["why"] == "merge: step"]
    line = lambda r: "   %-9s %-40s %-22s %-22s step %5.1f ratio %6.3f" % (r["set"][:9], r["img"][:40], tuple(r["seed"]), tuple(r["bin"]), r["step"], r["ratio"])
    print("split %d, merged by the valley %d, merged as too close %d, merged as two blacks %d" % (len(split), len(valley), len(step), len(dark)))
    print("VALLEY_RATIO %.2f: splits with the highest half-way ratio" % dg.VALLEY_RATIO)
    for r in sorted(split, key=lambda r: -r["ratio"])[:10]: print(line(r))
    print("VALLEY_RATIO %.2f: merges with the lowest half-way ratio" % dg.VALLEY_RATIO)
    for r in sorted(valley, key=lambda r: r["ratio"])[:12]: print(line(r))
    print("VALLEY_MIN_STEP %d: splits with the smallest step" % dg.VALLEY_MIN_STEP)
    for r in sorted(split, key=lambda r: r["step"])[:12]: print(line(r))
    print("VALLEY_MIN_STEP %d: pairs merged as too close that the valley would have split (ratio under %.2f), largest step first" % (dg.VALLEY_MIN_STEP, dg.VALLEY_RATIO))
    for r in sorted([r for r in step if r["ratio"] < dg.VALLEY_RATIO and not r["dark"]], key=lambda r: -r["step"])[:14]: print(line(r))
    print("VALLEY_DARK %d: pairs merged as two blacks that the valley would have split, brightest first" % dg.VALLEY_DARK)
    for r in sorted([r for r in dark if r["ratio"] < dg.VALLEY_RATIO and r["step"] > dg.VALLEY_MIN_STEP], key=lambda r: -max(max(r["seed"]), max(r["bin"])))[:8]: print(line(r))
    print("VALLEY_DARK %d: darkest pairs that were split (largest channel of the brighter colour)" % dg.VALLEY_DARK)
    for r in sorted(split, key=lambda r: max(max(r["seed"]), max(r["bin"])))[:6]: print(line(r) + "  brightest channel %.0f" % max(max(r["seed"]), max(r["bin"])))
