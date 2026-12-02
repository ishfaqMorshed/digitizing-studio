import sys; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from common import *
V = ROOT/"diag/vector/variants"
im = Image.open(ROOT/"samples/saints_input.png").convert("RGBA")
white = Image.new("RGBA", im.size, (255, 255, 255, 255)); flat = Image.alpha_composite(white, im).convert("RGB")
flat.save(V/"saints_flat.png")                                   # same pixels, no transparency
for q in (95, 85, 75, 50, 30):
    flat.save(V/("saints_jpg%d.jpg" % q), quality=q)
half = im.resize((750, 750), Image.LANCZOS); half.save(V/"saints_half.png")
quarter = im.resize((375, 375), Image.LANCZOS); quarter.save(V/"saints_quarter.png")
flat.resize((750, 750), Image.LANCZOS).save(V/"saints_half_jpg75.jpg", quality=75)
flat.resize((750, 750), Image.LANCZOS).save(V/"saints_half_flat.png")
flat.resize((500, 500), Image.LANCZOS).save(V/"saints_500_jpg80.jpg", quality=80)
import os
for f in sorted(os.listdir(V)): print(f, os.path.getsize(V/f))
