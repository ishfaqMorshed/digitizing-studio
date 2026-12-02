import sys, importlib.util, json
from pathlib import Path
import numpy as np, cv2
from PIL import Image
from scipy import ndimage as ndi
ROOT = Path(__file__).resolve().parents[2]
def load(engine="engines/baseline"):
    spec = importlib.util.spec_from_file_location("dg_"+engine.replace("/","_").replace("-","_"), ROOT/engine/"digitize.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
CASES = {c["name"]: c for c in json.loads((ROOT/"bench_ref/cases.json").read_text())}
def colourise(lab, pal, bg=(221,221,221)):
    cols = np.array([bg] + [tuple(int(round(v)) for v in c) for c in pal], np.uint8)
    return cols[lab + 1]

def svg_frame(path, width_mm, height_mm, PPM=16):
    """Replicates the frame maths of read_svg: returns (x0, y0, k, pad_px) so that
    work_px = (src_px - [x0,y0]) * k + pad_px."""
    from svgelements import SVG, Shape, Path as SvgPath, Move, Line, Close
    svg = SVG.parse(str(path), ppi=25.4)
    allp = []
    for e in svg.elements():
        if not isinstance(e, Shape): continue
        sp = e if isinstance(e, SvgPath) else SvgPath(e)
        for sub in sp.as_subpaths():
            pts = []
            for seg in sub:
                if isinstance(seg, Move): continue
                if not pts and seg.start is not None: pts.append((seg.start.x, seg.start.y))
                if isinstance(seg, (Line, Close)): pts.append((seg.end.x, seg.end.y))
                else:
                    ctrl = [seg.start] + [getattr(seg, a) for a in ("control","control1","control2") if hasattr(seg, a)] + [seg.end]
                    n = int(np.clip(sum(abs(b - a) for a, b in zip(ctrl, ctrl[1:])) / 2 + 2, 4, 48))
                    pts.extend(map(tuple, seg.npoint(np.linspace(0, 1, n + 1)[1:])))
            if len(pts) >= 2: allp.append(np.array(pts, float))
    allp = np.vstack(allp)
    (x0, y0), (x1, y1) = allp.min(axis=0), allp.max(axis=0)
    if width_mm and height_mm: mm = min(width_mm/(x1-x0), height_mm/(y1-y0))
    else: mm = width_mm/(x1-x0) if width_mm else height_mm/(y1-y0)
    import re as _re
    head = Path(path).read_text()[:600]
    wmm = float(_re.search(r'width="([0-9.]+)mm"', head).group(1)); vbw = float(_re.search(r'viewBox="0 0 (\d+) (\d+)"', head).group(1))
    u = wmm / vbw                                   # svg user units (mm) per source pixel
    return x0, y0, mm*PPM, 2.0*PPM, u

def warp_to_work(img, frame, shape, interp=cv2.INTER_LINEAR, border=255):
    """Warp a source-resolution image into the work frame. Source pixel i covers [i, i+1) in the
    SVG coordinate system (vtracer convention), work pixel j is sampled at its integer coordinate
    (cv2.fillPoly convention)."""
    x0, y0, k, pad, u = frame
    # work = (src_coord*u - x0)*k + pad ; src_coord = src_index + 0.5 for pixel centres
    M = np.array([[k*u, 0, (0.5*u - x0)*k + pad], [0, k*u, (0.5*u - y0)*k + pad]], np.float64)
    return cv2.warpAffine(img, M, (shape[1], shape[0]), flags=interp, borderMode=cv2.BORDER_CONSTANT, borderValue=border)

def labels_to_work(lab, ncol, frame, shape):
    """Source label map (with -1 bg) -> work frame, by per-colour bilinear coverage + argmax."""
    stack = [warp_to_work((lab == k).astype(np.float32), frame, shape, cv2.INTER_LINEAR, 1.0 if k == -1 else 0.0) for k in [-1] + list(range(ncol))]
    return np.argmax(np.stack(stack, axis=2), axis=2) - 1

def remap_palette(lab, pal_from, pal_to):
    """Map label indices so they refer to pal_to (nearest colour)."""
    lut = np.array([-1] + [int(np.argmin([np.linalg.norm(np.array(c, float) - np.array(t, float)) for t in pal_to])) for c in pal_from])
    return lut[lab + 1]
