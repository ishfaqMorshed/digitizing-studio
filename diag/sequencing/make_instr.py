"""Build an instrumented copy of the baseline engine (behaviour unchanged, records a trace)."""
from pathlib import Path
src = Path("engines/baseline/digitize.py").read_text()
def rep(a, b, count=1):
    global src
    assert src.count(a) == count, (a, src.count(a))
    src = src.replace(a, b)

rep("DEBUG = False\n", "DEBUG = False\nTRACE = {}\n")
# Linker.route: record why it refused
rep("""        c = self.cost[path[:, 0], path[:, 1]]
        if (c >= 1e4).any() or self.own[path[:, 0], path[:, 1]].sum() > self.MAX_OWN_MM * RPPM:
            return None
        line = LineString(np.vstack([[a], path[:, ::-1] / RPPM, [b]])).simplify(0.25)
        if line.length > self.MAX_MM:
            return None
        return run_points(list(line.coords), 2.2)[1:]""",
"""        c = self.cost[path[:, 0], path[:, 1]]
        bad = c >= 1e4
        own_n = int(self.own[path[:, 0], path[:, 1]].sum())
        line = LineString(np.vstack([[a], path[:, ::-1] / RPPM, [b]])).simplify(0.25)
        self.last = dict(forbidden=int(bad.sum()), forb_start=int(bad[:3].sum()), forb_end=int(bad[-3:].sum()),
                         forb_mid=int(bad[3:-3].sum()), own_mm=own_n / RPPM, length=float(line.length), ncell=len(path))
        if (c >= 1e4).any() or self.own[path[:, 0], path[:, 1]].sum() > self.MAX_OWN_MM * RPPM:
            return None
        if line.length > self.MAX_MM:
            return None
        return run_points(list(line.coords), 2.2)[1:]""")
rep("""        if dist(a, b) < 0.3:
            return [b]
        h, w = self.cost.shape""", """        self.last = dict(forbidden=0, forb_start=0, forb_end=0, forb_mid=0, own_mm=0.0, length=dist(a, b), ncell=0)
        if dist(a, b) < 0.3:
            return [b]
        h, w = self.cost.shape""")
rep("""    lk, out = Linker(own, cover), [blocks[0]]
    for b in blocks[1:]:
        link = lk.route(out[-1][-1], b[0])
        if link is None:
            out.append(b)
        else:
            out[-1] = out[-1] + link[:-1] + b
    return out""", """    lk, out = Linker(own, cover), [blocks[0]]
    log = TRACE.setdefault("links", [])
    cur = []
    log.append(cur)
    for b in blocks[1:]:
        a0, b0 = out[-1][-1], b[0]
        link = lk.route(a0, b0)
        cur.append(dict(a=[float(a0[0]), float(a0[1])], b=[float(b0[0]), float(b0[1])], d=dist(a0, b0), linked=link is not None, **lk.last))
        if link is None:
            out.append(b)
        else:
            out[-1] = out[-1] + link[:-1] + b
    return out""")
rep("""    if len(blocks) < 2:
        return blocks
    lk, out""", """    if len(blocks) < 2:
        TRACE.setdefault("links", []).append([])
        return blocks
    lk, out""")
rep("""        items = stitch_colour(pcomps, later, fab, FILL_ANGLES[n % len(FILL_ANGLES)], warnings, name, bool(text))
        blocks, pos = order_items(items, pos)
""", """        items = stitch_colour(pcomps, later, fab, FILL_ANGLES[n % len(FILL_ANGLES)], warnings, name, bool(text))
        TRACE.setdefault("passes", []).append(dict(ci=int(ci), rgb=[int(v) for v in pal[ci]], name=name,
            comps=[dict(stroke=bool(x["stroke"]), outer=bool(x.get("outer", False)), area=float(x["area"]), med=float(x["med"]),
                        length=float(x["length"]), p90=float(x["p90"]),
                        bbox=[x["sl"][1].start / PPM, x["sl"][0].start / PPM, x["sl"][1].stop / PPM, x["sl"][0].stop / PPM]) for x in pcomps],
            items=[[[(float(p[0]), float(p[1])) for p in b] for b in it] for it in items], item_comp=TRACE.pop("item_comp", []),
            cover=cover.copy(), own=pmask[n].copy(), later=later.copy()))
        blocks, pos = order_items(items, pos)
        TRACE["passes"][-1]["ordered"] = [[(float(p[0]), float(p[1])) for p in b] for b in blocks if len(b) > 1]
""")
rep("""        sequence.append((pal[ci], name, [clean_block(b) for b in blocks]))
""", """        sequence.append((pal[ci], name, [clean_block(b) for b in blocks]))
        TRACE["passes"][-1]["final"] = [[(float(p[0]), float(p[1])) for p in b] for b in blocks]
""")
rep("""    centre = (lab.shape[1] / PPM / 2, lab.shape[0] / PPM / 2)
    pat = build_pattern(sequence, centre)""", """    centre = (lab.shape[1] / PPM / 2, lab.shape[0] / PPM / 2)
    TRACE["lab"] = lab.copy(); TRACE["pal"] = [tuple(int(v) for v in c) for c in pal]; TRACE["target"] = target.copy()
    TRACE["outline"] = dict(outline); TRACE["total"] = dict(total)
    pat = build_pattern(sequence, centre)""")
# stitch_colour: items only appended when blocks; record which comp each item came from
rep("""        blocks = [b for b in blocks if len(b) > 1]
        if blocks:
            items.append(blocks)
    return items""", """        blocks = [b for b in blocks if len(b) > 1]
        if blocks:
            items.append(blocks)
            TRACE.setdefault("item_comp", []).append([i for i, cc in enumerate(comps) if cc is c][0])
    return items""")
Path("diag/sequencing/instr/digitize.py").write_text(src)
print("ok")
