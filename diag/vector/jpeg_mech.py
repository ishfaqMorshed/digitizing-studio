"""Why do thin gold keylines die on JPEG / half-size copies?  Measured on the label map straight out of separate_colours
(before any tracing), with the valley palette so that gold and orange stay apart."""
import sys, io; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from common import *
from skimage.morphology import skeletonize
dg = load("engines/x-vector-valley")
im = Image.open(ROOT/"samples/saints_input.png").convert("RGBA")
flat = Image.alpha_composite(Image.new("RGBA", im.size, (255, 255, 255, 255)), im).convert("RGB")
rgb0, a0 = dg.load_image(str(ROOT/"samples/saints_input.png"))
lab0, pal0 = dg.separate_colours(rgb0, a0)
gi = int(np.argmin([np.linalg.norm(c - np.array([253, 190, 12.])) for c in pal0]))
gold = lab0 == gi
dt = ndi.distance_transform_edt(gold); sk = skeletonize(gold); w = 2*dt - 1
bands = [("1-2px", sk & (w <= 2)), ("3-4px", sk & (w > 2) & (w <= 4)), ("5-8px", sk & (w > 4) & (w <= 8)), (">8px", sk & (w > 8))]
print("pristine gold centreline by width (source px; 1 px = 0.065 mm):", {n: int(m.sum()) for n, m in bands})
def run(tag, img, scale=1.0):
    tmp = ROOT/"diag/vector/variants/_tmp_mech.png"
    if isinstance(img, bytes): tmp = tmp.with_suffix(".jpg"); tmp.write_bytes(img)
    else: img.save(tmp)
    rgb, alpha = dg.load_image(str(tmp))
    lab, pal = dg.separate_colours(rgb, alpha)
    g = [k for k in range(len(pal)) if np.linalg.norm(pal[k] - np.array([253, 190, 12.])) < 20]
    isg = np.isin(lab, g)
    if isg.shape != gold.shape:
        isg = cv2.resize(isg.astype(np.uint8), (gold.shape[1], gold.shape[0]), interpolation=cv2.INTER_NEAREST) > 0
    near = ndi.binary_dilation(isg, iterations=1)
    lo = ndi.minimum_filter(rgb, size=(3, 3, 1)).astype(np.int16); hi = ndi.maximum_filter(rgb, size=(3, 3, 1)).astype(np.int16)
    print("%-34s colours %d | gold centreline still gold: %s | gold area %+.1f%%" % (tag, len(pal), "  ".join("%s %5.1f%%" % (n, 100*near[m].mean()) for n, m in bands), 100*(isg.sum() - gold.sum())/gold.sum()))
def jpg(img, q, sub):
    b = io.BytesIO(); img.save(b, "JPEG", quality=q, subsampling=sub); return b.getvalue()
run("flat PNG (no alpha)", flat)
for q in (95, 85, 75):
    run("JPEG q%d 4:2:0 (PIL default)" % q, jpg(flat, q, 2))
    run("JPEG q%d 4:4:4 (no chroma subsampling)" % q, jpg(flat, q, 0))
run("half size PNG (750 px)", flat.resize((750, 750), Image.LANCZOS))
run("half size JPEG q75 4:2:0", jpg(flat.resize((750, 750), Image.LANCZOS), 75, 2))
run("half size JPEG q75 4:4:4", jpg(flat.resize((750, 750), Image.LANCZOS), 75, 0))
