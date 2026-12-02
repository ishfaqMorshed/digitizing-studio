"""Fifth patch: every keyline is stitched as a keyline; complex artwork is stitched light to dark."""
from pathlib import Path
f = Path(__file__).resolve().parents[3] / "engines" / "paint-lettering" / "digitize.py"
s = f.read_text()

def rep(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old[:70])
    s = s.replace(old, new, 1)

rep('''            key = bool(thin and (c.get("on_ground") or c.get("keyline")))    # a keyline on a ground (PAINT HOOK 7: or round a free-standing letter): satin or run stretch by stretch
''', '''            key = bool((thin and c.get("on_ground")) or c.get("keyline"))    # a keyline on a ground (PAINT HOOK 7: or round a free-standing letter, whatever its width): satin or run stretch by stretch
''')
rep('''        seq = solids + sorted(lines, key=lambda p: (p[0] in ground_threads, area(p))) + sorted(borders, key=area)
''', '''        seq = solids + sorted(lines, key=lambda p: (p[0] in ground_threads, area(p))) + sorted(borders, key=area)
        if paint and not ground_of:                  # PAINT HOOK 9: complex artwork is stitched light to dark, line work included,
            # so every travel run of a lighter thread can hide under the darker threads that follow
            seq = sorted(solids + lines, key=lambda p: -lum(pal[p[0]])) + sorted(borders, key=area)
''')
f.write_text(s)
print("patched 5")
