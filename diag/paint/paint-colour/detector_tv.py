"""Third detector measure: how much of the image's contrast survives a small blur (texture vs edges)."""
import sys, io
import numpy as np, cv2
from PIL import Image
from scipy import ndimage as ndi
sys.path.insert(0, 'engines/paint-colour')
import digitize as dg

def load_pil(im):
    im = im.convert('RGBA')
    if max(im.size) < 1000:
        f = 1000 / max(im.size)
        im = im.resize((round(im.width * f), round(im.height * f)), Image.LANCZOS)
    a = np.asarray(im).astype(np.float32)
    alpha = a[..., 3:] / 255.0
    rgb = a[..., :3] * alpha + 255.0 * (1 - alpha)
    return rgb.astype(np.uint8), alpha[..., 0]

def grad(L):
    gx = cv2.Sobel(L, cv2.CV_32F, 1, 0, ksize=3) / 8.0
    gy = cv2.Sobel(L, cv2.CV_32F, 0, 1, ksize=3) / 8.0
    return np.hypot(gx, gy)

def tv(rgb, alpha):
    L = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
    # design: not the border colour region
    q = (rgb >> 4).astype(np.int32)
    key = q[..., 0] * 256 + q[..., 1] * 16 + q[..., 2]
    border = np.concatenate([key[0], key[-1], key[:, 0], key[:, -1]])
    vals, counts = np.unique(border, return_counts=True)
    bg = alpha < 0.5
    if counts.max() > 0.6 * border.size:
        cc, _ = ndi.label(key == vals[counts.argmax()])
        edge = np.unique(np.concatenate([cc[0], cc[-1], cc[:, 0], cc[:, -1]]))
        bg |= np.isin(cc, edge[edge > 0])
    design = ~bg
    ys, xs = np.nonzero(design)
    D = max(ys.max() - ys.min(), xs.max() - xs.min()) + 1
    g0 = grad(L)
    out = []
    for rel in (0.001, 0.002, 0.004):
        g1 = grad(cv2.GaussianBlur(L, (0, 0), rel * D))
        out.append(round(float(g1[design].sum() / max(g0[design].sum(), 1e-6)), 3))
    # share of gradient energy above a floor, and mean gradient
    return out, D

imgs = ['samples/saints_input.png', 'samples/bull_input.png', 'samples/frog_input.webp',
        'diag/scorer/holdout_inputs/saints_half.png', 'diag/scorer/holdout_inputs/saints_jpg75.jpg',
        'samples/muuu_input.png', 'samples/muuu_dog.png', 'samples/muuu_title.png', 'samples/muuu_onwhite.jpg']
for p in imgs:
    print('%-48s' % p, tv(*dg.load_image(p)))
print('--- painted artwork at lower resolution')
for p in imgs[5:8]:
    src = Image.open(p).convert('RGBA')
    for px in (2000, 1200, 800, 500):
        f = px / max(src.size)
        small = src.resize((round(src.width * f), round(src.height * f)), Image.LANCZOS)
        print('%-30s %4d px png   ' % (p, px), tv(*load_pil(small)))
print('--- degraded copies of the flat logos')
for p in imgs[:3]:
    src = Image.open(p).convert('RGBA')
    for px in (600, 400, 250, 150):
        f = px / max(src.size)
        small = src.resize((round(src.width * f), round(src.height * f)), Image.LANCZOS)
        print('%-30s %4d px png   ' % (p, px), tv(*load_pil(small)))
        for q in (75, 40):
            bg = Image.new('RGB', small.size, 'white'); bg.paste(small, mask=small.split()[3])
            buf = io.BytesIO(); bg.save(buf, 'JPEG', quality=q); buf.seek(0)
            print('%-30s %4d px jpg q%d' % (p, px, q), tv(*load_pil(Image.open(buf))))
