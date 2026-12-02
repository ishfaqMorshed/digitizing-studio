"""Benchmark simulation of a region: top-thread map with bare fabric in blue, plus black-pass stitches."""
import sys, json
sys.path.insert(0, 'diag/outlines')
import numpy as np, bare
from PIL import Image, ImageDraw

def view(outdir, case, box, out, scale=64, draw=None):
    m = bare.maps(outdir, case)
    P = m['ppm']
    x0, y0, x1, y1 = box
    cols = np.array([(221, 221, 221)] + [tuple(c) for c in m['pal']], np.uint8)
    sim = cols[m['top'] + 1].copy()
    sim[m['bare']] = (0, 120, 255)
    crop = sim[int(y0 * P):int(y1 * P), int(x0 * P):int(x1 * P)]
    W, H = int((x1 - x0) * scale), int((y1 - y0) * scale)
    img = Image.fromarray(crop).resize((W, H), Image.NEAREST)
    d = ImageDraw.Draw(img)
    data = json.load(open('%s/%s_stitches.json' % (outdir, case)))
    for pi, c in enumerate(data['colours']):
        if draw is not None and pi not in draw:
            continue
        for b in c['blocks']:
            pts = [((x + m['shift'][0] - x0) * scale, (y + m['shift'][1] - y0) * scale) for x, y in b]
            d.line(pts, fill=(255, 255, 0) if c['name'] == 'black' else (90, 90, 90), width=1)
    img.save(out)

def both(case, box, name, scale=64, draw=None, tag='x-outlines'):
    view('out/bench/baseline', case, box, 'diag/outlines/_a.png', scale, draw)
    view('out/bench/' + tag, case, box, 'diag/outlines/_b.png', scale, draw)
    A = Image.open('diag/outlines/_a.png'); B = Image.open('diag/outlines/_b.png')
    t = Image.new('RGB', (A.width * 2 + 6, A.height), 'white'); t.paste(A, (0, 0)); t.paste(B, (A.width + 6, 0))
    t.save('diag/outlines/sim_%s_%s.png' % (case, name))
