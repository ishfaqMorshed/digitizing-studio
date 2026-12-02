#!/usr/bin/env python3
"""The preview picture drawn as real thread (trueview.py: twisted plies, raised satin, shadow), as in the app's
realistic view and in Hatch's TrueView, instead of flat two-tone lines. The stitch plan is not touched.

    .venv/bin/python diag/h2h/lead/make_trueview.py <source digitize.py> <target digitize.py>
"""
import sys
from pathlib import Path

src = Path(sys.argv[1]).read_text()


def rep(old, new, count=1):
    global src
    assert src.count(old) == count, (src.count(old), old[:90])
    src = src.replace(old, new)


rep('''def render_preview(pat, colours, path, scale=14, ss=2, margin=3.0):
    st = np.array(pat.stitches)
    xs, ys = st[:, 0] / 10.0, st[:, 1] / 10.0
    s = scale * ss
    W, H = int((xs.max() - xs.min() + 2 * margin) * s), int((ys.max() - ys.min() + 2 * margin) * s)
    img = Image.new("RGB", (W, H), (221, 221, 221))
    d = ImageDraw.Draw(img)
    ci, prev = 0, None
    w_out, w_in = max(2, round(0.44 * s)), max(1, round(0.26 * s))
    for x, y, cmd in pat.stitches:
        cmd &= pe.COMMAND_MASK
        p = ((x / 10.0 - xs.min() + margin) * s, (y / 10.0 - ys.min() + margin) * s)
        if cmd == pe.STITCH:
            if prev is not None:
                rgb = colours[min(ci, len(colours) - 1)]
                d.line([prev, p], fill=tuple(int(c * 0.80) for c in rgb), width=w_out)
                d.line([prev, p], fill=tuple(min(255, int(c * 0.97 + 8)) for c in rgb), width=w_in)
            prev = p
        else:
            prev = None
            if cmd == pe.COLOR_CHANGE:
                ci += 1
    img = img.resize((W // ss, H // ss), Image.LANCZOS)
    img.save(path)
    return img''', '''def render_preview(pat, colours, path, scale=14, ss=1.5, margin=3.0):
    """The stitch-out as it will look: every stitch a real, twisted thread lying over the ones sewn before it
    (trueview.py, the same thread model as the app's realistic view), drawn at ss times the size and scaled down
    (1.5: smooth thread edges at a third of the time 2 takes; a 30,000-stitch design draws in about 7 s)."""
    import trueview
    st = np.array(pat.stitches)
    xs, ys = st[:, 0] / 10.0, st[:, 1] / 10.0
    s = scale * ss
    W, H = int((xs.max() - xs.min() + 2 * margin) * s), int((ys.max() - ys.min() + 2 * margin) * s)
    blocks, ci, cur = [], 0, None
    for x, y, cmd in pat.stitches:
        cmd &= pe.COMMAND_MASK
        if cmd == pe.STITCH:
            if cur is None:
                cur = []
                blocks.append((colours[min(ci, len(colours) - 1)], [cur]))
            cur.append((x / 10.0, y / 10.0))
        else:
            cur = None
            if cmd == pe.COLOR_CHANGE:
                ci += 1
    img = Image.fromarray(trueview.render_blocks(blocks, s, xs.min() - margin, ys.min() - margin, H, W))
    img = img.resize((int(round(W / ss)), int(round(H / ss))), Image.LANCZOS)
    img.save(path)
    return img''')
Path(sys.argv[2]).parent.mkdir(parents=True, exist_ok=True)
Path(sys.argv[2]).write_text(src)
print("written", sys.argv[2])
