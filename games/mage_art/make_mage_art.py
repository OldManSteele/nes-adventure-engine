"""Generates the art of games/mage: castle tiles (blue-gray stone, warm torch), the mage, the goblin and the small sprites.
Run from the repository root: .venv/bin/python games/mage_art/make_mage_art.py
Writes games/mage/graphics/*.png, games/mage/maps/metatiles.png and games/mage/maps/metatiles.tsx, and a preview in build/mage_art/.
Index 0 of every image is transparent (sprites) or the backdrop (tiles); indexes 1 to 3 are the colors of the palette the sprite or metatile uses
(the NES colors are in games/mage/config/areas.yaml; the same numbers are repeated below for the preview)."""
import sys
from math import sin, pi
from pathlib import Path
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parent))
from study_art import STUDY_BG_PAL, study_metatiles, STUDY_NAMES      # task 29.3: the two study rooms (the Area `Study`)

ROOT = Path(__file__).resolve().parents[2]
G = ROOT / "games" / "mage" / "graphics"
M = ROOT / "games" / "mage" / "maps"
PREVIEW = ROOT / "build" / "mage_art"

NES = {0x00: (84, 84, 84), 0x01: (0, 30, 116), 0x02: (8, 16, 144), 0x07: (60, 24, 0), 0x0C: (0, 50, 60), 0x0F: (0, 0, 0),
       0x10: (152, 150, 152), 0x11: (8, 76, 196), 0x12: (48, 50, 236), 0x16: (152, 34, 32), 0x17: (120, 60, 0), 0x1A: (8, 124, 0), 0x1C: (0, 102, 120),
       0x20: (236, 238, 236), 0x21: (76, 154, 236), 0x27: (212, 136, 32), 0x28: (188, 190, 0), 0x2A: (76, 208, 32), 0x2C: (56, 180, 204), 0x30: (236, 238, 236),
       0x31: (168, 204, 236), 0x36: (244, 180, 196), 0x37: (228, 196, 144), 0x38: (204, 210, 120), 0x3C: (160, 214, 228)}
BACKDROP = 0x0F
BG_PAL = [[0x1C, 0x31, 0x20],        # 0: blue-gray stone (solid blocks, arch): shadow, face, highlight
          [0x0C, 0x1C, 0x3C],        # 1: the dark back wall and the columns
          [0x0C, 0x27, 0x38]]        # 2: the accent: the back wall's brick face (so an adornment's cells show flat brick that matches the wall), orange, pale yellow (torches, banners, wood)
SP_PAL = [[0x12, 0x36, 0x30],        # 0: the mage: robe, skin (light pink, 2026-12), white; the arcane missile (skin and white)
          [0x2A, 0x17, 0x38],        # 1: the goblin: green skin, brown clothes, pale
          [0x16, 0x27, 0x38],        # 2: fire: red, orange, yellow
          [0x11, 0x21, 0x30]]        # 3: ice and magic: blue, light blue, white (the frozen fireball uses it too)

GRAY = [0, 0, 0, 85, 85, 85, 170, 170, 170, 255, 255, 255]


def save_idx(grid, path):
    h, w = len(grid), len(grid[0])
    im = Image.new("P", (w, h))
    im.putpalette(GRAY + [0] * (768 - len(GRAY)))
    for y in range(h):
        for x in range(w):
            im.putpixel((x, y), grid[y][x])
    im.save(path)


def from_rows(rows):
    for r in rows:
        assert len(r) == len(rows[0]), (len(r), len(rows[0]), r)
    return [[0 if c == "." else int(c) for c in r] for r in rows]


def blank(w, h):
    return [[0] * w for _ in range(h)]


def paste(dst, src, ox, oy):
    for y, row in enumerate(src):
        for x, v in enumerate(row):
            dst[oy + y][ox + x] = v


# ---------------------------------------------------------------- castle tiles (functions of the castle sample, reused)
src = (ROOT / "games" / "castle_wall_samples" / "make_castle_set.py").read_text()
ns = {}
exec(src.split("SAMPLES = [")[0], ns)        # brick_bg, column, arch, arch_side (the part before the generator)
brick_bg, column, arch, arch_side = ns["brick_bg"], ns["column"], ns["arch"], ns["arch_side"]


def remap(g, m):
    return [[m.get(v, v) for v in row] for row in g]


def big_brick():
    return brick_bg()
def small_brick_bg():
    """The distant brick of the back walls (2026-12, the user's order: the far bricks smaller than the near ones): courses 4 pixels tall (highlight 3, face 2, shadow 1, mortar 0) of bricks
    8 pixels long, every other course offset by 4. The same indexes as brick_bg, so the remaps of the back wall and the hall work unchanged; all four Tiles of the cell are the same Tile."""
    g = blank(16, 16)
    for c in range(4):
        y0, off = 4 * c, 4 * (c % 2)
        for x in range(16):
            if (x - off) % 8 == 7:
                continue                                   # the vertical joint
            g[y0][x], g[y0 + 1][x], g[y0 + 2][x] = 3, 2, 1
    return g


def ground():
    g = brick_bg()
    g[0] = [3] * 16
    g[1] = [2 if v == 0 else v for v in g[1]]
    return g


def cracked():
    g = brick_bg()
    crack = [(7, 1), (7, 2), (6, 3), (6, 4), (7, 5), (8, 6), (8, 7), (9, 8), (9, 9), (8, 10), (7, 11), (7, 12), (8, 13), (8, 14), (9, 15)]
    for x, y in crack:
        g[y][x] = 0
    for x, y in crack[3:9]:
        g[y][x + 1] = 1
    return g


def wall():
    return remap(small_brick_bg(), {2: 1, 3: 2})


def column_pal1(part):
    g = column(part)
    return g


def plank():
    g = blank(16, 16)
    for y in range(8):
        for x in range(16):
            g[y][x] = 3 if y == 0 else (1 if y >= 6 else 2)
        g[y][7] = 1 if 0 < y < 7 else g[y][7]
        g[y][15] = 1 if 0 < y < 7 else g[y][15]
    for x, y in ((3, 3), (4, 3), (11, 4), (12, 4), (1, 4)):
        g[y][x] = 1
    return g


def ladder():
    g = blank(16, 16)
    for y in range(16):
        for x in (2, 3, 12, 13):
            g[y][x] = {2: 3, 3: 2, 12: 2, 13: 1}[x]
        if y % 8 in (2, 3):
            for x in range(4, 12):
                g[y][x] = 3 if y % 8 == 2 else 1
    return g


def spikes():
    g = blank(16, 16)
    for k in range(2):
        cx = 4 + 8 * k
        for y in range(3, 13):
            hw = min(3.5, (y - 2) * 0.55)
            for x in range(16):
                dx = x + 0.5 - cx
                if abs(dx) <= hw:
                    g[y][x] = 3 if abs(dx) < 0.6 else (2 if dx < 0 else 1)
    for y in range(13, 16):
        for x in range(16):
            g[y][x] = 2 if y == 13 else 1
    return g


def teardrop(w, h, cx, tipx, width, colors, inner_from=0.35, bottom_round=True):
    """A flame shape: tip at the top, round at the bottom. colors = (outer, middle, core)."""
    g = blank(w, h)
    for y in range(h):
        t = (y + 0.5) / h
        hw = width * (t ** 0.85)
        if t > 0.8:
            hw *= max(0.0, 1 - (t - 0.8) * 2.2) ** 0.5 if bottom_round else 1
        mid = tipx + (cx - tipx) * t
        for x in range(w):
            dx = abs(x + 0.5 - mid)
            if dx <= hw:
                g[y][x] = colors[0]
                if t > inner_from and dx <= hw * 0.62:
                    g[y][x] = colors[1]
                if t > inner_from + 0.2 and dx <= hw * 0.3:
                    g[y][x] = colors[2]
    return g


def torch_flame(sway, height, width):
    """Rows 0 to 7 of the torch (Tiles 128 and 129): the flame; it changes every step. The cup and the stick (Tiles 130 and 131) never change."""
    g = blank(16, 8)
    fl = teardrop(16, height, 8.0, 8.0 + sway, width, (2, 3, 3), inner_from=0.3)
    for y in range(height):
        g[8 - height + y] = fl[y]
    return g


def torch_stick():
    return from_rows(["..2222222222....".replace("2", "1").replace("....", "..") if False else "....11111111....",
                      ".....111111.....",
                      ".......11.......",
                      ".......11.......",
                      ".......11.......",
                      ".......11.......",
                      "......1111......",
                      "......1111......"])


# ---------------------------------------------------------------- the tile bank
tiles = [tuple([0] * 64)]
img_grids = {}


def add_metatile(g):
    idx = []
    for ty in (0, 8):
        for tx in (0, 8):
            t = tuple(g[ty + y][tx + x] for y in range(8) for x in range(8))
            if t not in tiles:
                tiles.append(t)
            idx.append(tiles.index(t))
    return idx


METATILES = [   # name, grid, palette, collision (the first 9 keep their index: the maps use them)
    ("sky", blank(16, 16), None, None),
    ("ground", ground(), 0, "solid"),
    ("brick", big_brick(), 0, "solid"),
    ("plank", plank(), 2, "platform"),
    ("ladder", ladder(), 2, "ladder"),
    ("wall", wall(), 1, None),
    ("spikes", spikes(), 0, "hazard"),
    ("torch", None, 2, None),
    ("cracked", cracked(), 0, "solid"),
    ("column_capital", remap(column("capital"), {2: 2, 3: 3, 1: 1}), 1, None),
    ("column_shaft", column("shaft"), 1, None),
    ("column_base", column("base"), 1, None),
    ("arch_left", arch("left"), 1, None),           # the arched doorway: decoration on the hall's lit wall (palette 1), no collision
    ("arch_right", arch("right"), 1, None),
    ("arch_side_left", arch_side("left"), 1, None),
    ("arch_side_right", arch_side("right"), 1, None),
    # The hall (room_shade_a of games/castle_wall_samples): the wall darkens toward each column in two steps (dim, ghost) by shifting the colour indexes of the same brick, then a black
    # strip (the sky Metatile) on both sides of the column. The column is solid (no black pixel inside its outline) and `behind: true`: the Player walks behind it.
    ("hall_wall", small_brick_bg(), 1, None),                                       # the hall's lit back wall: distant, so the small brick
    ("hall_dim", remap(small_brick_bg(), {0: 0, 1: 0, 2: 1, 3: 2}), 1, None),
    ("hall_ghost", remap(small_brick_bg(), {0: 0, 1: 0, 2: 0, 3: 1}), 1, None),
    ("hall_column_capital", None, 0, None),
    ("hall_column_shaft", None, 0, None),
    ("hall_column_base", None, 0, None),
    # Adornments on the back wall (drawing_2_banners and drawing_6_transitions): a banner (1 x 2 Metatiles, palette 2) on flat brick, and the ring of 8 transition Metatiles around it, in which the
    # wall's brick loses its light top edge as it nears the banner, so no flat-brick box shows. The back wall has only that one edge (its bottom edge is the face colour).
    ("wall_blend_tl", None, 1, None),
    ("wall_blend_t", None, 1, None),
    ("wall_blend_tr", None, 1, None),
    ("wall_blend_l", None, 1, None),
    ("wall_blend_r", None, 1, None),
    ("wall_blend_bl", None, 1, None),
    ("wall_blend_b", None, 1, None),
    ("wall_blend_br", None, 1, None),
    ("banner_crest_top", None, 2, None),
    ("banner_crest_bottom", None, 2, None),
    ("banner_stripe_top", None, 2, None),
    ("banner_stripe_bottom", None, 2, None),
]


METATILES += study_metatiles()      # task 29.3: appended, so every older Metatile and Tile keeps its index
def blend(key):
    """A transition Metatile of the back wall: the top edge (index 2) becomes the face (1) in the half of the cell nearest the adornment (make_blend_tiles.py, one step instead of two)."""
    f = lambda t: 0 if t < 8 else 1
    field = {"l": lambda x, y: f(x), "r": lambda x, y: f(15 - x), "t": lambda x, y: f(y), "b": lambda x, y: f(15 - y),
             "tl": lambda x, y: min(f(x), f(y)), "tr": lambda x, y: min(f(15 - x), f(y)),
             "bl": lambda x, y: min(f(x), f(15 - y)), "br": lambda x, y: min(f(15 - x), f(15 - y))}[key]
    w = wall()
    return [[1 if (w[y][x] == 2 and field(x, y)) else w[y][x] for x in range(16)] for y in range(32 // 2)]


def banner(kind):
    """A banner of 1 x 2 Metatiles (make_adornments.py): a pale yellow rod, orange cloth with a swallow tail, a pale yellow crest or stripes, on the flat brick of the back wall (palette 2: index 1 is
    the wall's face colour). Returns the top and the bottom Metatile."""
    w = wall()
    g = [[1 if w[y % 16][x] == 2 else w[y % 16][x] for x in range(16)] for y in range(32)]
    def rect(x, y, ww, hh, v):
        for j in range(hh):
            for i in range(ww):
                if 0 <= x + i < 16 and 0 <= y + j < 32:
                    g[y + j][x + i] = v
    rect(1, 1, 14, 2, 3)                                   # the rod
    h = 24
    rect(3, 3, 10, h, 2)                                   # the cloth
    for i in range(5):                                     # the swallow tail
        rect(3 + i, 3 + h, 1, (5 - i + 1) // 2, 2)
        rect(12 - i, 3 + h, 1, (5 - i + 1) // 2, 2)
    if kind == "crest":
        for d, (a, b) in enumerate([(7, 8), (6, 9), (5, 10), (4, 11), (5, 10), (6, 9), (7, 8)]):
            rect(a, 8 + d, b - a + 1, 1, 3)
        rect(7, 11, 2, 1, 2)
    else:
        rect(7, 3, 2, h, 3)
        rect(3, 3, 1, h, 3)
        rect(12, 3, 1, h, 3)
    return g[:16], g[16:]


for i, (n, g, p, c) in enumerate(METATILES):
    if n.startswith("wall_blend_"):
        METATILES[i] = (n, blend(n[len("wall_blend_"):]), p, c)
    elif n.startswith("banner_"):
        kind, part = n[len("banner_"):].split("_")
        top, bottom = banner(kind)
        METATILES[i] = (n, top if part == "top" else bottom, p, c)
BEHIND = {"hall_column_capital", "hall_column_shaft", "hall_column_base"}


def column_black(part):
    """The column of the castle sample with black behind it instead of brick (make_two_tone_preview.py)."""
    keep = ns["brick_bg"]
    ns["brick_bg"] = lambda: blank(16, 16)
    try:
        return ns["column"](part)
    finally:
        ns["brick_bg"] = keep


def solid_column(part):
    """No see-through pixel inside the column: index 0 between its outer edges becomes 1 (make_fade_preview.py), so a Sprite behind it is hidden by the whole column."""
    g = column_black(part)
    for row in g:
        nz = [x for x, v in enumerate(row) if v]
        if nz:
            for x in range(nz[0], nz[-1] + 1):
                if row[x] == 0:
                    row[x] = 1
    return g


for i, (n, g, p, c) in enumerate(METATILES):
    if n.startswith("hall_column_"):
        METATILES[i] = (n, solid_column(n[len("hall_column_"):]), p, c)
# the column pieces sit on the dark wall: their background is the wall's (fill 1, highlight 2), the shaft keeps its own shades
for i, (n, g, p, c) in enumerate(METATILES):
    if n.startswith("column"):
        shaft_cols = set(range(2, 14))
        g2 = wall()                                        # the back wall's small brick behind the column (the column was drawn over the big brick, `orig` below finds that brick's pixels)
        gc = {"column_capital": column("capital"), "column_shaft": column("shaft"), "column_base": column("base")}[n]
        orig = brick_bg()
        for y in range(16):
            for x in range(16):
                if gc[y][x] == orig[y][x]:
                    gc[y][x] = g2[y][x]
        METATILES[i] = (n, gc, p, c)

entries = []
for name, g, pal, col in METATILES:
    if name == "torch":
        entries.append((name, [128, 129, 130, 131], pal, col))
    else:
        entries.append((name, add_metatile(g), pal, col))
assert len(tiles) <= 128, len(tiles)


def atlas_from(tile_list, extra=None):
    grid = blank(128, 128)
    for n, t in enumerate(tile_list):
        for k, v in enumerate(t):
            grid[(n // 16) * 8 + k // 8][(n % 16) * 8 + k % 8] = v
    return grid


def flat(g, x0, y0):
    return tuple(g[y0 + y][x0 + x] for y in range(8) for x in range(8))


FLAMES = [(0.0, 8, 3.4), (1.0, 7, 3.0), (-1.0, 8, 2.6)]
stick = torch_stick()
atlas = atlas_from(tiles)
# animated Tiles 128 to 131 of the tileset: row 8 of the bank is y 64 of the picture
TORCH_FRAME = 2        # the colour index of the niche's stone frame and the holder (2 = orange: stone lit by the flame)


def torch_tiles(flame):
    """The torch in a stone niche (drawing_1_torches of games/castle_wall_samples): a 2 pixel frame, the black recess, the holder (cup, handle, base plate) and the flame above the cup.
    The frame is inside the Metatile, so the brick around it is the wall's own: no transition ring is needed."""
    full = blank(16, 16)
    for i in range(16):
        for k in (0, 1, 14, 15):
            full[k][i] = TORCH_FRAME
            full[i][k] = TORCH_FRAME
    for y in range(8):
        for x in range(16):
            if flame[y][x] and 2 <= x <= 13:
                full[2 + y][x] = flame[y][x]
    for x in range(6, 10):
        full[10][x] = TORCH_FRAME                         # the cup
    for y in (11, 12):
        full[y][7] = full[y][8] = TORCH_FRAME             # the handle
    for x in range(5, 11):
        full[13][x] = TORCH_FRAME                         # the base plate
    return full


def write_torch(grid, y0, flame):
    full = torch_tiles(flame)
    for i, (tx, ty) in enumerate(((0, 0), (8, 0), (0, 8), (8, 8))):
        for y in range(8):
            for x in range(8):
                grid[y0 + y][i * 8 + x] = full[ty + y][tx + x]


write_torch(atlas, 64, torch_flame(*FLAMES[0]))
save_idx(atlas, G / "tiles.png")
for n, fl in ((1, FLAMES[1]), (2, FLAMES[2])):
    a = blank(128, 64)
    write_torch(a, 0, torch_flame(*fl))
    save_idx(a, G / f"anim_meadow_{n}.png")
TORCH_FULL = [torch_tiles(torch_flame(*f)) for f in FLAMES]

# ---------------------------------------------------------------- metatile picture and Tiled tileset
RGBB = lambda pal, i, study=False: NES[BACKDROP] if i == 0 else NES[(STUDY_BG_PAL if study else BG_PAL)[pal][i - 1]]
mt_img = Image.new("RGB", (16 * len(METATILES), 16))
for n, (name, g, pal, col) in enumerate(METATILES):
    gg = TORCH_FULL[0] if name == "torch" else g
    for y in range(16):
        for x in range(16):
            mt_img.putpixel((n * 16 + x, y), RGBB(pal or 0, gg[y][x], name in STUDY_NAMES))
mt_img.save(M / "metatiles.png")
(M / "metatiles.tsx").write_text(
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    f'<tileset version="1.10" tiledversion="1.10.2" name="metatiles" tilewidth="16" tileheight="16" tilecount="{len(METATILES)}" columns="{len(METATILES)}">\n'
    f' <image source="metatiles.png" width="{16 * len(METATILES)}" height="16"/>\n</tileset>\n')
lines = []
for name, idx, pal, col in entries:
    s = f"  - {{name: {name}, tiles: {idx}"
    if pal is not None:
        s += f", palette: {pal}"
    if col:
        s += f", collision: {col}"
    if name == "cracked":
        s += ", weak: {broken_to: wall, by: fireball}"
    if name in BEHIND:
        s += ", behind: true"
    lines.append(s + "}")
YAML = lines
(ROOT / "games" / "mage" / "config" / "metatiles.yaml").write_text(
    "# The Metatiles of the castle tileset: four Tiles of graphics/tiles.png each (top left, top right, bottom left, bottom right). Generated by games/mage_art/make_mage_art.py.\n"
    "# The index of an entry is its place in this list; in Tiled the cell value is the index plus 1. `palette` is the background palette (0 to 2). Entries 0 to 8 keep their old meaning;\n"
    "# 9 to 15 are the castle columns and the arch, 16 to 21 the hall (room_shade_a): lit, dim and ghost wall, and the column the Player walks behind (`behind: true`).\n"
    "# The `study_` entries at the end (task 29.3) are the Area Study's wooden library; its palettes are in areas.yaml (0 wood, 1 and 2 shelves and clutter).\n"
    "metatiles:\n" + "\n".join(lines) + "\n")

# ---------------------------------------------------------------- sprites
MAGE_IDLE = [
    "................",
    "......11...222..",
    ".....111...222..",
    ".....1111..222..",
    "....11111...3...",
    "...111111...3...",
    ".11111111111.3..".replace(".3..", "3..."),
    "....212212..3...",
    "....222222..3...",
    "...33333333.3...",
    "...33333333.3...",
    "....333333..3...",
    "...11133311.3...",
    "...1111111223...",
    "...11111111.3...",
    "..11111111113...",
    "..11111111113...",
    ".111111111113...",
    ".111111111113...",
    ".111111111113...",
    ".111111111113...",
    ".333333333333...",
    "...22..22...3...",
    "...22..22...3...",
]
# row 6 (the brim) must be 16 wide
MAGE_IDLE[6] = ".11111111111" + "3" + "..."


def mage_frames():
    idle = from_rows(MAGE_IDLE)

    def squash(g):
        out = [r[:] for r in g]
        for i in range(20, 0, -1):
            out[i] = g[i - 1][:]
        out[0] = [0] * 16
        return out

    def feet(g, r22, r23):
        g = [r[:] for r in g]
        g[22] = from_rows([r22])[0]
        g[23] = from_rows([r23])[0]
        return g
    f1 = feet(squash(idle), "..22.....22.3...", ".22......22.3...")
    f2 = feet(squash(idle), "....2222....3...", "....2222....3...")
    death = blank(16, 24)
    rows = ["................",
            "................",
            "................",
            "................",
            "................",
            "................",
            "................",
            "................",
            "................",
            "................",
            "................",
            "................",
            "................",
            "................",
            "................",
            "................",
            "................",
            "................",
            "........1.......",
            "......111.2.....",
            "....1111111.2...",
            "..22111111112...",
            ".221111333111.3.",
            "................".replace(".", ".")]
    rows[23] = "3333333333333333"
    rows[22] = ".2211111133311.."
    rows[21] = "..2211111111112."
    rows[20] = "...1111111111..."
    rows[19] = "....11111111...."
    rows[18] = "......1111......"
    d = from_rows(rows)
    return [idle, f1, f2, d, climb_frame()]
def climb_frame():
    """Task 18.3: the mage on a ladder, seen from behind (frame 4 of hero.png, the `climb` Animation): the hat, the white hair under it, the back of the robe with its white hem,
    one arm reaching up to a rung while the other hangs at the side, and the leg on that side lifted. One frame: ladder_a.s mirrors the Player every 8 pixels climbed (the facing flag),
    so the hands and the feet alternate while he moves and hold while he stops (the Shared_Sprite_Bank has 64 Tiles)."""
    g = blank(16, 24)
    for r, (a, b) in enumerate([(7, 8), (7, 8), (6, 9), (6, 9), (5, 10)], start=1):    # the hat, rows 1 to 5
        for x in range(a, b + 1):
            g[r][x] = 1
    for x in range(2, 14):
        g[6][x] = 1                                              # the brim
    for r in (7, 8):
        for x in range(5, 11):
            g[r][x] = 3                                          # the hair
    for r in range(9, 21):
        a, b = (4, 11) if r < 15 else (3, 12)
        for x in range(a, b + 1):
            g[r][x] = 1                                          # the back of the robe
    for x in range(3, 13):
        g[21][x] = 3                                             # the hem
    for x in range(5, 7):
        g[22][x] = 2                                             # the left leg lifted: a boot just under the hem
    for r in (22, 23):
        for x in range(9, 11):
            g[r][x] = 2                                          # the right leg down
    for r in range(4, 10):
        for x in (2, 3):
            g[r][x] = 1                                          # the left arm up: the sleeve
    for r in (2, 3):
        for x in (2, 3):
            g[r][x] = 2                                          # the hand on a rung
    for r in range(9, 14):
        for x in (12, 13):
            g[r][x] = 1                                          # the right arm at the side
    for x in (12, 13):
        g[14][x] = 2
    return g


GOBLIN = [
    "................",
    "................",
    "......11111.....",
    "..1..1111111....",
    "...1111131311...",
    "..11111111111...",
    "....111111133...",
    ".....11111111...",
    "....2222222.....",
    "...222222222....",
    "..1.2222222.1...",
    "....2222222.....",
    "....2222222.....",
    "....11...11.....",
    "....11...11.....",
    "...111...111....",
]


def goblin_frames():
    base = from_rows(GOBLIN)

    def legs(g, a, b, c):
        g = [r[:] for r in g]
        g[13], g[14], g[15] = from_rows([a])[0], from_rows([b])[0], from_rows([c])[0]
        return g

    def squash(g):
        out = [r[:] for r in g]
        for i in range(11, 0, -1):
            out[i] = g[i - 1][:]
        out[0] = [0] * 16
        return out
    f0 = legs(base, "...11.....11....", "..11.......11...", ".111.......111..")
    f1 = base
    f2 = squash(legs(base, "......1.1.......", "......1.1.......", ".....11.11......"))
    f3 = squash(base)
    return [f0, f1, f2, f3]


def goblin_sheet():
    fr = goblin_frames()
    s = blank(64, 16)
    for i, f in enumerate(fr):
        paste(s, f, i * 16, 0)
    return s


SPARK = from_rows(["...11...", "..1221..", ".122321.", "12233221", "12233221", ".122321.", "..1221..", "...11..."])
HEART = from_rows(["................", "................", "...1111...1111..", "..111111.111111.", ".11331111111111.",
                   ".11311111111111.", ".11111111111111.", ".11111111111111.", "..111111111111..", "...1111111111...", "....11111111....",
                   ".....111111.....", "......1111......", ".......11.......", "................", "................"])


def frost_bolt():
    g = blank(16, 8)
    for x in range(16):
        hh = 3.5 * min(1.0, (15.5 - x) / 12.0)
        for y in range(8):
            d = abs(y + 0.5 - 4.0)
            if d <= hh:
                g[y][x] = 3 if d <= hh * 0.35 else (2 if d <= hh * 0.72 else 1)
    return g


def fire_shot():
    g = blank(8, 8)
    for y in range(8):
        for x in range(8):
            d = ((x + 0.5 - 4) ** 2 + (y + 0.5 - 4.4) ** 2) ** 0.5
            if d <= 3.6:
                g[y][x] = 1 if d > 2.6 else (2 if d > 1.4 else 3)
    g[0][4] = 1
    g[1][4] = 1
    return g


# The animated projectiles (2026-12, the user's order: every weapon projectile animates). 8 x 8 frames side by side; the engine plays the `idle` Animation of a projectile's Sprite_Definition.
MISSILE = [from_rows(r) for r in (                                                                    # a pulse (2026-12, the user's order): small, medium, large; the animation plays 0, 1, 2, 1
    ["........", "........", "...11...", "..1331..", "..1331..", "...11...", "........", "........"],      # the smallest
    ["........", "...11...", "..1331..", ".133331.", ".133331.", "..1331..", "...11...", "........"],      # slightly larger
    ["...11...", "..1111..", ".113311.", "11333311", "11333311", ".113311.", "..1111..", "...11..."])]     # the largest
def missile_sheet():
    """The 3 frames side by side, drawn in the mage's palette 0 in pink (2, the skin colour) and white (3): the outline and the body are pink, the core is white (no blue robe colour)."""
    s = blank(8 * len(MISSILE), 8)
    for i, f in enumerate(MISSILE):
        paste(s, remap(f, {1: 2}), 8 * i, 0)
    return s
def frost_frame(k):
    """The frost bolt with ice glints (index 3) that run back along its body, a different place in each of 3 frames, and a crystal chip falling off the tail."""
    g = frost_bolt()
    for x, y in ((12 - 4 * k, 3), (8 - 4 * k + 12 * (k == 2), 5)):
        if 0 <= x < 16 and g[y][x]:
            g[y][x] = 3
    tail = (1 + k, 2 + 2 * (k % 2))
    g[tail[1]][tail[0]] = 2 if not g[tail[1]][tail[0]] else 3
    return g
def frost_sheet():
    s = blank(48, 8)
    for k in range(3):
        paste(s, frost_frame(k), 16 * k, 0)
    return s
def fire_frame(k):
    """The fireball shot: the round flame of fire_shot with its tip (index 1) leaning left, up and right, and the hot core (3) moving with it."""
    g = blank(8, 8)
    cx = 4 + (k - 1) * 0.5
    for y in range(8):
        for x in range(8):
            d = ((x + 0.5 - cx) ** 2 + (y + 0.5 - 4.4) ** 2) ** 0.5
            if d <= 3.6:
                g[y][x] = 1 if d > 2.6 else (2 if d > 1.4 else 3)
    tip = 3 + k
    g[0][tip] = 1
    g[1][tip] = 2 if k == 1 else 1
    g[1][(tip + 1) if k == 0 else (tip - 1)] = 1
    return g
def fire_sheet():
    s = blank(24, 8)
    for k in range(3):
        paste(s, fire_frame(k), 8 * k, 0)
    return s
def fireball_big(frame=0):
    """The lava fireball, 2 frames that flicker (the tip leans one way, then the other)."""
    if frame == 0:
        return teardrop(16, 16, 7.5, 6.0, 6.8, (1, 2, 3), inner_from=0.3)
    return teardrop(16, 16, 7.5, 9.5, 6.3, (1, 2, 3), inner_from=0.25)


def fireball_sheet():
    """4 frames: 0 and 1 the flame rising (tip up), 2 and 3 the same frames upside down for the fall (the Engine plays idle while it rises and walk while it falls, 2026-12)."""
    s = blank(64, 16)
    for k in range(2):
        f = fireball_big(k)
        paste(s, f, 16 * k, 0)
        paste(s, f[::-1], 32 + 16 * k, 0)
    return s
# The gnome warrior of the castle (2026-12): a Patrol in sprite palette 1 of the castle (1 red: hat and tunic, 2 peach: face, hands and boots, 3 white: beard and the sword, which is part of the
# drawing, not a weapon). 16 x 16 like the goblin, drawn facing right; frames 0 idle, 1 and 2 the walk.
GNOME_TOP = [
    "....11......3...",
    "...111......3...",
    "...1111.....3...",
    "..111111....3...",
    "..1111111...3...",
    "...22222....3...",
    "...2.2.2....3...",
    "..3322233..333..",
    "..33333332.22...",
    "...333331..3....",
    "..11111111......",
    "..11111111......",
    "...111111.......",
]
GNOME_LEGS = [["...22..22.......", "...22..22.......", "..222..222......"],
              ["...22...22......", "..22.....22.....", ".22.......22...."],
              ["....2222........", "....2222........", "...2222........."]]
def gnome_sheet():
    s = blank(48, 16)
    for k, legs in enumerate(GNOME_LEGS):
        paste(s, from_rows(GNOME_TOP + legs), 16 * k, 0)
    return s
# The flying book of the castle (2026-12): a Sine_Flyer in sprite palette 3 (1 blue: the covers, 2 light blue: the magic sparks, 3 white: the pages). 16 x 16, 3 frames: the covers up, open flat, down.
BOOK = [
    ["................", ".2............2.", "..1..........1..", "..11........11..", "..131......131..", "..1331....1331..", "..13331..13331..", "..133331133331..",
     "...1333333331...", "....11111111....", "......1111......", "................", ".....2....2.....", "................", "................", "................"],
    ["................", "................", "................", "...2........2...", "................", "................", ".11111111111111.", ".13333311333331.",
     ".13333311333331.", ".11111111111111.", "................", "................", "...2........2...", "................", "................", "................"],
    ["................", "................", "................", ".....2....2.....", "................", "................", "......1111......", "....11111111....",
     "...1333333331...", "..133331133331..", "..13331..13331..", "..1331....1331..", "..131......131..", "..11........11..", "..1..........1..", ".2............2."],
]
def book_sheet():
    s = blank(48, 16)
    for k, f in enumerate(BOOK):
        paste(s, from_rows(f), 16 * k, 0)
    return s

# The death poof (2026-12, the user's order): 3 frames of 16 x 16 added after the frames of the gnome, the book and the goblin (their `death` Animation, 6 frames each, in the Enemy's own palette):
# a flash with rays (3 the brightest, 2, 1), a ring of smoke puffs pushing out, a few wisps at the edge.
def _blobs(pos, b):
    g = [["."] * 16 for _ in range(16)]
    for x0, y0 in pos:
        for y, r in enumerate(b):
            for x, c in enumerate(r):
                if c != ".":
                    g[y0 + y][x0 + x] = c
    return ["".join(r) for r in g]
POOF = [
    ["................", ".......11.......", ".......22.......", "..1....22....1..", "...2...22...2...", "....2.2332.2....", ".....233332.....", ".12223333332221.",
     ".12223333332221.", ".....233332.....", "....2.2332.2....", "...2...22...2...", "..1....22....1..", ".......22.......", ".......11.......", "................"],
    _blobs([(6, 0), (6, 12), (0, 6), (12, 6), (2, 2), (10, 2), (2, 10), (10, 10)], [".22.", "2332", "2322", ".21."]),
    _blobs([(7, 0), (7, 14), (0, 7), (14, 7), (1, 1), (13, 1), (1, 13), (13, 13)], ["12", "21"]),
]
def with_poof(sheet):
    """The sheet (16 pixels tall) with the 3 POOF frames pasted after its frames."""
    w = len(sheet[0])
    s = blank(w + 16 * len(POOF), 16)
    paste(s, sheet, 0, 0)
    for k, f in enumerate(POOF):
        paste(s, from_rows(f), w + 16 * k, 0)
    return s


def build_sprites():
    mage = mage_frames()
    s = blank(16 * len(mage), 24)                          # 6 frames (task 18.3: the two climbing frames)
    for i, f in enumerate(mage):
        paste(s, f, i * 16, 0)
    # hero.png is no longer written here: the 16 x 32 mage and its 10 frames come from games/mage_art/make_hero_sheet.py (the old 16 x 24 sheet is games/mage_art/hero_original_16x24.png)
    save_idx(with_poof(goblin_sheet()), G / "goblin.png")
    save_idx(SPARK, G / "spark.png")
    save_idx(frost_sheet(), G / "frost.png")                # 3 frames (animated, 2026-12)
    save_idx(fire_sheet(), G / "fireball_shot.png")         # 3 frames
    save_idx(missile_sheet(), G / "arcane.png")             # the arcane missile, 3 frames of a pulse (Sprite_Definition `arcane`)
    save_idx(fireball_sheet(), G / "fire_spirit.png")
    save_idx(with_poof(gnome_sheet()), G / "warrior_gnome.png")      # the castle's gnome warrior, 3 frames and the poof (2026-12)
    save_idx(with_poof(book_sheet()), G / "magic_book.png")        # the castle's flying book, 3 frames and the poof
    save_idx(HEART, G / "heart.png")
    return mage, goblin_frames()


mage_f, gob_f = build_sprites()

# ---------------------------------------------------------------- preview
def render(grid, pal, bg=BACKDROP, scale=1):
    h, w = len(grid), len(grid[0])
    im = Image.new("RGB", (w, h), NES[bg])
    for y in range(h):
        for x in range(w):
            if grid[y][x]:
                im.putpixel((x, y), NES[pal[grid[y][x] - 1]])
    return im


def preview():
    PREVIEW.mkdir(parents=True, exist_ok=True)
    sheet = Image.new("RGB", (330, 200), NES[BACKDROP])
    x = 4
    for i, f in enumerate(mage_f):
        sheet.paste(render(f, SP_PAL[0]), (x, 4)); x += 20
    x = 4
    for f in gob_f:
        sheet.paste(render(f, SP_PAL[1]), (x, 36)); x += 20
    sheet.paste(render(SPARK, SP_PAL[3]), (4, 60))
    sheet.paste(render(frost_bolt(), SP_PAL[3]), (20, 60))
    sheet.paste(render(fire_shot(), SP_PAL[2]), (44, 60))
    sheet.paste(render(fireball_big(), SP_PAL[2]), (60, 60))
    sheet.paste(render(fireball_big(), SP_PAL[3]), (80, 60))
    sheet.paste(render(HEART, SP_PAL[2]), (120, 60))
    sheet.resize((sheet.width * 4, sheet.height * 4), Image.NEAREST).save(PREVIEW / "sprites.png")
    # a test room of Metatiles
    pal_of = {n: (p if p is not None else 0) for n, g, p, c in METATILES}
    room = Image.new("RGB", (16 * 16, 8 * 16), NES[BACKDROP])
    lookup = {n: g for n, g, p, c in METATILES}
    lookup["torch"] = TORCH_FULL[0]

    def put(name, mx, my):
        g = lookup[name]
        room.paste(Image.fromarray if False else render(g, BG_PAL[pal_of[name]]), (mx * 16, my * 16))
    for my in range(8):
        for mx in range(16):
            put("wall", mx, my)
    for mx in range(16):
        put("ground", mx, 6); put("ground", mx, 7)
    put("column_capital", 2, 1); put("column_shaft", 2, 2); put("column_shaft", 2, 3); put("column_shaft", 2, 4); put("column_base", 2, 5)
    put("column_capital", 13, 1); put("column_shaft", 13, 2); put("column_shaft", 13, 3); put("column_shaft", 13, 4); put("column_base", 13, 5)
    put("arch_left", 7, 2); put("arch_right", 8, 2)
    for my in (3, 4, 5):
        put("arch_side_left", 7, my); put("arch_side_right", 8, my)
    put("torch", 5, 3); put("torch", 10, 3)
    put("plank", 4, 2); put("brick", 11, 4); put("brick", 12, 4); put("ladder", 11, 5); put("spikes", 4, 5); put("cracked", 14, 5)
    room.paste(render(mage_f[0], SP_PAL[0]), (24, 6 * 16 - 24))
    room.paste(render(gob_f[1], SP_PAL[1]), (100, 6 * 16 - 16))
    room.resize((room.width * 4, room.height * 4), Image.NEAREST).save(PREVIEW / "room.png")


preview()
(PREVIEW / "metatiles.yaml.txt").write_text("\n".join(YAML) + "\n")
print("tiles used:", len(tiles))
print("\n".join(YAML))
