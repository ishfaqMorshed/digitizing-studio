"""bshapes scratch: write Digitizer's shapes (after its halo and background decisions, before satinize) as an SVG
in mm, so Studio's stage 2 can stitch them.   <ED python> d_to_svg.py fqs tiger"""
import pickle
import sys
sys.dont_write_bytecode = True
import bfront as bf
from digitizer import shapes

for name in sys.argv[1:]:
    res = pickle.load(open(bf.OUT / (name + "_front.pkl"), "rb"))
    regs = sorted(res["pre_letter"], key=lambda r: -r[1].area)
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<svg version="1.1" xmlns="http://www.w3.org/2000/svg" width="%.3fmm" height="%.3fmm" viewBox="0 0 %.3f %.3f">' % (res["w_mm"], res["h_mm"], res["w_mm"], res["h_mm"])]
    n = 0
    for col, poly, kind, width in regs:
        g = shapes.grow(poly, 0.05)                        # back to drawn size (the trace runs through pixel centres)
        for p in shapes._polys(g):
            d = ""
            for ring in [p.exterior] + list(p.interiors):
                pts = list(ring.coords)[:-1]
                d += "M" + " L".join("%.3f %.3f" % (x, y) for x, y in pts) + " Z "
            out.append('<path d="%s" fill="%s" fill-rule="evenodd"/>' % (d.strip(), bf.hexof(res["palette"][col])))
            n += 1
    out.append("</svg>")
    f = bf.OUT / (name + "_digitizer_shapes.svg")
    f.write_text("\n".join(out) + "\n")
    print(f, n, "paths")
