import sys, json
sys.path.insert(0, ".")
import compare_dst as C
for tag, auto in (("baseline", "out/bench/baseline/bull.dst"),
                  ("lettering_bundle", "out/bench/x-lettering/split_ring_blob7_lapclean_pullramp/bull.dst"),
                  ("outlines_all", "out/bench/x-outlines/bull.dst"),
                  ("practice_best", "out/bench/x-practice/best/bull.dst")):
    r = C.compare("bench_ref/bull_vector.svg", "samples/manual_bull/bull_manual.dst", auto, "diag/lead/cmp_%s.png" % tag)
    for k, v in r.items():
        print(tag, "|", k, "|", json.dumps(v))
