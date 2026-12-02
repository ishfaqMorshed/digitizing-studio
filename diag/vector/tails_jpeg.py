"""What does clean_tails remove on a JPEG copy: real keyline or compression fringe? Old rule vs blend rule."""
import sys; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from common import *
old = load("engines/x-vector-valley"); new = load("engines/x-vector"); P = 16
for tag in ("saints_input", "saints_jpg75", "saints_half", "saints_half_jpg75"):
    vec = ROOT/"out/bench/x-vector-variants-valley"/(tag + "_vector.svg")
    if tag == "saints_input": vec = ROOT/"bench_ref/saints_vector.svg"
    lab, pal, _ = old.read_svg(vec, 88, 88, set())
    for name, out in (("old rule", old.clean_tails(lab, len(pal))), ("blend rule", new.clean_tails(lab, len(pal), pal))):
        ch = out != lab
        by = {}
        for k in range(len(pal)):
            a = (ch & (lab == k)).sum()/P**2
            if a > 0.05: by[pal[k]] = round(float(a), 2)
        print("%-18s %-10s removed %.2f mm2: %s" % (tag, name, ch.sum()/P**2, by))
