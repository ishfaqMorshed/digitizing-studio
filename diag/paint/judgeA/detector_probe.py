#!/usr/bin/env python3
"""Judge A: do the four detectors keep flat logos flat when the file is small, blurred or a JPEG, and do they
still recognise the painted piece when it arrives small?  Makes degraded copies in diag/paint/judgeA/degraded
and calls each prototype's own detector exactly as its digitize() does (load_image, then the detector)."""
import io, sys, json
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import bench
OUT = Path(__file__).resolve().parent / "degraded"
ENG = {n: bench.load_module(ROOT / "engines" / n / "digitize.py", "digitize_" + n.replace("-", "_")) for n in
       ["paint-colour", "paint-flatten", "paint-layers", "paint-lettering"]}

def detect(name, path):
    e = ENG[name]
    rgb, alpha = e.load_image(str(path))
    if name == "paint-colour":
        m = e.paint_measure(rgb, alpha); return bool(m["painted"]), "flat %.3f fit %.3f kept %.3f" % (m["flat"], m["fit"], m["kept"])
    if name == "paint-flatten":
        m = e.paint_measure(rgb, alpha); return bool(m["complex"]), "flat %.3f near %.3f" % (m["flat"], m["near"])
    if name == "paint-layers":
        seen = {}; e.separate_colours(rgb, alpha, seen); p = e.paint_detect(seen)
        return bool(p), "flat %.3f fit %.3f" % (seen.get("flat_share", -1), seen.get("palette_fit", -1))
    on, f, n = e.paint_detect(rgb, alpha); return bool(on), "flat %.3f near %.3f" % (f, n)

def variants(src, tag):
    im = Image.open(src).convert("RGBA")
    out = []
    def save(img, name, **kw):
        p = OUT / name
        if name.endswith(".jpg"):
            bg = Image.new("RGB", img.size, "white"); bg.paste(img, mask=img.split()[3]); bg.save(p, quality=kw.get("q", 75))
        else:
            img.save(p)
        out.append(p)
    for px in (150, 250, 400, 600):
        k = px / max(im.size)
        small = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
        save(small, "%s_%d.png" % (tag, px))
        for q in (75, 40, 20):
            save(small, "%s_%d_q%d.jpg" % (tag, px, q), q=q)
        # the small file blown up again (a customer's 'enlarged' logo): blurry edges everywhere
        big = small.resize((round(small.width * 1200 / px), round(small.height * 1200 / px)), Image.BICUBIC)
        save(big, "%s_%d_up1200.png" % (tag, px))
        save(big, "%s_%d_up1200_q60.jpg" % (tag, px), q=60)
    k = 1000 / max(im.size)
    mid = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    save(mid.filter(ImageFilter.GaussianBlur(2)), "%s_1000_blur2.png" % tag)
    save(mid.filter(ImageFilter.GaussianBlur(4)), "%s_1000_blur4_q60.jpg" % tag, q=60)
    return out

flat = [("saints", ROOT / "samples/saints_input.png"), ("bull", ROOT / "samples/bull_input.png"), ("frog", ROOT / "samples/frog_input.webp")]
paint = [("muuu", ROOT / "samples/muuu_input.png"), ("dog", ROOT / "samples/muuu_dog.png"), ("title", ROOT / "samples/muuu_title.png")]
res = {}
for kind, items in (("FLAT (must stay off)", flat), ("PAINTED (should switch on)", paint)):
    print("\n#####", kind)
    for tag, src in items:
        files = [src] + variants(src, tag)
        for f in files:
            row = []
            for n in ENG:
                try:
                    on, txt = detect(n, f)
                except Exception as ex:
                    on, txt = None, "ERROR %s" % ex
                row.append((n, on, txt))
                res.setdefault(kind, {}).setdefault(n, []).append((f.name, on, txt))
            marks = "  ".join("%s:%s" % (n.replace("paint-", "")[:4], "ON " if on else ("off" if on is False else "ERR")) for n, on, _ in row)
            wrong = any((on is True) for _, on, _ in row) if kind.startswith("FLAT") else any((on is False) for _, on, _ in row)
            if wrong or f == src:
                print("%-34s %s   | %s" % (f.name, marks, " ; ".join("%s %s" % (n.replace("paint-", "")[:4], t) for n, _, t in row)))
print("\n##### totals")
for kind in res:
    for n in res[kind]:
        rows = res[kind][n]
        on = sum(1 for _, o, _ in rows if o)
        print("%-28s %-16s switched on for %d of %d files" % (kind, n, on, len(rows)))
json.dump(res, open(Path(__file__).resolve().parent / "detector_probe.json", "w"), indent=1)
