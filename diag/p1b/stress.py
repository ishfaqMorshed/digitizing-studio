"""Beyond the brief: the synthetic set at harsher settings (JPEG quality 50 and 30, quarter size, quarter
size JPEG 75).  Same pass rule as synth_test.py.  stress.py <engine> [<engine> ...]"""
import sys, json; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from p1b_common import *
import synth_test as st
S = HERE/"synth"; T = S/"_stress"; T.mkdir(exist_ok=True)
KINDS = ["jpg50", "jpg30", "quarter", "quarter_jpg75"]
for name in st.META:
    im = Image.open(S/(name + ".png")).convert("RGBA")
    flat = Image.alpha_composite(Image.new("RGBA", im.size, (255, 255, 255, 255)), im).convert("RGB")
    flat.save(T/(name + "_jpg50.jpg"), quality=50); flat.save(T/(name + "_jpg30.jpg"), quality=30)
    q = (im.width//4, im.height//4)
    im.resize(q, Image.LANCZOS).save(T/(name + "_quarter.png")); flat.resize(q, Image.LANCZOS).save(T/(name + "_quarter_jpg75.jpg"), quality=75)
SUF = {"jpg50": "_jpg50.jpg", "jpg30": "_jpg30.jpg", "quarter": "_quarter.png", "quarter_jpg75": "_quarter_jpg75.jpg"}
st.S = T                                                    # evaluate() reads images from st.S ...
import shutil
for name in st.META: shutil.copy(S/(name + "_truth.npy"), T/(name + "_truth.npy"))   # ... and the truth beside them
for e in sys.argv[1:]:
    dg = load(e); fails = []
    print("engine %s" % e); print("%-18s %-6s" % ("design", "inks") + "".join("%-15s" % k for k in KINDS))
    for name, meta in st.META.items():
        row = "%-18s %-6d" % (name, meta["expected"])
        for k in KINDS:
            n, why, cols = st.evaluate(dg, name, SUF[k])
            row += "%-15s" % ("%d %s" % (n, "ok" if not why else "FAIL"))
            if why: fails.append((name, k, n, why))
        print(row, flush=True)
    print("%d of %d fail" % (len(fails), len(st.META)*len(KINDS)))
    for name, k, n, why in fails: print("  %-18s %-14s %d colours: %s" % (name, k, n, "; ".join(why)))
