"""Detector measurements on every test image and on degraded copies of the flat logos."""
import sys, io, json, time
import numpy as np, cv2
from PIL import Image
from scipy import ndimage as ndi
sys.path.insert(0, 'engines/paint-colour')
import digitize as dg

def stats(rgb, alpha):
    t = time.time()
    lo = cv2.erode(rgb, np.ones((3, 3), np.uint8)).astype(np.int16)
    hi = cv2.dilate(rgb, np.ones((3, 3), np.uint8)).astype(np.int16)
    flat = (hi - lo).max(axis=2) <= 18
    pal = dg.detect_palette(rgb, flat)
    s = max(1, int(round((rgb.shape[0] * rgb.shape[1] / 1.5e6) ** 0.5)))
    sub, fl, al = rgb[::s, ::s].astype(np.float32), flat[::s, ::s], alpha[::s, ::s]
    d = np.stack([np.linalg.norm(sub - c.astype(np.float32), axis=2) for c in pal], axis=2)
    lab = d.argmin(axis=2)
    dmin = d.min(axis=2)
    bg = al < 0.5
    border = np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])
    vals, counts = np.unique(border, return_counts=True)
    if counts.max() > 0.6 * border.size:
        b = vals[counts.argmax()]
        cc, _ = ndi.label(lab == b)
        edge = np.unique(np.concatenate([cc[0], cc[-1], cc[:, 0], cc[:, -1]]))
        bg |= np.isin(cc, edge[edge > 0])
    design = ~bg
    # extra: how many 4-bit colour bins are needed to hold 90 % of the design
    px = sub[design].astype(np.int64)
    key = (px[:, 0] >> 4) * 256 + (px[:, 1] >> 4) * 16 + (px[:, 2] >> 4)
    cnt = np.sort(np.bincount(key))[::-1]
    bins90 = int(np.searchsorted(np.cumsum(cnt), 0.9 * cnt.sum()) + 1)
    return dict(flat=round(float(fl[design].mean()), 3), fit=round(float((dmin < 30)[design].mean()), 3), npal=len(pal),
                bins90=bins90, secs=round(time.time() - t, 2), size=rgb.shape[:2])

def load_pil(im):
    im = im.convert('RGBA')
    if max(im.size) < 1000:
        f = 1000 / max(im.size)
        im = im.resize((round(im.width * f), round(im.height * f)), Image.LANCZOS)
    a = np.asarray(im).astype(np.float32)
    alpha = a[..., 3:] / 255.0
    rgb = a[..., :3] * alpha + 255.0 * (1 - alpha)
    return rgb.astype(np.uint8), alpha[..., 0]

imgs = ['samples/saints_input.png', 'samples/bull_input.png', 'samples/frog_input.webp', 'diag/scorer/holdout_inputs/saints_rot90.png',
        'diag/scorer/holdout_inputs/saints_half.png', 'diag/scorer/holdout_inputs/saints_jpg75.jpg',
        'samples/muuu_input.png', 'samples/muuu_dog.png', 'samples/muuu_title.png', 'samples/muuu_onwhite.jpg']
for p in imgs:
    print('%-48s' % p, stats(*dg.load_image(p)))
print('--- degraded copies of the flat logos')
for p in imgs[:3]:
    src = Image.open(p).convert('RGBA')
    for px in (600, 400, 250, 150):
        f = px / max(src.size)
        small = src.resize((round(src.width * f), round(src.height * f)), Image.LANCZOS)
        print('%-30s %4d px png   ' % (p, px), stats(*load_pil(small)))
        for q in (75, 40):
            bg = Image.new('RGB', small.size, 'white'); bg.paste(small, mask=small.split()[3])
            buf = io.BytesIO(); bg.save(buf, 'JPEG', quality=q); buf.seek(0)
            print('%-30s %4d px jpg q%d' % (p, px, q), stats(*load_pil(Image.open(buf))))
    for q in (75, 40, 20):
        bg = Image.new('RGB', src.size, 'white'); bg.paste(src, mask=src.split()[3])
        buf = io.BytesIO(); bg.save(buf, 'JPEG', quality=q); buf.seek(0)
        print('%-30s full jpg q%d' % (p, q), stats(*load_pil(Image.open(buf))))
