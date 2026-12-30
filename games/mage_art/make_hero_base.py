"""Base 16x32 mage sprite (facing right). Writes an index PNG (0 clear, 1 dark blue, 2 light blue, 3 skin)
and a 10x colour preview. Edit ROWS, run: .venv/bin/python games/mage_art/make_hero_base.py"""
from pathlib import Path
from PIL import Image

ROWS = [
"",
"",
"..ll",
".ldl",
".ddll",
"..dddl",
"..ddddl",
"...ddddl",
"...lddddl",
"....lddddl",
"....lddddll",
".....lddddl",
"..llllllllllllll",
".lddddddddddddl.",
"..lllldddlllll..",
"....ldssss",
"....ldsssss",
"....ldssdss",
"....ldsssss",
"....lldsss",
"....lllddll",
"...llddddll",
"..lllddddddl",
"..ldlldddddll",
"..ldlllddddlll",
"..lddllddddllss.",
"..lddlllddddlss.",
"..lddddlllddl",
".lddddddlllddl",
".lddddddddllddl.",
"lddddddddddlddd.",
".lllddddddddlll.",
]
ROWS = ROWS[:31] + ["..dddd...dddd..."]
assert len(ROWS) == 32, len(ROWS)
IDX = {".": 0, "d": 1, "l": 2, "s": 3}
RGB = {0: (0, 0, 0), 1: (0, 0, 168), 2: (92, 148, 252), 3: (252, 188, 148)}
here = Path(__file__).parent
img = Image.new("P", (16, 32))
img.putpalette([0, 0, 0, 85, 85, 85, 170, 170, 170, 255, 255, 255] + [0] * 756)
prev = Image.new("RGB", (16, 32))
for y, r in enumerate(ROWS):
    r = r.ljust(16, ".")
    assert len(r) == 16, (y, r)
    for x, c in enumerate(r):
        img.putpixel((x, y), IDX[c]); prev.putpixel((x, y), RGB[IDX[c]])
img.save(here / "hero_base_16x32.png")
prev.resize((160, 320), Image.NEAREST).save(here / "hero_base_16x32_preview.png")
