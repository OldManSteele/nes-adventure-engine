"""The fire area's Boss, the ember lord (games/mage, task 29.4 first Boss): the sheet games/mage/graphics/fire_warlock.png (Sprite_Definition `fire_warlock`; it was ablaze_mage until the OAM cache slots of R65, 2026-12).
Run from the repository root: .venv/bin/python games/mage_art/make_boss_art.py
16 x 32 pixels a frame, in sprite palette 2 of the Fire area (1 red, 2 orange, 3 yellow). Frames: 0 and 1 the walk (the robe bobs one row, the crown flames flicker), 2 idle, 3 to 5 the death poof.
The figure is drawn as its left half (8 columns) and mirrored, so it is symmetrical. The sprite name (fire_warlock, index 2, OAM cache slot 2, with the goblin and the gnome, never in the boss room) is chosen so that no Sprite drawn with it in the boss room
shares its slot; see the comment of `fire_warlock` in games/mage/config/sprites.yaml.
The generator is separate from make_mage_art.py, which rewrites the whole tileset and every sheet when it runs."""
from pathlib import Path
from PIL import Image
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "games" / "mage" / "graphics" / "fire_warlock.png"
GRAY = [0, 0, 0, 85, 85, 85, 170, 170, 170, 255, 255, 255]
CROWN = [   # rows 0 to 3, the crown of flames: three flickers (left halves)
    ["........", ".....3..", "...3.32.", "..32.322"],
    ["........", "....3...", "..3.323.", "..323322"],
    ["........", ".....3..", "....323.", "..3.3322"],
]
BODY = [    # rows 4 to 31, the hood, the face, the robe (left half); eyes are yellow
    "..222222",
    ".1111111",
    "11111111",
    "11111111",
    "11112222",
    "11112322",
    "11112222",
    "11111222",
    "11111122",
    ".1111111",
    "11111111",
    "11221111",
    "12211111",
    "12211111",
    "12111111",
    "12111122",
    "11111122",
    "11111111",
    "11333333",
    "11111111",
    "11111111",
    "11111111",
    "21111111",
    "21111111",
    "22111111",
    "11111111",
    "11111111",
    "22222222",
]
assert len(BODY) == 28
def mirror(half):
    return [r + r[::-1] for r in half]
def grid(rows):
    return [[0 if c == "." else int(c) for c in r] for r in rows]
def frame(crown, bob):
    rows = mirror(CROWN[crown] + BODY)
    if bob:                                       # the robe rises one row: the hem lifts off the floor
        rows = ["................"] + rows[:-1]
    return grid(rows)
def blobs(size):
    """A flash and smoke centered at the boss's middle, `size` 0 (flash), 1 (ring of puffs), 2 (wisps)."""
    g = [["."] * 16 for _ in range(32)]
    def put(x, y, c):
        if 0 <= x < 16 and 0 <= y < 32:
            g[y][x] = c
    if size == 0:
        for dy in range(-12, 13):
            w = max(0, 7 - abs(dy) // 2)
            for dx in range(-w, w + 1):
                put(8 + dx, 16 + dy, "3" if abs(dx) + abs(dy) // 3 < 4 else "2" if abs(dx) + abs(dy) // 3 < 6 else "1")
    elif size == 1:
        for (cx, cy) in [(8, 6), (8, 26), (2, 16), (13, 16), (4, 9), (12, 9), (4, 23), (12, 23), (8, 16)]:
            for dy, row in enumerate((".22.", "2332", "2322", ".21.")):
                for dx, c in enumerate(row):
                    if c != ".":
                        put(cx - 2 + dx, cy - 2 + dy, c)
    else:
        for (cx, cy) in [(8, 3), (8, 29), (1, 16), (14, 16), (3, 7), (12, 7), (3, 25), (12, 25)]:
            put(cx, cy, "2")
            put(cx + 1, cy, "1")
            put(cx, cy + 1, "1")
    return grid(["".join(r) for r in g])
def sheet():
    frames = [frame(0, False), frame(1, True), frame(2, False), blobs(0), blobs(1), blobs(2)]
    w, h = 16 * len(frames), 32
    im = Image.new("P", (w, h))
    im.putpalette(GRAY + [0] * (768 - len(GRAY)))
    for i, f in enumerate(frames):
        for y, row in enumerate(f):
            for x, v in enumerate(row):
                im.putpixel((i * 16 + x, y), v)
    return im
if __name__ == "__main__":
    sheet().save(OUT)
    print("wrote", OUT)
