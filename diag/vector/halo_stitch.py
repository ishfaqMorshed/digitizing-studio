import sys, json; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from common import *
sys.path.insert(0, str(ROOT)); import bench
from PIL import ImageDraw
P = 16
z = np.load(ROOT/"diag/vector/saints_labels.npz"); lab, labv, pal = z["labs"].astype(np.int32), z["labv"], [tuple(int(v) for v in c) for c in z["palv"]]
x0, y0, x1, y1 = 28, 2, 62, 16
sl = (slice(y0*P, y1*P), slice(x0*P, x1*P))
panels = [("SOURCE labels", colourise(lab, pal)[sl]), ("frozen reference vector", colourise(labv, pal)[sl])]
for d in sys.argv[1:]:
    data = json.loads((ROOT/d/"saints_stitches.json").read_text())
    shift = np.array([lab.shape[1]/P/2 - data["centre"][0], lab.shape[0]/P/2 - data["centre"][1]])
    top = bench.simulate(lab.shape, data["colours"], shift, pal, P)
    reg = np.zeros(lab.shape, bool); reg[sl] = True
    bare = reg & (lab != -1) & (top == -1)
    wrong = reg & (lab != -1) & (top != lab)
    e = np.zeros(lab.shape, bool); e[:, 1:] |= lab[:, 1:] != lab[:, :-1]; e[1:] |= lab[1:] != lab[:-1]
    depth = ndi.distance_transform_edt(~e)/P
    gold_w = []
    print("%-26s halo region (x %d-%d, y %d-%d mm): bare fabric inside artwork %.2f mm2 | wrong thread >0.3mm from an edge %.2f mm2 | gold-on-top area %.1f mm2 (source gold %.1f)" % (
        d.split("/")[-1], x0, x1, y0, y1, bare.sum()/P**2, (wrong & (depth > 0.3)).sum()/P**2, (reg & (top == 3)).sum()/P**2, (reg & (lab == 3)).sum()/P**2))
    pic = colourise(top, pal)[sl].copy(); pic[bare[sl]] = (0, 110, 255)
    panels.append(("stitch-out top thread: " + d.split("/")[-1] + " (blue = bare inside artwork)", pic))
h, w = panels[0][1].shape[:2]; zf = 2
sheet = Image.new("RGB", (2*(w*zf+6), 2*(h*zf+22)), "white"); dr = ImageDraw.Draw(sheet)
for i, (t, im) in enumerate(panels[:4]):
    x, y = (i % 2)*(w*zf+6), (i//2)*(h*zf+22)
    sheet.paste(Image.fromarray(im).resize((w*zf, h*zf), Image.NEAREST), (x, y+22)); dr.text((x+3, y+4), t, fill="black")
sheet.save(ROOT/"diag/vector/halo_stitch.png"); print(sheet.size)
