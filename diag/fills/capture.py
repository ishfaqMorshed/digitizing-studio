#!/usr/bin/env python3
"""Run an engine on a case and capture, per pass, every fill object with its geometry:
  kind 'blob' | 'tatami' | 'stroke', polygon (for fills), raw blocks before linking, plus the
  Router travel runs of each tatami (points + how much lies on rows already stitched).
Saves diag/fills/cap_<engine>_<case>.pkl.   Usage: capture.py <engine dir> <case>"""
import importlib.util, json, pickle, sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]


def capture(engine, case_name):
    engine = Path(engine).resolve()
    spec = importlib.util.spec_from_file_location("digitize_cap", engine / "digitize.py")
    eng = importlib.util.module_from_spec(spec); spec.loader.exec_module(eng)
    passes = []
    st = dict(cur=None, tat=None, depth=0, top=False)
    o_sc, o_tat, o_blob, o_fp, o_route, o_ss = (eng.stitch_colour, eng.tatami, eng.blob_satin, eng.fill_points,
                                                eng.Router.route, eng.stroke_stitches)

    def stitch_colour(comps, later, fab, angle, warnings, name, text_reset=False):
        st["cur"] = dict(name=name, angle=angle, objs=[], comps=[dict(stroke=c["stroke"], area=c["area"], med=c["med"],
                                                                   length=c["length"]) for c in comps], fab=dict(fab))
        passes.append(st["cur"])
        return o_sc(comps, later, fab, angle, warnings, name, text_reset)

    def blob_satin(poly, fab, *extra):
        r = o_blob(poly, fab, *extra)
        if r is not None and st["cur"] is not None:
            st["cur"]["objs"].append(dict(kind="blob", poly=poly.wkb, blocks=[list(b) for b in r], area=poly.area))
        return r

    def tatami(poly, angle, fab):
        outer = st["depth"] == 0
        st["depth"] += 1
        rec = dict(kind="tatami", poly=poly.wkb, angle=angle, area=poly.area, routes=[], fills=[])
        prev, st["tat"] = st["tat"], rec
        r = o_tat(poly, angle, fab)
        st["tat"] = prev
        st["depth"] -= 1
        rec["blocks"] = [list(b) for b in r]
        if st["cur"] is not None:
            st["cur"]["objs"].append(rec)
        return r

    def fill_points(poly, angle, spacing, L, start, router, mark=False):
        rp = eng.affinity.rotate(poly, -angle, origin=(0, 0))
        secs = [s for s in eng.build_sections(eng.row_segments(rp, spacing)) if s]
        st["top"] = mark
        st["infill"] = True
        r = o_fp(poly, angle, spacing, L, start, router, mark)
        st["infill"] = False
        if st["tat"] is not None:
            st["tat"]["fills"].append(dict(top=bool(mark), angle=angle, spacing=spacing, sections=[len(s) for s in secs],
                                           blocks=[list(b) for b in r], n=sum(len(b) for b in r)))
        return r

    def route(self, a, b):
        r = o_route(self, a, b)
        d = eng.dist(a, b)
        if st["tat"] is not None and d >= 0.5:
            rec = dict(a=a, b=b, straight=d, pts=None, on=0.0, length=0.0, top=bool(st["top"]), any_filled=bool(self.filled.any()), infill=bool(st.get("infill")))
            if r is not None:
                pts = [a] + list(r)
                px = self._px(np.array(pts))
                h, w = self.filled.shape
                on = 0.0
                for (p, q), (pp, qq) in zip(zip(pts, pts[1:]), zip(px, px[1:])):
                    n = max(2, int(eng.dist(p, q) * 5))
                    t = np.linspace(0, 1, n)
                    xs = np.clip(np.round(pp[0] + (qq[0] - pp[0]) * t).astype(int), 0, w - 1)
                    ys = np.clip(np.round(pp[1] + (qq[1] - pp[1]) * t).astype(int), 0, h - 1)
                    on += eng.dist(p, q) * float(self.filled[ys, xs].mean())
                rec.update(pts=pts, on=on, length=sum(eng.dist(p, q) for p, q in zip(pts, pts[1:])))
            st["tat"]["routes"].append(rec)
        return r

    def stroke_stitches(mask, dt, fab, as_run, fine=False, min_hw=0.3, off=(0, 0)):
        r = o_ss(mask, dt, fab, as_run, fine, min_hw, off)
        if st["cur"] is not None and r:
            st["cur"]["objs"].append(dict(kind="stroke", blocks=[list(b) for b in r], as_run=as_run, fine=fine))
        return r

    eng.stitch_colour, eng.tatami, eng.blob_satin, eng.fill_points, eng.stroke_stitches = stitch_colour, tatami, blob_satin, fill_points, stroke_stitches
    eng.Router.route = route
    cases = {c["name"]: c for c in json.loads((ROOT / "bench_ref" / "cases.json").read_text())}
    case = cases[case_name]
    outdir = ROOT / "diag" / "fills" / "cap_out" / engine.name
    outdir.mkdir(parents=True, exist_ok=True)
    eng.digitize(str(ROOT / case["image"]), str(outdir / case_name), **case["args"])
    data = json.loads((outdir / (case_name + "_stitches.json")).read_text())
    return dict(passes=passes, centre=data["centre"], colours=data["colours"])


if __name__ == "__main__":
    engine, case_name = sys.argv[1], sys.argv[2]
    res = capture(engine, case_name)
    import os
    tag = Path(engine).name + (("-" + os.environ["XFILLS"].replace(",", "+")) if os.environ.get("XFILLS") else "")
    out = ROOT / "diag" / "fills" / ("cap_%s_%s.pkl" % (tag, case_name))
    pickle.dump(res, open(out, "wb"))
    for n, p in enumerate(res["passes"]):
        kinds = [o["kind"] for o in p["objs"]]
        print(n, p["name"], p["angle"], {k: kinds.count(k) for k in set(kinds)})
    print("saved", out)
