"""Run the engine on a job and save the artwork map, the simulated top-thread map and the elements (for diagnosis)."""
import json, sys, pickle
import numpy as np
sys.path.insert(0, ".")
import digitize as d
job, outdir = sys.argv[1], sys.argv[2]
orig = d.element_report
def spy(target, sequence, order, seq_tags, pal, thr, *a):
    r = orig(target, sequence, order, seq_tags, pal, thr, *a)
    pickle.dump(dict(target=target, sequence=sequence, order=order, pal=pal, vector=dict(d.VECTOR), els=[{k: v for k, v in e.items() if k in ("m", "sl", "label", "thread", "name", "kind", "new")} for e in d.ELEMENTS]), open(outdir + "/maps.pkl", "wb"))
    return r
d.element_report = spy
o = json.load(open("jobs/%s/order.json" % job))
d.digitize("jobs/%s/%s" % (job, o["artwork"]), outdir + "/design", width_mm=o.get("width_mm"), height_mm=o.get("height_mm"),
           machine=o.get("machine"), software=o.get("software"), fabric=o.get("fabric"), placement=o.get("placement"),
           thread_colours=o.get("thread_colours") or None, text=o.get("text"), bold=o.get("bold") or 0.0,
           base_fill=o.get("base_fill", True))
