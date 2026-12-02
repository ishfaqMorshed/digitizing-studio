"""Small helpers to look inside the two stitch plans in the common frame (mm, frame coordinates)."""
import json
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "out" / "h2h"


def frame(name):
    return json.loads((OUT / "frames" / (name + ".json")).read_text())


def load(name, side):
    """List of dicts: rgb, name, art_rgb, blocks (each an (n,2) array in FRAME mm)."""
    fr = frame(name)
    sc, (sx, sy) = fr["sides"][side]["scale"], fr["sides"][side]["shift"]
    out = []
    for c in json.loads((OUT / side / (name + "_stitches.json")).read_text())["colours"]:
        blocks = [np.array(b, float) * sc + np.array([sx, sy]) for b in c["blocks"] if len(b) > 1]
        out.append({"rgb": c.get("rgb"), "name": c.get("name"), "art_rgb": c.get("art_rgb"), "blocks": blocks})
    return out


def frac(name, fx, fy):
    x0, y0, x1, y1 = frame(name)["ink_box_mm"]
    return x0 + fx * (x1 - x0), y0 + fy * (y1 - y0)


def unfrac(name, X, Y):
    x0, y0, x1, y1 = frame(name)["ink_box_mm"]
    return (X - x0) / (x1 - x0), (Y - y0) / (y1 - y0)


def seglens(b):
    return np.hypot(*np.diff(b, axis=0).T)


def summary(name, side):
    plan = load(name, side)
    print("== %s / %s" % (name, side))
    for i, c in enumerate(plan):
        n = sum(len(b) for b in c["blocks"])
        L = np.concatenate([seglens(b) for b in c["blocks"]]) if c["blocks"] else np.array([0.0])
        pts = np.vstack(c["blocks"])
        print("  pass %d  thread rgb=%s name=%s art_rgb=%s  blocks=%d stitches=%d  median len %.2f  max %.2f  <0.5mm %.1f%%  >7mm %d  box x %.1f..%.1f y %.1f..%.1f" % (
            i, c["rgb"], c["name"], c["art_rgb"], len(c["blocks"]), n, np.median(L), L.max(), 100.0 * (L < 0.5).mean(), int((L > 7).sum()),
            pts[:, 0].min(), pts[:, 0].max(), pts[:, 1].min(), pts[:, 1].max()))
    return plan


if __name__ == "__main__":
    import sys
    for n in sys.argv[1:]:
        summary(n, "ours")
        summary(n, "theirs")
