#!/usr/bin/env python3
"""Editor round trip without the browser: project -> save -> load -> rebuild, then one edit and a rebuild.
<ED python> roundtrip.py <case>   (project file is written under out/h2h/x-vcritic/roundtrip, nothing in the ED folder)"""
import copy, hashlib, json, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "h2h"))
import common
sys.path.insert(0, str(common.ED))
from digitizer import prep, project, threads
from digitizer.pipeline import analyse
out = ROOT / "out" / "h2h" / "x-vcritic" / "roundtrip"
out.mkdir(parents=True, exist_ok=True)
case = common.cases(sys.argv[1])[0]
img = common.image_path(case)
rgb, tr = prep.load(img)
_, _, (iw, ih) = prep.crop_to_content(rgb, tr)
w, h = case.get("width_mm"), case.get("height_mm")
mm = min(w / iw, h / ih) if (w and h) else (w / iw if w else h / ih)
t = case["theirs"]
an = analyse(img, t["placement"], t["machine"], t.get("fabric"), iw * mm, 8)
proj = project.from_analysis(an, img, threads.Charts(out / "thread-charts"))
sig = lambda job: hashlib.md5(json.dumps([[list(map(float, p)) for sw in sews for p in sw] for _, sews in job.blocks]).encode()).hexdigest()[:10]
cache = project.Cache()
t0 = time.time(); job1 = project.build(proj, cache); t1 = time.time() - t0
f = out / (case["name"] + ".edp")
project.save_file(proj, f)
proj2 = project.load_file(f)
t0 = time.time(); job2 = project.build(proj2, project.Cache()); t2 = time.time() - t0
print(case["name"], "objects", len(proj["objects"]), "| first build %.1fs %d stitches %d trims sig %s | after save+load %.1fs %d stitches %d trims sig %s | identical: %s | file %d kB" % (
    t1, job1.stats["stitches"], job1.stats["trims"], sig(job1), t2, job2.stats["stitches"], job2.stats["trims"], sig(job2), sig(job1) == sig(job2), f.stat().st_size // 1024))
print("   object keys:", sorted(proj["objects"][0].keys()))
# one edit: turn the fill angle of the biggest fill object by 30 degrees (or the biggest object if there is no fill)
objs = proj["objects"]
fills = [o for o in objs if o["kind"] == "fill"] or objs
big = max(fills, key=lambda o: job1.objects.get(o["id"], {}).get("stitches", 0))
before = {o["id"]: job1.objects.get(o["id"], {}).get("stitches", 0) for o in objs}
p3 = copy.deepcopy(proj)
o3 = [o for o in p3["objects"] if o["id"] == big["id"]][0]
o3["angle"] = (float(o3.get("angle") or 0) + 30.0) % 180
t0 = time.time(); job3 = project.build(p3, cache); t3 = time.time() - t0
after = {o["id"]: job3.objects.get(o["id"], {}).get("stitches", 0) for o in objs}
changed = [k for k in before if before[k] != after[k]]
print("   edit: object %s (%s, %d stitches) angle +30 -> rebuild with the cache %.1fs, %d stitches %d trims; objects whose stitch count changed: %d of %d %s" % (
    big["id"], big["kind"], before[big["id"]], t3, job3.stats["stitches"], job3.stats["trims"], len(changed), len(objs), changed[:8]))
# second edit: change the same object's kind (fill <-> satin)
p4 = copy.deepcopy(proj)
o4 = [o for o in p4["objects"] if o["id"] == big["id"]][0]
o4["kind"] = "satin" if o4["kind"] == "fill" else "fill"
try:
    t0 = time.time(); job4 = project.build(p4, cache); t4 = time.time() - t0
    after4 = {o["id"]: job4.objects.get(o["id"], {}).get("stitches", 0) for o in objs}
    ch4 = [k for k in before if before[k] != after4[k]]
    print("   edit: object %s kind -> %s: rebuild %.1fs, %d stitches %d trims, objects changed %d, warnings %s" % (big["id"], o4["kind"], t4, job4.stats["stitches"], job4.stats["trims"], len(ch4), [str(w)[:80] for w in job4.warnings[:2]]))
except Exception as e:
    print("   edit kind failed:", type(e).__name__, e)
