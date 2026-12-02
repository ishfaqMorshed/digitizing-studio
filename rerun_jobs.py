#!/usr/bin/env python3
"""Re-run every stored job in the Digitizing Studio app with its saved order details (after an engine update).
Usage: python rerun_jobs.py [job id ...]   (all jobs, or only those named; the app must be running on http://127.0.0.1:8765)"""
import json, sys, time, urllib.parse, urllib.request
from pathlib import Path

B = "http://127.0.0.1:8765"
get = lambda u: json.load(urllib.request.urlopen(B + u))
for jd in sorted(Path(__file__).resolve().parent.joinpath("jobs").iterdir()):
    if not (jd / "order.json").exists() or (sys.argv[1:] and jd.name not in sys.argv[1:]):
        continue
    order, job = json.loads((jd / "order.json").read_text()), json.loads((jd / "job.json").read_text())
    form = {k: ("" if v is None else "on" if v is True else "off" if v is False else ",".join(map(str, v)) if isinstance(v, list) else str(v))
            for k, v in order.items() if k != "artwork"}
    form.update(name=job.get("name", ""), client=job.get("client", ""))
    try:
        urllib.request.urlopen(urllib.request.Request(B + "/api/jobs/%s/rerun" % jd.name, data=urllib.parse.urlencode(form).encode(), method="POST"))
    except Exception as e:
        print(jd.name, "re-run refused:", e)
        continue
    for _ in range(180):
        r = get("/api/jobs/" + jd.name)
        if r["job"]["status"] not in ("Processing", "Queued"):
            break
        time.sleep(1)
    res = r.get("result") or {}
    s, e = res.get("sheet", {}), res.get("sheet", {}).get("edge_match", {})
    print("%-14s %-13s stitches %6s  trims %3s  colour changes %s  edge match %s%%  %ss  %s" % (
        r["job"]["name"], r["job"]["status"], s.get("stitches"), s.get("trims"), s.get("colour_changes"),
        e.get("match_within_tolerance_pct"), res.get("seconds"), r["job"].get("error") or ""))
    print("   checks:", ", ".join("%s %s" % (c.get("name"), {True: "ok", False: "FAIL", None: "-"}[c.get("ok")]) for c in res.get("checks", [])))
    print("   order unchanged:", json.loads((jd / "order.json").read_text()) == order)
