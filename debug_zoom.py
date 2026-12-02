"""Close-up of a region: artwork underneath, every stitch of the file drawn on top, per colour block."""
import sys
import numpy as np, cv2
from PIL import Image, ImageDraw
import digitize as d, analyze_dst as A

def zoom(svg, dst, width_mm, box, out, colour_ids=None, scale=40, only=None):
    """box = (x0, y0, x1, y1) as fractions of the design's bounding box."""
    P = d.PPM
    lab, pal, size = d.read_svg(svg, width_mm, None, set())
    ys, xs = np.where(lab != d.BG)
    bx0, by0, bx1, by1 = xs.min() / P, ys.min() / P, xs.max() / P, ys.max() / P
    cx, cy = (bx0 + bx1) / 2, (by0 + by1) / 2
    x0, x1 = bx0 + box[0] * (bx1 - bx0), bx0 + box[2] * (bx1 - bx0)
    y0, y1 = by0 + box[1] * (by1 - by0), by0 + box[3] * (by1 - by0)
    p, blocks = A.load_blocks(dst)
    b = p.bounds(); ox, oy = cx - (b[0] + b[2]) / 20, cy - (b[1] + b[3]) / 20
    cols = np.array([(235, 235, 235)] + [tuple(int(0.45 * v + 0.55 * 255) for v in c) for c in pal], np.uint8)
    art = cols[lab + 1][int(y0 * P):int(y1 * P), int(x0 * P):int(x1 * P)]
    W, H = int((x1 - x0) * scale), int((y1 - y0) * scale)
    img = Image.fromarray(art).resize((W, H), Image.NEAREST); dr = ImageDraw.Draw(img)
    line_cols = [(200, 0, 0), (0, 90, 220), (0, 0, 0), (0, 150, 60), (160, 0, 180)]
    for bi, segs in enumerate(blocks):
        if only is not None and bi not in only:
            continue
        for s in segs:
            pts = [((x + ox - x0) * scale, (y + oy - y0) * scale) for x, y in s]
            dr.line(pts, fill=line_cols[bi % len(line_cols)], width=2)
            for q in pts:
                dr.ellipse((q[0] - 2, q[1] - 2, q[0] + 2, q[1] + 2), fill=line_cols[bi % len(line_cols)])
    img.save(out)
    return img.size

if __name__ == "__main__":
    pass
