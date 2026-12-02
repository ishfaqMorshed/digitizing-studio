"""bshapes scratch: small drawing helpers (label maps, region outlines) -> PNG files under out/h2h/x-bshapes/."""
import pickle
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent.parent.parent
OUT = ROOT / "out" / "h2h" / "x-bshapes"

KIND_COL = {"fill": (60, 60, 200), "satin": (0, 140, 0), "run": (220, 0, 200), "puff": (0, 0, 0)}


def load(name):
    with open(OUT / (name + "_front.pkl"), "rb") as f:
        return pickle.load(f)


def label_png(labels, palette, path, scale=1, bg=(221, 221, 221)):
    img = np.empty(labels.shape + (3,), np.uint8)
    img[:] = bg
    for i, c in enumerate(palette):
        img[labels == i] = c
    if scale != 1:
        img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_NEAREST)
    cv2.imwrite(str(path), img[..., ::-1])
    return img


def draw_regions(canvas, regions, ppm, origin=(0.0, 0.0), by_kind=True, thick=1, color=None):
    """regions: iterable of (colour, poly, kind, ...) in mm; canvas BGR drawn in place."""
    for r in regions:
        poly, kind = r[1], (r[2] if len(r) > 2 else "fill")
        col = color or KIND_COL.get(kind, (0, 0, 0))
        col = (col[2], col[1], col[0])
        for ring in [poly.exterior] + list(poly.interiors):
            pts = (np.asarray(ring.coords) - origin) * ppm
            cv2.polylines(canvas, [np.round(pts * 16).astype(np.int32)], True, col, thick, cv2.LINE_AA, shift=4)
    return canvas


if __name__ == "__main__":
    name = sys.argv[1]
    res = load(name)
    s = int(sys.argv[2]) if len(sys.argv) > 2 else 2
    label_png(res["labels_q"], res["palette"], OUT / (name + "_labels_q.png"), s)
    label_png(res["labels"], res["palette"], OUT / (name + "_labels.png"), s)
    cv2.imwrite(str(OUT / (name + "_work.png")), cv2.resize(res["work"], None, fx=s, fy=s, interpolation=cv2.INTER_NEAREST)[..., ::-1])
    # regions by kind over a pale copy of the label map
    pale = label_png(res["labels"], res["palette"], OUT / (name + "_tmp.png"), s)
    (OUT / (name + "_tmp.png")).unlink()
    pale = (255 - (255 - pale.astype(np.float32)) * 0.35).astype(np.uint8)[..., ::-1].copy()
    draw_regions(pale, res["regions"], 10 * s)
    cv2.imwrite(str(OUT / (name + "_regions.png")), pale)
    print("wrote", OUT / (name + "_labels.png"), OUT / (name + "_regions.png"))
