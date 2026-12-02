"""Realistic preview: every stitch drawn as a real, twisted thread (Digitizing Studio copy).

Taken from the team's Embroidery Digitizer (digitizer/trueview.py there), unchanged in its thread model;
app/static/trueview.js draws the same threads live in the app. Notes from the original:

Matched side by side against Hatch Embroidery 4's own renderer on identical stitch
files (Hatch's shell renderer, tiled to full resolution):

- a thread is a little cylinder: dark along both sides, its colour across the body,
  a highlight along the top (light from the top left);
- the thread is made of twisted plies, which show as fine diagonal grooves across
  it - this is what makes tatami read as woven cloth and satin as cord;
- it dives into the cloth at both ends: rounded, tapered and darker there;
- stitches are drawn in sewing order, each over the ones sewn before, with a thin
  contact shadow; no blurry halos, edges stay crisp.

Each stitch is a small sprite (built once per render from a long thread strip, cut to
the stitch's length with a random twist phase) warped onto the canvas.
"""
import math

import cv2
import numpy as np

LIGHT = np.array([-0.6, -0.8])           # light from the top left (unit vector)
THREAD_MM = 0.60    # drawn thread width: plumper than the 0.4 mm spacing, so rows overlap like real thread
DIFF_FLOOR = 0.90   # darkness at the thread's sides (1 = flat)
GROOVE = 0.08       # depth of the twisted-ply grooves
GAIN = 1.40         # overall brightness of the thread colour
PITCH = 0.65        # ply spacing along the thread, x thread width
SLOPE = 0.6         # ply direction: about 60 degrees across the thread, as in Hatch (1/tan(angle))
SPEC = 0.50         # highlight strength
LIFT = 0.16         # dark thread is never pure black (charcoal body, grey sheen)
BULGE = 0.6         # each stitch bows up off the cloth: slope at its ends (Hatch's rounded satin)
LIGHT_Z = 0.75      # how high the light stands (the rest comes from the top left)
ALONG_FLOOR = 0.60  # darkest a stitch end gets


def _strip(W, Lmax, pitch, slope):
    """Shading of a long straight thread, W px wide: (diffuse, specular) arrays [W, Lmax]."""
    y = (np.arange(W, dtype=np.float32) + 0.5) / W * 2 - 1        # -1..1 across the thread
    x = np.arange(Lmax, dtype=np.float32)
    v = y[:, None]
    nz = np.sqrt(np.clip(1 - v * v, 0, 1))                         # cylinder: 1 on top, 0 at the sides
    phase = (x[None, :] + (v + 1) * 0.5 * W * slope) / pitch        # twisted plies: diagonal grooves
    groove = (0.5 + 0.5 * np.cos(2 * np.pi * phase)) ** 1.5         # 1 = ply crest, 0 = groove
    diffuse = (DIFF_FLOOR + (1 - DIFF_FLOOR) * nz) * (1 - GROOVE + GROOVE * groove)
    # highlight a little towards the lit side of the thread, broken up by the plies
    spec = np.exp(-((v + 0.2) ** 2) / 0.22) * groove ** 2          # highlight only on the crests
    return diffuse.astype(np.float32), spec.astype(np.float32)


class Threads:
    """Draws stitches onto a float RGB canvas (H, W, 3) in 0..1."""

    def __init__(self, k, thread_mm=None, seed=7):
        thread_mm = thread_mm or THREAD_MM
        self.k = k                                                  # px per mm
        self.W = max(3, int(round(thread_mm * k)))
        self.pitch = max(2.0, PITCH * self.W)
        self.Lmax = int(14 * k) + 4 * self.W
        self.diffuse, self.spec = _strip(self.W, self.Lmax, self.pitch, SLOPE)
        self.rng = np.random.default_rng(seed)
        cap = self.W / 2.0
        self.cap = cap
        yy = (np.arange(self.W, dtype=np.float32) + 0.5) - self.W / 2.0
        self._yy2 = (yy ** 2)[:, None]
        self.pad = max(1, int(math.ceil(0.7 * self.W)))
        self._cache, self._bases = {}, {}
        self._jit = self.rng.normal(0.0, 1.0, 4096).astype(np.float32)
        self._ji = 0

    def sprite(self, L, var=0, q=0):
        """4-channel sprite for a thread L px long: diffuse, spec, alpha, contact shadow.
        q (-4..4): how much the stitch runs towards the light (its direction . light).
        A stitch bows up off the cloth, so along its length it is lit like a little
        arch: the end facing the light catches it, the far end falls into shade, the
        highlight sits on the top - long satin stitches read as rounded columns.
        Cached by whole-pixel length, twist phase and q, so each is built once."""
        Li = max(2, int(round(L)))
        key = (Li, var % 3, q)
        sp = self._cache.get(key)
        if sp is not None:
            return sp
        W, cap, pad = self.W, self.cap, self.pad
        L = float(Li)
        Lp = Li + 1
        off = (key[1] * 7919) % max(1, self.Lmax - Lp)
        d = self.diffuse[:, off:off + Lp]
        s = self.spec[:, off:off + Lp]
        x = np.arange(Lp, dtype=np.float32) + 0.5
        dx = np.minimum(x, L - x)[None, :]                           # distance to the nearer end
        r2 = np.where(dx < cap, self._yy2 + (cap - dx) ** 2, self._yy2)
        alpha = np.clip(cap + 0.5 - np.sqrt(r2), 0, 1)               # rounded ends
        end = np.clip(dx / (0.8 * W), 0, 1)
        dive = 0.7 + 0.3 * (end * (2 - end))                        # darker right where it enters the cloth
        tt = ((x - L / 2) / max(L / 2, 1.0))[None, :]                 # -1 .. 1 along the stitch
        slope = 2 * BULGE * tt
        nz = 1 / np.sqrt(1 + slope * slope)
        lxy = math.sqrt(max(0.0, 1 - LIGHT_Z ** 2))
        lit = (nz * LIGHT_Z + slope * nz * (q / 4.0) * lxy) / LIGHT_Z     # 1 on the top of the arch
        along = np.clip(lit, ALONG_FLOOR, 1.15)
        glint = np.exp(-((tt - 0.35 * q / 4.0) ** 2) / 0.30)          # highlight on the lit side of the top
        sp = np.zeros((W + 2 * pad, Lp + 2 * pad, 4), np.float32)
        sp[pad:pad + W, pad:pad + Lp, 0] = d * dive * along
        sp[pad:pad + W, pad:pad + Lp, 1] = s * dive * glint
        sp[pad:pad + W, pad:pad + Lp, 2] = alpha
        sp[..., 3] = cv2.GaussianBlur(sp[..., 2], (0, 0), 0.35 * W)  # soft contact shadow round the thread
        self._cache[key] = sp
        return sp

    def draw(self, canvas, a, b, rgb, idx=0, shadow=0.15):
        """One stitch from a to b (px) in colour rgb (0..1 floats); idx = its number
        in the design (sets its twist phase and brightness variation)."""
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy)
        if L < 0.6:
            return
        W = self.W
        ux, uy = dx / L, dy / L
        if L < 0.8 * W:                                             # tiny stitch: a dot of thread
            L = 0.8 * W
        # towards the light (light comes from LIGHT; the arch shades along u)
        q = int(round((ux * LIGHT[0] + uy * LIGHT[1]) * 4))
        sp = self.sprite(L, (idx * 2654435761) >> 7, q)
        # thread facing across the light looks brighter (direction-dependent sheen)
        face = abs(ux * LIGHT[1] - uy * LIGHT[0])
        bright = (0.88 + 0.18 * face) * (1.0 + 0.035 * self._jit[(idx * 40503) % 4096])  # no two stitches lie exactly alike
        H, Wc = canvas.shape[:2]
        hs, ls = sp.shape[0], sp.shape[1]                            # sprite height (across), length (along)
        cx, cy = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        r = (ls + hs) / 2 + 1
        x0, y0 = int(max(0, cx - r)), int(max(0, cy - r))
        x1, y1 = int(min(Wc, cx + r + 1)), int(min(H, cy + r + 1))
        if x1 <= x0 or y1 <= y0:
            return
        # sprite (x along, y across, centred) -> canvas
        M = np.array([[ux, -uy, cx - ux * ls / 2 + uy * hs / 2 - x0],
                      [uy, ux, cy - uy * ls / 2 - ux * hs / 2 - y0]], np.float32)
        w = cv2.warpAffine(sp, M, (x1 - x0, y1 - y0), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
        roi = canvas[y0:y1, x0:x1]
        aa = w[..., 2:3]
        keep = (1.0 - aa) * (1.0 - shadow * w[..., 3:4])
        base = self._base(rgb) * (GAIN * bright)
        roi *= keep
        roi += (w[..., 0:1] * base + (SPEC * bright) * w[..., 1:2]) * aa

    def _base(self, rgb):
        c = self._bases.get(rgb)
        if c is None:
            c = self._bases[rgb] = (LIFT + (1 - LIFT) * np.asarray(rgb, np.float32))[None, None, :]
        return c


def fabric(H, W, base, k, seed=3, y0=0):
    """Plain cloth with a faint weave, float RGB 0..1 (rows y0..y0+H of the picture)."""
    rng = np.random.default_rng(seed + 7919 * y0)
    yy, xx = np.mgrid[y0:y0 + H, 0:W].astype(np.float32)
    p = max(2.0, 0.35 * k)
    weave = np.sin(xx * 2 * np.pi / p) * np.sin(yy * 2 * np.pi / p) * 0.012
    noise = rng.normal(0, 0.008, (H, W)).astype(np.float32)
    img = np.asarray(base, np.float32)[None, None, :] / 255.0 + (weave + noise)[..., None]
    return np.clip(img, 0, 1)


def render_blocks(blocks, k, minx, miny, H, W, cloth=None):
    """blocks: [(rgb 0..255, [polyline mm])] in sewing order -> uint8 RGB array H x W at k px per mm, the design's
    (minx, miny) at pixel (0, 0). cloth: background RGB (None = transparent-looking light grey with no weave)."""
    canvas = (fabric(H, W, cloth, k) if cloth is not None else np.full((H, W, 3), 221 / 255.0, np.float32)).astype(np.float32)
    t = Threads(k)
    idx = 0
    for rgb, sews in blocks:
        c = tuple(v / 255.0 for v in rgb)
        for sw in sews:
            pts = [((x - minx) * k, (y - miny) * k) for x, y in sw]
            for a, b in zip(pts, pts[1:]):
                t.draw(canvas, a, b, c, idx)
                idx += 1
    return (np.clip(canvas, 0, 1) * 255 + 0.5).astype(np.uint8)
