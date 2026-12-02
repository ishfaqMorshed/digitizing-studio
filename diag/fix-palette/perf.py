"""Run time of colour separation on inputs a web user can upload: smooth multi-colour gradients, a photo-like
picture, large pictures (the reviewer's files in diag/review-palette/perf/) and the three real sources.
    perf.py <engine> [<engine> ...] [--limit SECONDS]
Prints seconds in detect_palette, in merge_fringe_colours and in separate_colours as a whole, per engine.
With --limit it exits with code 1 when detect_palette or merge_fringe_colours of the LAST engine named takes
longer than that on any input."""
import sys, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent))
import fx
import numpy as np
from scipy import ndimage as ndi
FILES = [("saints 1200 px", "samples/saints_input.png"), ("bull", "samples/bull_input.png"), ("frog", "samples/frog_input.webp"),
         ("plasma 1500 px (smooth colour field)", "diag/review-palette/perf/plasma1500.png"), ("plasma 1500 px JPEG 80", "diag/review-palette/perf/plasma1500.jpg"),
         ("logo on a gradient background 1500 px", "diag/review-palette/perf/logo_on_gradient.png"), ("photo-like 1500 px JPEG 85", "diag/review-palette/perf/photo_like.jpg"),
         ("saints enlarged to 4000 px", "diag/review-palette/perf/saints_4000.png"), ("plasma 3000 px JPEG 85", "diag/review-palette/perf/plasma3000.jpg")]
if __name__ == "__main__":
    args = sys.argv[1:]; limit = None
    if "--limit" in args:
        i = args.index("--limit"); limit = float(args[i + 1]); del args[i:i + 2]
    engines = [(e, fx.load(e)) for e in args]; worst = 0.0
    print("%-40s " % "input" + "".join("%-38s" % (e.split("/")[-1] + ": palette / merge / all, n") for e, _ in engines))
    for name, p in FILES:
        row = "%-40s " % name
        for e, dg in engines:
            rgb, alpha = dg.load_image(str(fx.ROOT/p)); flat = fx.flat_mask(rgb)
            t = time.time(); pal = dg.detect_palette(rgb, flat); t1 = time.time() - t
            d = np.stack([np.linalg.norm(rgb.astype(np.float32) - c.astype(np.float32), axis=2) for c in pal], axis=2)
            lab = d.argmin(axis=2); sure = flat | (d.min(axis=2) < 30)
            idx = ndi.distance_transform_edt(~sure, return_distances=False, return_indices=True); lab = lab[idx[0], idx[1]]
            t = time.time(); lab2, pal2 = dg.merge_fringe_colours(lab, pal); t2 = time.time() - t
            t = time.time(); dg.separate_colours(rgb, alpha); t3 = time.time() - t
            if e == args[-1]: worst = max(worst, t1, t2)
            row += "%-38s" % ("%5.2f / %5.2f / %5.2f s, %d->%d" % (t1, t2, t3, len(pal), len(pal2)))
        print(row, flush=True)
    if limit is not None:
        print("slowest palette or merge step of %s: %.2f s (limit %.1f s): %s" % (args[-1], worst, limit, "ok" if worst <= limit else "TOO SLOW"))
        sys.exit(0 if worst <= limit else 1)
