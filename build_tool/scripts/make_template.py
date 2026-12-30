"""Makes the pictures and the three Rooms of `games/template` (task 7.9, part B).

    .venv/bin/python build_tool/scripts/make_template.py            # writes the PNG files into games/template/graphics and maps
    .venv/bin/python build_tool/scripts/make_template.py --maps     # also rewrites the three Tiled maps (this erases edits made in Tiled)
    .venv/bin/python build_tool/scripts/make_template.py --out DIR  # write into another Game_Project directory
    .venv/bin/python build_tool/scripts/make_template.py --tour     # write games/tour (task 9.6): a copy of the template plus the six Rooms of the tour

The pictures are drawn here from text, so they can be reviewed as text and rebuilt byte for byte:
  graphics/tiles.png   the Area tileset: 16 Tiles (8 across, 2 down), 4 colours (indices 0 to 3)
  graphics/hud.png     the HUD bank: 128 Tiles (16 across, 8 down); Tile n is the character with ASCII code n + 32 (Tile 0 is a space,
                       Tile 16 is '0', Tile 33 is 'A'); only digits and capital letters are drawn, the other Tiles stay blank;
                       every pixel is colour 2 (black) or 3 (white): colour 0 is the shared backdrop and would show the Area's sky
  graphics/hero.png    the Player sprite sheet: two frames of 2 x 3 Tiles
  graphics/spark.png   the projectile sprite: one Tile
  maps/metatiles.png, maps/metatiles.tsx   the Metatiles as a Tiled tileset (a picture to paint with; the game never reads them)
Since task 8.7 `--maps --only hub` rewrites only the hub Room (the other two may hold edits made in Tiled).
The Rooms are `room_start` (Horizontal_Scrolling), `room_climb` (Vertical_Scrolling) and `room_hub` (Non_Scrolling).
The width of the first and the height of the second can be chosen, so a test can make a second Game_Project with other Room sizes."""
from __future__ import annotations
import argparse
import json
import re
import sys
from pathlib import Path
from PIL import Image
TEMPLATE_BASE = Path(__file__).resolve().parent / "template_base"      # task 14.1: the template as of task 13B.6, the base of the derived demo projects (template_base/README.md)
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build_tool"))
from nesbuild.spike import ENGINE            # noqa: E402  (the demo font of the engine is the source of the glyphs)

# --------------------------------------------------------------------------------------------- the Area tileset
# Each Tile is 8 lines of 8 characters; '.' is colour 0, '1', '2' and '3' are the colours of the palette that the Metatile uses.
TILE_PICTURES = {
    0: ["........"] * 8,                                                            # sky
    1: ["22222222", "21111112", "21111112", "21111112", "22222222", "11112111", "11112111", "22222222"],   # brick, top left
    2: ["22222222", "21111112", "21111112", "21111112", "22222222", "11112111", "11112111", "22222222"],
    3: ["11112111", "11112111", "22222222", "21111112", "21111112", "21111112", "22222222", "11112111"],   # brick, bottom
    4: ["11112111", "11112111", "22222222", "21111112", "21111112", "21111112", "22222222", "11112111"],
    5: ["22222222", "21111112", "21111112", "22222222", "........", "........", "........", "........"],   # plank (platform)
    6: ["2......2", "2......2", "22222222", "2......2", "2......2", "22222222", "2......2", "2......2"],   # ladder, left half
    7: ["2......2", "2......2", "22222222", "2......2", "2......2", "22222222", "2......2", "2......2"],   # ladder, right half
    8: ["11111111", "13131311", "22222222", "23232323", "22222222", "32222322", "22222222", "22322232"],   # ground, top (grass over dirt)
    9: ["22232222", "22222322", "33222222", "22222223", "22322222", "22222232", "32222222", "22223222"],   # ground, deeper
    10: ["22222222", "2......2", "2.1111.2", "2.1..1.2", "2.1..1.2", "2.1111.2", "2......2", "22222222"],    # wall pattern, window
    11: ["22222222", "2......2", "2.1..1.2", "2..11..2", "2..11..2", "2.1..1.2", "2......2", "22222222"],    # wall pattern, cross
    12: ["........", "...22...", "...22...", "..2112..", "..2112..", "..2112..", ".211112.", ".211112."],   # spikes, top left (the tips); 13 is the same
    13: ["........", "...22...", "...22...", "..2112..", "..2112..", "..2112..", ".211112.", ".211112."],
    14: ["21111112", "21111112", "21111112", "21111112", "21111112", "22222222", "22222222", "22222222"],   # spikes, bottom left (the base); 15 is the same
    15: ["21111112", "21111112", "21111112", "21111112", "21111112", "22222222", "22222222", "22222222"],
    # the tour's Door (tiles 16 to 19, used only by games/tour; the template's picture holds 16 Tiles): a red frame, a dark red shadow and a dark opening (palette 1)
    16: ["22222222", "22222222", "22111111"] + ["22133333"] * 5,                    # door top, top left (the lintel and the left post)
    17: ["22222222", "22222222", "11111122"] + ["33333122"] * 5,                    # door top, top right
    18: ["22133333"] * 8,                                                           # left post (the bottom half of the door uses it twice)
    19: ["33333122"] * 8,                                                           # right post
}
TILES_ACROSS, TILES_DOWN = 8, 2
TOUR_TILES_DOWN = 3                                                                 # the tour's picture: 8 by 3 Tiles, 20 used
GREY = [0, 0, 0, 85, 85, 85, 170, 170, 170, 255, 255, 255]       # the colours stored in the PNG; the build never reads them (R5.11)


def tile_rows(picture: list[str]) -> list[list[int]]:
    return [[0 if ch == "." else int(ch) for ch in row] for row in picture]


def write_png(path: Path, width: int, height: int, colour_type: int, data: bytes, palette: list[int] | None = None) -> None:
    """Write an 8-bit PNG (colour type 3 indexed with `palette`, or 2 RGB) whose bytes depend only on the picture: the image data is stored in uncompressed deflate
    blocks, so the file is the same on every machine (task 9.7: Pillow's own PNG writer compresses with the zlib its wheel was built with, and the GitHub runner's
    files differed from the committed ones). No date and no software tag."""
    import struct
    import zlib
    channels = 1 if colour_type == 3 else 3
    stride = width * channels
    raw = b"".join(b"\0" + data[y * stride:(y + 1) * stride] for y in range(height))
    blocks, i = [], 0
    while True:
        part = raw[i:i + 65535]
        i += len(part)
        last = i >= len(raw)
        blocks.append(bytes([1 if last else 0]) + struct.pack("<HH", len(part), len(part) ^ 0xFFFF) + part)
        if last:
            break
    idat = b"\x78\x01" + b"".join(blocks) + struct.pack(">I", zlib.adler32(raw))
    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    out = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, colour_type, 0, 0, 0))
    if colour_type == 3:
        out += chunk(b"PLTE", bytes(palette))
    out += chunk(b"IDAT", idat) + chunk(b"IEND", b"")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(out)


def write_indexed(path: Path, width: int, height: int, pixels: list[int], palette: list[int] = GREY) -> None:
    """Write an indexed-colour PNG (write_png): a second run, on any machine, gives the same bytes."""
    write_png(path, width, height, 3, bytes(pixels), palette)


def sheet(tiles: list[list[list[int]]], across: int) -> tuple[int, int, list[int]]:
    """Put 8 x 8 pixel Tiles in rows of `across` Tiles (row-major, as chrconv reads them)."""
    down = -(-len(tiles) // across)
    pixels = [0] * (across * 8 * down * 8)
    for n, tile in enumerate(tiles):
        for r in range(8):
            for c in range(8):
                pixels[(n // across * 8 + r) * across * 8 + n % across * 8 + c] = tile[r][c]
    return across * 8, down * 8, pixels


def tileset_png(path: Path, down: int = TILES_DOWN) -> None:
    tiles = [tile_rows(TILE_PICTURES.get(n, ["........"] * 8)) for n in range(TILES_ACROSS * down)]
    write_indexed(path, *sheet(tiles, TILES_ACROSS))


def font_glyphs() -> dict[str, list[int]]:
    """Digits and capital letters from engine/src/demo_font.inc: seven rows of five bits each (the same glyphs as the demo ROM)."""
    text = (ENGINE / "src" / "demo_font.inc").read_text()
    glyphs: list[list[int] | None] = []
    for line in text.split("demo_font_tiles:", 1)[1].splitlines():
        line = line.strip()
        if line.startswith("GLYPH"):
            glyphs.append([int(r, 2) for r in re.findall(r"%([01]{5})", line)])
        elif line.startswith("BLANK_GLYPH"):
            glyphs.append(None)
    out = {}
    for i, ch in enumerate("0123456789"):
        out[ch] = glyphs[i]
    for i in range(26):
        out[chr(ord("A") + i)] = glyphs[16 + i]
    return out


def hud_layout_png(path: Path) -> None:
    """The HUD picture of the hud_demo layout (weapon icon, PLAYER label, Health bar Tiles): the picture code of make_hud_demo.py (imported here, as that module imports this one)."""
    import make_hud_demo
    make_hud_demo.hud_png(path)
def hud_png(path: Path) -> None:
    glyphs = font_glyphs()
    tiles = []
    for n in range(128):
        # colour 0 is the shared backdrop ($3F00), which shows the Area's sky, so no HUD pixel uses it: the background is colour 2 (black)
        rows = [[2] * 8 for _ in range(8)]
        rows_bits = glyphs.get(chr(n + 32))
        if rows_bits:
            for r, bits in enumerate(rows_bits):
                for c in range(5):
                    if bits >> (4 - c) & 1:
                        rows[r][c + 1] = 3            # colour 3 of the HUD palette (white); one blank column left and two right, one blank row below
        tiles.append(rows)
    write_indexed(path, *sheet(tiles, 16))


def hero_png(path: Path) -> None:
    """Two frames of 2 x 3 Tiles (16 x 24 pixels each): a small figure with a hat, standing and with the legs apart."""
    rows = ["......1111......", ".....111111.....", "...1111111111...", ".....222222.....", ".....232232.....", ".....222222.....",
            "......2222......", "....11111111....", "...1111111111...", "...11.1111.11...", "...22.1111.22...", "......1111......",
            "......1111......", "......1111......", "......1111......", "......1111......", ".....111111.....", ".....111111.....",
            "......1..1......", "......1..1......", "......1..1......", "......1..1......", ".....33..33.....", ".....33..33....."]
    other = rows[:18] + ["....1.....1.....", "...1.......1....", "..1.........1...", "..1.........1...", ".33.........33..", ".33.........33.."]
    frames = [[[0 if ch == "." else int(ch) for ch in r] for r in rows], [[0 if ch == "." else int(ch) for ch in r] for r in other]]
    pixels = [0] * (32 * 24)
    for f, frame in enumerate(frames):
        for y in range(24):
            for x in range(16):
                pixels[y * 32 + f * 16 + x] = frame[y][x]
    write_indexed(path, 32, 24, pixels)


def spark_png(path: Path) -> None:
    tile = tile_rows(["........", "...11...", "..1331..", ".13..31.", ".13..31.", "..1331..", "...11...", "........"])
    write_indexed(path, 8, 8, [p for row in tile for p in row])


# --------------------------------------------------------------------------------------------- the Metatiles (config/metatiles.yaml)
METATILES = [  # name, four Tiles, palette, collision; the index in this list is the Metatile index (Tiled cell value minus 1)
    ("sky", (0, 0, 0, 0), 0, "empty"),
    ("ground", (8, 8, 9, 9), 0, "solid"),
    ("brick", (1, 2, 3, 4), 1, "solid"),
    ("plank", (5, 5, 0, 0), 2, "platform"),
    ("ladder", (6, 7, 6, 7), 2, "ladder"),
    ("wall", (10, 11, 11, 10), 1, "empty"),
    ("spikes", (12, 13, 14, 15), 1, "hazard"),             # task 8.7: the hazard Metatile of the playable demo (R19.5)
]
SKY, GROUND, BRICK, PLANK, LADDER, WALL, SPIKES = range(7)
# Task 14.1: the template's torch (an animated background Metatile, R10.27). Tiles 128 to 131 of the Area tileset are the flame (left and right halves) and the stick; the
# tileset is 16 Tiles across and 16 down (the animated half is Tiles 128 to 255), and the frames after it are graphics/anim_meadow_1.png and _2.png (3 steps in all).
TORCH = 7
TEMPLATE_METATILES = METATILES + [("torch", (128, 129, 130, 131), 1, "empty")]
TORCH_FRAMES = 3
def torch_tiles(frame: int) -> dict[int, list[str]]:
    """Tiles 128 to 131 of one frame as text pictures: a flame that sways and flickers over a stick."""
    tip = (1, 0, 2)[frame % 3]
    sway = (0, 1, -1)[frame % 3]
    flame = [[0] * 16 for _ in range(8)]
    for y in range(tip, 8):
        w = min(4, y - tip + 1)
        c = 8 + sway * (7 - y) // 4
        for x in range(16):
            if abs(x - c) < w:
                flame[y][x] = 2 if abs(x - c) < w - 1 and y >= tip + 2 else 1
    pics = {}
    for half in (0, 1):
        pics[128 + half] = ["".join(".123"[flame[y][half * 8 + x]] for x in range(8)) for y in range(8)]
        pics[130 + half] = ["".join("3" if (x >= 6 if half == 0 else x <= 1) else "." for x in range(8)) for y in range(8)]
    return pics
def template_tileset_png(path: Path) -> None:
    tiles = [tile_rows(torch_tiles(0).get(n, TILE_PICTURES.get(n, ["........"] * 8)) if n >= 128 or n < 16 else ["........"] * 8) for n in range(256)]
    write_indexed(path, *sheet(tiles, 16))
def torch_frame_png(path: Path, frame: int) -> None:
    pics = torch_tiles(frame)
    tiles = [tile_rows(pics.get(128 + k, ["........"] * 8)) for k in range(128)]
    write_indexed(path, *sheet(tiles, 16))
TOUR_METATILES = METATILES + [("door_top", (16, 17, 18, 19), 1, "empty"), ("door_bottom", (18, 19, 18, 19), 1, "empty")]    # the tour's Door picture (not solid)
DOOR_TOP, DOOR_BOTTOM = 7, 8
# an approximate RGB for each NES colour the template uses, for the Tiled preview only
NES_RGB = {0x21: (60, 188, 252), 0x11: (0, 88, 248), 0x1A: (0, 168, 0), 0x17: (172, 124, 0), 0x07: (120, 44, 8), 0x16: (216, 40, 0), 0x06: (136, 20, 0),
           0x27: (248, 152, 56), 0x37: (252, 224, 168), 0x2A: (88, 216, 84), 0x3C: (164, 228, 252)}
PALETTES = [[0x1A, 0x17, 0x07], [0x16, 0x27, 0x06], [0x37, 0x17, 0x07]]    # the three background palettes of the Area
BACKDROP = 0x11


def metatiles_preview(path: Path, tsx: Path, metatiles: list = METATILES, pictures: dict | None = None) -> None:
    """A picture of every Metatile and a Tiled tileset (.tsx) that uses it, so a Room can be painted in Tiled. `pictures` replaces TILE_PICTURES (task 14.1: the template's torch Tiles)."""
    pictures = TILE_PICTURES if pictures is None else pictures
    n = len(metatiles)
    img = Image.new("RGB", (16 * n, 16))
    for i, (_name, tiles, pal, _coll) in enumerate(metatiles):
        colours = [NES_RGB[BACKDROP]] + [NES_RGB[c] for c in PALETTES[pal]]
        for t, tile in enumerate(tiles):
            rows = tile_rows(pictures.get(tile, ["........"] * 8))
            for r in range(8):
                for c in range(8):
                    img.putpixel((16 * i + t % 2 * 8 + c, t // 2 * 8 + r), colours[rows[r][c]])
    write_png(path, img.width, img.height, 2, img.tobytes())
    tsx.write_text(f'<?xml version="1.0" encoding="UTF-8"?>\n<tileset version="1.10" tiledversion="1.10.2" name="metatiles" tilewidth="16" '
                   f'tileheight="16" tilecount="{n}" columns="{n}">\n <image source="metatiles.png" width="{16 * n}" height="16"/>\n</tileset>\n')


# --------------------------------------------------------------------------------------------- the Rooms
class Grid:
    def __init__(self, width: int, height: int, fill: int = SKY):
        self.w, self.h = width, height
        self.cells = [[fill] * width for _ in range(height)]
    def put(self, row: int, col: int, kind: int) -> None:
        self.cells[row][col] = kind
    def hline(self, row: int, c0: int, c1: int, kind: int) -> None:
        for c in range(c0, c1 + 1):
            self.put(row, c, kind)
    def vline(self, col: int, r0: int, r1: int, kind: int) -> None:
        for r in range(r0, r1 + 1):
            self.put(r, col, kind)
    def flat(self) -> list[int]:
        return [k + 1 for row in self.cells for k in row]          # Tiled cell value = Metatile index + firstgid (1)


def tiled_map(room_type: str, grid: Grid, entry: tuple[int, int], doorways: list[dict]) -> dict:
    objects = []
    for n, d in enumerate(doorways, 1):
        d = dict(d)       # R11.21: every Doorway region is 8 pixels deep and flush with its Room edge; the span along the edge is kept
        if d["direction"] == "left":
            d["x"], d["w"] = 0, 8
        elif d["direction"] == "right":
            d["x"], d["w"] = 16 * grid.w - 8, 8
        elif d["direction"] == "up":
            d["y"], d["h"] = 0, 8
        else:
            d["y"], d["h"] = 16 * grid.h - 8, 8
        objects.append({"id": n, "class": "Doorway", "name": d["name"], "x": d["x"], "y": d["y"], "width": d["w"], "height": d["h"], "visible": True,
                        "properties": [{"name": "direction", "type": "string", "value": d["direction"]},
                                       {"name": "entry_x", "type": "int", "value": d["entry"][0]},
                                       {"name": "entry_y", "type": "int", "value": d["entry"][1]}]})
    return {"type": "map", "orientation": "orthogonal", "infinite": False, "width": grid.w, "height": grid.h, "tilewidth": 16, "tileheight": 16,
            "properties": [{"name": "room_type", "type": "string", "value": room_type},
                           {"name": "entry_x", "type": "int", "value": entry[0]}, {"name": "entry_y", "type": "int", "value": entry[1]}],
            "tilesets": [{"firstgid": 1, "source": "metatiles.tsx"}],
            "layers": [{"type": "tilelayer", "name": "metatiles", "width": grid.w, "height": grid.h, "data": grid.flat(), "visible": True, "opacity": 1, "x": 0, "y": 0},
                       {"type": "objectgroup", "name": "things", "objects": objects, "visible": True, "opacity": 1, "x": 0, "y": 0}]}


STAND = 24         # the Player's frame is 24 pixels high, so standing on a floor whose top is at y means entry_y = y - 24


def room_start(width: int = 48) -> dict:
    """Room 0, Horizontal_Scrolling, `width` Metatiles (32 to 256) by 13. A ground, brick walls at both ends, a Doorway on the right."""
    g = Grid(width, 13)
    for c in range(2, width - 2, 8):                       # the wall pattern: a pair of wall Metatiles every 8 columns, as a frieze
        for r in range(1, 5):
            g.put(r, c, WALL)
            g.put(r, c + 1, WALL)
    g.hline(11, 0, width - 1, GROUND)                      # two ground rows, 11 and 12 (floor top y = 176)
    g.hline(12, 0, width - 1, GROUND)
    g.vline(0, 0, 10, BRICK)                               # no walkable outermost column (R10.23)
    g.vline(width - 1, 0, 8, BRICK)                        # ...except the Doorway on the right, rows 9 and 10
    for c0, row, length in ((6, 8, 4), (14, 6, 5), (23, 8, 4), (31, 5, 5), (width - 14, 8, 4)):
        if c0 + length <= width - 2:                       # a narrow Room has fewer ledges
            g.hline(row, c0, c0 + length - 1, PLANK)
    g.vline(19, 9, 10, BRICK)                              # a low step of two bricks
    g.vline(20, 10, 10, BRICK)
    right = {"name": "east", "x": 16 * width - 16, "y": 144, "w": 16, "h": 32, "direction": "right", "entry": (16, 152)}   # the Player arrives in the hub
    return tiled_map("Horizontal_Scrolling", g, (24, 11 * 16 - STAND), [right])
def add_game_content(start: dict, hub: dict) -> None:
    """Task 14.1: the game's content in the template's Rooms. Two torches on the floor of `start` (the animated Metatile), a Patrol Enemy `walker` there, and the Item `canteen` in `hub`."""
    cells = start["layers"][0]["data"]
    width = start["width"]
    for col in (4, 12):
        cells[10 * width + col] = TORCH + 1
    start["layers"][1]["objects"].append({"id": 20, "class": "Enemy", "name": "walker", "x": 400, "y": 168, "width": 0, "height": 0, "visible": True})
    hub["layers"][1]["objects"].append({"id": 20, "class": "Item", "name": "canteen", "x": 200, "y": 160, "width": 0, "height": 0, "visible": True})


def room_climb(height: int = 40) -> dict:
    """Room 1, Vertical_Scrolling, 16 by `height` Metatiles (26 to 240). A ladder up the middle with ledges on both sides, a Doorway at the bottom."""
    g = Grid(16, height)
    for r in range(3, height - 3, 6):                      # the wall pattern, on both sides of the ladder
        for c in (2, 4, 10, 12):
            g.put(r, c, WALL)
    g.vline(0, 0, height - 1, BRICK)
    g.vline(15, 0, height - 1, BRICK)
    g.hline(0, 0, 15, BRICK)
    g.hline(height - 1, 1, 14, GROUND)                     # the two bottom rows are ground, except through the Doorway's ladder
    g.hline(height - 2, 1, 14, GROUND)
    g.vline(7, 1, height - 1, LADDER)
    for n, r in enumerate(range(height - 6, 2, -4)):       # a ledge every 4 rows, left then right
        if n % 2 == 0:
            g.hline(r, 1, 6, PLANK)
        else:
            g.hline(r, 8, 14, PLANK)
    down = {"name": "down", "x": 112, "y": 16 * height - 16, "w": 16, "h": 16, "direction": "down", "entry": (112, 24)}    # arrives in the hub on its ladder
    return tiled_map("Vertical_Scrolling", g, (48, 16 * (height - 2) - STAND), [down])


def room_hub(width: int = 16, height: int = 13) -> dict:
    """Room 2, Non_Scrolling, 16 by 13 Metatiles (the only legal size): the joint of the other two Rooms, and since task 8.7 the Room of the playable demo.
    Doorway left (to Room 0), up (to Room 1). Full jump 38.25 px, Tap_Jump 20.25 px with the template physics, the floor top is at y = 176 (two ground rows, 11 and 12):
      row 9  (top y 144, rise 32 from the floor)  plank A, columns 3 to 5: needs a Full_Jump; Drop_Through (nothing solid below it)
      row 7  (top y 112, rise 64 from the floor)  plank B, columns 8 to 10: reachable only from A (rise 32)
      row 5  (top y  80)                          plank C, columns 10 to 11 and 13 to 14, with a one Metatile gap (column 12): reachable from B (rise 32)
      row 8  (y 128 to 143)                       a brick block, columns 11 to 12: the ceiling block, 10 px above a standing Player's head
      row 10                                      spikes (hazard), column 9, on the floor between the entry and the right wall: jump over them
    No pit: the floor and both walls are solid except the left Doorway opening (rows 9 and 10), which the Player cannot fall through."""
    g = Grid(width, height)
    g.hline(height - 1, 0, width - 1, GROUND)
    g.hline(height - 2, 0, width - 1, GROUND)
    g.vline(width - 1, 0, height - 3, BRICK)
    g.vline(0, 0, 8, BRICK)                                # the Doorway on the left, rows 9 and 10
    g.hline(0, 1, width - 2, BRICK)                        # a ceiling with an opening over the ladder (column 7)
    g.put(0, 7, LADDER)
    g.vline(7, 1, height - 3, LADDER)
    for r, c0, c1 in ((1, 2, 5), (2, 9, 13)):              # the wall pattern
        g.hline(r, c0, c1, WALL)
    g.hline(9, 3, 5, PLANK)                                # A
    g.hline(7, 8, 10, PLANK)                               # B
    g.hline(5, 10, 11, PLANK)                              # C, left part
    g.hline(5, 13, 14, PLANK)                              # C, right part: the gap is column 12
    g.hline(8, 11, 12, BRICK)                              # the ceiling block
    g.put(10, 9, SPIKES)
    left = {"name": "west", "x": 0, "y": 144, "w": 16, "h": 32, "direction": "left", "entry": (16 * 48 - 32, 152)}      # arrives in Room 0 near its right end
    up = {"name": "up", "x": 112, "y": 0, "w": 16, "h": 16, "direction": "up", "entry": (112, 16 * 40 - 48)}              # arrives in Room 1 on its ladder
    return tiled_map("Non_Scrolling", g, (96, 16 * 11 - STAND), [left, up])


def fix_partner_entries(start: dict, climb: dict, hub: dict) -> None:
    """The entry of a Doorway lies in the Room it leads to, so it depends on that Room's size: set them from the real sizes."""
    pw, ph = start["width"] * 16, climb["height"] * 16
    def doorway(room: dict, name: str) -> list:
        return next(o for o in room["layers"][1]["objects"] if o["name"] == name)["properties"]
    def set_entry(props: list, x: int, y: int) -> None:
        for p in props:
            if p["name"] == "entry_x":
                p["value"] = x
            if p["name"] == "entry_y":
                p["value"] = y
    set_entry(doorway(hub, "west"), pw - 32, 152)             # hub.west leads into Room 0, flush against its right Doorway (region x pw - 16): the frame ends at the region
    set_entry(doorway(hub, "up"), 112, ph - 48)               # hub.up leads into Room 1 on the ladder at its bottom
    set_entry(doorway(start, "east"), 16, 152)                # start.east leads into the hub, flush against its west Doorway (region x 0 to 15)
    set_entry(doorway(climb, "down"), 112, 24)                # climb.down leads into the hub, on its ladder below the up Doorway


def make_rooms(width: int = 48, height: int = 40) -> dict[str, dict]:
    start, climb, hub = room_start(width), room_climb(height), room_hub()
    fix_partner_entries(start, climb, hub)
    add_game_content(start, hub)
    return {"start": start, "climb": climb, "hub": hub}



# --------------------------------------------------------------------------------------------- the tour (task 9.6, `--tour`)
# A second Game_Project, `games/tour`: a copy of games/template (its config files, graphics, `start` and `hub`) plus the tour content. The template is only read.
# Area 1 MEADOW: start (Horizontal_Scrolling, Room 0), climb (Vertical_Scrolling, Room 1), hub (Non_Scrolling, Room 2). Area 2 CANYON: arrival (Non_Scrolling, Room 3),
# corridor (Horizontal_Scrolling, Room 4), vault (Non_Scrolling, Room 5). Connections (both ways): start.east - hub.west and hub.up - climb.down (Transition_Scroll),
# climb.up - arrival.down (Fade_Transition with the Area_Intro), arrival.east - corridor.west (Transition_Scroll), corridor.gate - vault.gate (a Door: Fade_Transition).
TOUR_CLIMB_HEIGHT = 31         # Metatiles: odd, so that ledges every two rows from the entry plank (row 29) end at row 3, under the top Doorway
TOUR_CORRIDOR_WIDTH = 64       # Metatiles (1,024 pixels, even: R10.25)
HOLE_COL = 7                   # the column (pixels 112 to 127) of the Doorways at the bottom and the top of the climb and of the arrival Room


def room_tour_climb(height: int = TOUR_CLIMB_HEIGHT) -> dict:
    """Room 1, Vertical_Scrolling, 16 by `height` Metatiles. A column of planks (one-way platforms) every 2 rows, alternately on the left (columns 1 to 8) and on the
    right (columns 7 to 14), so that two columns overlap and the next ledge is straight above: a rise of 32 pixels, which only a Full_Jump (38.25 px) reaches. No ladder.
    Bottom: a Doorway in the hole at column 7 of the bottom ground row, with a plank in the upper ground row (row height-2) to stand on: down plus A drops through it. Top: a Doorway in the
    hole at column 7 of row 0, reached by jumping up from the plank at row 3."""
    g = Grid(16, height)
    for r in range(3, height - 3, 6):                      # the wall pattern
        for c in (2, 4, 10, 12):
            g.put(r, c, WALL)
    g.vline(0, 0, height - 1, BRICK)
    g.vline(15, 0, height - 1, BRICK)
    g.hline(0, 0, 15, BRICK)
    g.put(0, HOLE_COL, SKY)                                # the top Doorway opening
    for row in (height - 1, height - 2):
        g.hline(row, 1, 14, GROUND)
    g.put(height - 1, HOLE_COL, SKY)                       # the bottom Doorway opening, in the bottom ground row only
    g.put(height - 2, HOLE_COL, PLANK)                     # the entry plank, flush with the floor (the Player lands 2 Metatiles above the bottom edge)
    for n, r in enumerate(range(height - 4, 2, -2)):       # rows height-4 down to 3
        if n % 2 == 0:
            g.hline(r, 1, 8, PLANK)
        else:
            g.hline(r, 7, 14, PLANK)
    down = {"name": "down", "x": 16 * HOLE_COL, "y": 16 * height - 16, "w": 16, "h": 16, "direction": "down", "entry": (16 * HOLE_COL, 8)}        # task 30: 24 before, the hub has 12 rows; climb.down leads into the hub, on its ladder column below the up Doorway (as in the template)
    up = {"name": "up", "x": 16 * HOLE_COL, "y": 0, "w": 16, "h": 16, "direction": "up", "entry": (16 * HOLE_COL, 16 * 11 - STAND)}
    return tiled_map("Vertical_Scrolling", g, (16 * HOLE_COL, 16 * (height - 2) - STAND), [down, up])


def room_arrival() -> dict:
    """Room 3, Non_Scrolling, 16 by 13. A Doorway down in the hole at column 7 of the two ground rows (a plank above it to stand on) and a Doorway right (rows 9 and 10)."""
    g = Grid(16, 13)
    for row in (11, 12):
        g.hline(row, 0, 15, GROUND)
    g.put(12, HOLE_COL, SKY)                               # the hole in the bottom ground row only
    g.put(11, HOLE_COL, PLANK)                             # the entry plank, flush with the floor
    g.vline(0, 0, 10, BRICK)
    g.vline(15, 0, 8, BRICK)                               # the Doorway on the right, rows 9 and 10
    g.hline(0, 1, 14, BRICK)
    for r, c0, c1 in ((2, 2, 5), (3, 9, 13)):              # the wall pattern
        g.hline(r, c0, c1, WALL)
    g.hline(7, 3, 5, PLANK)                                # a ledge, for the look of the Room
    g.put(10, 4, SPIKES)                                   # part 4: the Canyon's hazard (a death with SELECT needs one), left of the entry and out of the way east
    down = {"name": "down", "x": 16 * HOLE_COL, "y": 192, "w": 16, "h": 16, "direction": "down", "entry": (16 * HOLE_COL, 16 * 3 - STAND)}
    east = {"name": "east", "x": 240, "y": 144, "w": 16, "h": 32, "direction": "right", "entry": (16, 152)}
    return tiled_map("Non_Scrolling", g, (96, 16 * 11 - STAND), [down, east])


def room_corridor(width: int = TOUR_CORRIDOR_WIDTH) -> dict:
    """Room 4, Horizontal_Scrolling, `width` by 13 Metatiles. A flat floor, brick at both ends, a Doorway on the left (rows 9 and 10) and a Door (16 by 32 pixels,
    grid aligned, on empty Metatiles in front of the wall pattern) near the far end."""
    g = Grid(width, 13)
    for c in range(4, width - 4, 8):                       # the wall pattern, a frieze
        for r in range(1, 5):
            g.put(r, c, WALL)
            g.put(r, c + 1, WALL)
    g.hline(11, 0, width - 1, GROUND)
    g.hline(12, 0, width - 1, GROUND)
    g.vline(0, 0, 8, BRICK)                                # the Doorway on the left, rows 9 and 10
    g.vline(width - 1, 0, 10, BRICK)
    for c0, row, length in ((12, 8, 4), (24, 7, 5), (38, 8, 4), (48, 6, 4)):
        g.hline(row, c0, c0 + length - 1, PLANK)
    g.put(9, width - 6, DOOR_TOP)                         # the Door's picture, two empty Metatiles under its region
    g.put(10, width - 6, DOOR_BOTTOM)
    west = {"name": "west", "x": 0, "y": 144, "w": 16, "h": 32, "direction": "left", "entry": (16 * 14, 152)}
    door_x = 16 * (width - 6)
    doc = tiled_map("Horizontal_Scrolling", g, (32, 152), [west])
    doc["layers"][1]["objects"].append({"id": 2, "class": "Door", "name": "gate", "x": door_x, "y": 144, "width": 16, "height": 32, "visible": True,
                                        "properties": [{"name": "entry_x", "type": "int", "value": 16 * 7},
                                                       {"name": "entry_y", "type": "int", "value": 152}]})
    return doc


def room_vault() -> dict:
    """Room 5, Non_Scrolling, 16 by 13. One closed screen with a floor and a Door (the way back) at column 7."""
    g = Grid(16, 13)
    g.hline(11, 0, 15, GROUND)
    g.hline(12, 0, 15, GROUND)
    g.vline(0, 0, 10, BRICK)
    g.vline(15, 0, 10, BRICK)
    g.hline(0, 1, 14, BRICK)
    for r, c0, c1 in ((2, 2, 5), (2, 10, 13), (4, 4, 11)):    # the wall pattern
        g.hline(r, c0, c1, WALL)
    g.hline(8, 11, 13, PLANK)
    g.put(9, 7, DOOR_TOP)
    g.put(10, 7, DOOR_BOTTOM)
    doc = tiled_map("Non_Scrolling", g, (16 * 7, 152), [])
    doc["layers"][1]["objects"].append({"id": 1, "class": "Door", "name": "gate", "x": 16 * 7, "y": 144, "width": 16, "height": 32, "visible": True,
                                        "properties": [{"name": "entry_x", "type": "int", "value": 16 * (TOUR_CORRIDOR_WIDTH - 6)},
                                                       {"name": "entry_y", "type": "int", "value": 152}]})
    return doc


def tour_rooms(template: Path, height: int = TOUR_CLIMB_HEIGHT, width: int = TOUR_CORRIDOR_WIDTH) -> dict[str, dict]:
    """The six Rooms: `start` and `hub` are read from the template (`hub` keeps its Rooms and gets only the Entry_Position of its up Doorway, which now leads to the
    plank at the bottom of the new climb), the other four are made here."""
    rooms = {n: json.loads((template / "maps" / f"{n}.json").read_text()) for n in ("start", "hub")}
    for o in rooms["hub"]["layers"][1]["objects"]:
        if o["name"] == "up":
            for p in o["properties"]:
                if p["name"] == "entry_x":
                    p["value"] = 16 * HOLE_COL
                if p["name"] == "entry_y":
                    p["value"] = 16 * (height - 2) - STAND
    # Part 4: the hub's up Doorway (over the ladder column) cannot be reached on foot before ladders exist (task 18.3): plank C is 96 pixels below it. A plank D, row 2 (top 32; row 3 before task 30),
    # columns 7 to 10, is one rise of 32 above plank C (column 10) and puts the head of a Full_Jump from column 7 into the Doorway. Nothing else in the hub changes.
    data = rooms["hub"]["layers"][0]["data"]
    for c in range(7, 11):
        data[2 * 16 + c] = PLANK + 1
    rooms.update({"climb": room_tour_climb(height), "arrival": room_arrival(), "corridor": room_corridor(width), "vault": room_vault()})
    return rooms


TOUR_AREAS = """# Two Areas, six Rooms. The order of `rooms` is the Room index: start 0, climb 1, hub 2 (Meadow), arrival 3, corridor 4, vault 5 (Canyon).
# NES colours are numbers 0 to 63. Background palette 3 belongs to the HUD, so only palettes 0 to 2 are listed. Both Areas share graphics/tiles.png.
areas:
  - name: Meadow
    tileset: graphics/tiles.png
    backdrop: 17                  # blue sky
    background_palettes:
      - [26, 23, 7]               # palette 0: grass, dirt, dark soil (the ground)
      - [22, 39, 6]               # palette 1: brick red, orange, dark red (bricks and the wall pattern)
      - [55, 23, 7]               # palette 2: cream, brown, dark brown (planks)
    sprite_palettes:
      - [22, 39, 48]              # palette 0: the Player
      - [39, 55, 48]              # palette 1: shots and sparks
      - [26, 42, 48]
      - [18, 33, 48]
    music: meadow
    rooms: [start, climb, hub]
  - name: Canyon
    tileset: graphics/tiles.png
    backdrop: 23                  # sandy orange sky
    background_palettes:
      - [39, 23, 8]               # palette 0: orange rock, brown, dark brown (the ground)
      - [6, 22, 7]                # palette 1: dark red, red, brown (bricks and the wall pattern)
      - [55, 39, 23]              # palette 2: cream, orange, brown (planks)
    sprite_palettes:
      - [22, 39, 48]              # palette 0: the Player
      - [39, 55, 48]              # palette 1: shots and sparks
      - [26, 42, 48]
      - [18, 33, 48]
    music: canyon
    rooms: [arrival, corridor, vault]
"""
TOUR_CONNECTIONS = """# Which Doorway or Door leads to which, both ways (R11.12, R11.27).
# start - hub and hub - climb: Transition_Scroll (same Area). climb - arrival: Fade_Transition with the Area_Intro (two Areas, R11.8).
# arrival - corridor: Transition_Scroll. corridor - vault: a Door, Fade_Transition without the Area_Intro (R11.22).
# start (Horizontal_Scrolling) and climb (Vertical_Scrolling) connect only through hub (Non_Scrolling), and so do arrival and corridor through arrival (R11.6, R11.7).
connections:
  - {room: start, doorway: east, to_room: hub, to_doorway: west}
  - {room: hub, doorway: west, to_room: start, to_doorway: east}
  - {room: hub, doorway: up, to_room: climb, to_doorway: down}
  - {room: climb, doorway: down, to_room: hub, to_doorway: up}
  - {room: climb, doorway: up, to_room: arrival, to_doorway: down}
  - {room: arrival, doorway: down, to_room: climb, to_doorway: up}
  - {room: arrival, doorway: east, to_room: corridor, to_doorway: west}
  - {room: corridor, doorway: west, to_room: arrival, to_doorway: east}
doors:
  - {room: corridor, door: gate, to_room: vault, to_door: gate}
  - {room: vault, door: gate, to_room: corridor, to_door: gate}
"""
TOUR_AUDIO = """# The tour's three tracks (task 9.6 part 3). meadow is Mars (SketchyLogic, CC0 1.0), canyon is the Theme of spike_sample.txt, intro is Blip of spike_sample.txt, the
# stand-in Area_Intro jingle (R46.1, task 13.4). The three files are written by make_template.py (see audio/SOURCE.md); the Build_Tool merges them into one project, song k = track k.
tracks:
  - {name: meadow, file: audio/meadow.txt}
  - {name: canyon, file: audio/canyon.txt}
  - {name: intro, file: audio/intro.txt}
title_music: meadow
ready_jingle: meadow
game_over_jingle: meadow
area_intro_jingle: intro
"""
MARS_FILE = ROOT / "test_harness" / "fixtures" / "audio" / "third_party" / "sketchylogic-nes-shooter" / "mars-2a03-nodpcm.txt"
SPIKE_SAMPLE = ROOT / "test_harness" / "fixtures" / "audio" / "spike_sample.txt"
TOUR_AUDIO_SOURCE = """# Audio of the tour
Three tracks, one FamiStudio text export each. `config/audio.yaml` lists them; the Build_Tool merges them into one project (song 0 meadow, 1 canyon, 2 intro).
| File | Used for | What it is |
|---|---|---|
| `meadow.txt` | the Meadow Area music (song 0) | **Mars** from "NES Shooter Music (5 tracks, 3 jingles)", see below |
| `canyon.txt` | the Canyon Area music (song 1) | the `Theme` song of the project's own `test_harness/fixtures/audio/spike_sample.txt` (original test data, CC0), in FamiTracker tempo |
| `intro.txt` | the Area_Intro jingle (song 2), a stand-in | the `Blip` song of the same file, in FamiTracker tempo. The real jingle comes with task 13.4 and R46.1 |
## meadow.txt: Mars
| Field | Value |
|---|---|
| Title | Mars (a track of "NES Shooter Music (5 tracks, 3 jingles)") |
| Author | SketchyLogic |
| URL | https://opengameart.org/content/nes-shooter-music-5-tracks-3-jingles |
| License | CC0 1.0 (public domain dedication), confirmed by the user on the page above on 2026-12-03 |
| Derivation | `Mars.ftm` (FamiTracker) was exported with the pinned FamiStudio 4.5.4 (`famistudio-txt-export`) and reduced to the 2A03 channels, because an MMC3 board has no expansion audio: `build_tool/nesbuild/strip_expansion.py --no-dpcm` removed the VRC6 channels and instruments and the DPCM channel and sample (DPCM is not supported, design.md section 11 item 15). The 2A03 channels are unchanged. `meadow.txt` is a byte-for-byte copy of `test_harness/fixtures/audio/third_party/sketchylogic-nes-shooter/mars-2a03-nodpcm.txt` (see the SOURCE.md there). |
The user lifted the project's third-party audio rule for Mars and for `games/tour` only (see `test_harness/fixtures/audio/third_party/README.md`).
## canyon.txt and intro.txt
Derived by `build_tool/scripts/make_template.py` from `spike_sample.txt`, one song each. The file is in FamiStudio tempo, and Mars needs FamiTracker tempo (137 and speed 5, 5.47 frames a row), which a FamiStudio-tempo song cannot share a Sound_Engine with. So the two songs were re-written in FamiTracker tempo with the same timing in frames: `Theme` has tempo 150, speed 10 (10 frames a row, times and durations divided by 10); `Blip` has tempo 150, speed 2 (2 frames a row, times and durations and the pattern length divided by 2). Notes, instruments and envelopes are unchanged.
"""


def derive_spike_songs() -> tuple[str, str]:
    """(canyon.txt, intro.txt): the Theme and the Blip song of spike_sample.txt, each alone, in FamiTracker tempo (Theme: tempo 150, speed 10; Blip: tempo 150, speed 2) with the same timing in frames."""
    import re
    lines = SPIKE_SAMPLE.read_text().rstrip("\n").split("\n")
    head: list[str] = []
    songs: dict[str, list[str]] = {}
    cur = None
    for ln in lines:
        if ln.startswith("\tSong "):
            cur = "canyon" if 'Name="Theme"' in ln else "intro"
            songs[cur] = []
        (songs[cur] if cur else head).append(ln)

    def convert(body: list[str], divisor: int, speed: int) -> str:
        out = []
        for ln in head + body:
            if ln.startswith("Project "):
                ln = ln.replace('TempoMode="FamiStudio"', 'TempoMode="FamiTracker"')
            elif ln.startswith("\tSong "):
                ln = re.sub(r' NoteLength="\d+" Groove="\d+" GroovePaddingMode="\w+"', f' FamiTrackerTempo="150" FamiTrackerSpeed="{speed}"', ln)
                ln = re.sub(r'PatternLength="(\d+)"', lambda m: f'PatternLength="{int(m.group(1)) // divisor if divisor == 2 else m.group(1)}"', ln)
            else:
                ln = re.sub(r'(Time|Duration)="(\d+)"', lambda m: f'{m.group(1)}="{int(m.group(2)) // divisor}"', ln)
            out.append(ln)
        return "\n".join(out) + "\n"
    return convert(songs["canyon"], 10, 10), convert(songs["intro"], 2, 2)
TOUR_GAME = """# The tour's identity. `id` names the ROM file (build/tour-tour/tour-tour.nes, `nesbuild build games/tour --tour`).
id: tour
config_version: 1
title: Tour
player_sprite: hero
"""
TOUR_TEXT_AREAS = "areas:\n  Meadow: MEADOW\n  Canyon: CANYON\n"


def write_tour(out: Path, template: Path) -> None:
    """Write the Game_Project `out` (games/tour): the template's files (read only), then the tour's own."""
    import shutil
    for sub in ("config", "graphics"):
        shutil.copytree(template / sub, out / sub, dirs_exist_ok=True)
    for sub in ("audio", "hooks"):
        (out / sub).mkdir(parents=True, exist_ok=True)
    (out / "hooks" / ".gitkeep").write_text("")                                         # git does not keep an empty directory, and the loader needs hooks/
    (out / "maps").mkdir(parents=True, exist_ok=True)
    c = out / "config"
    tileset_png(out / "graphics" / "tiles.png", TOUR_TILES_DOWN)                       # the template's picture plus a third row for the Door
    metatiles_preview(out / "maps" / "metatiles.png", out / "maps" / "metatiles.tsx", TOUR_METATILES)
    (c / "metatiles.yaml").write_text((template / "config" / "metatiles.yaml").read_text()
                                      + "  - {name: door_top, tiles: [16, 17, 18, 19], palette: 1}                  # the Door's picture, not solid\n"
                                      + "  - {name: door_bottom, tiles: [18, 19, 18, 19], palette: 1}\n")
    (c / "areas.yaml").write_text(TOUR_AREAS)
    (c / "connections.yaml").write_text(TOUR_CONNECTIONS)
    (c / "audio.yaml").write_text(TOUR_AUDIO)
    canyon, intro = derive_spike_songs()
    (out / "audio" / "meadow.txt").write_bytes(MARS_FILE.read_bytes())
    (out / "audio" / "canyon.txt").write_text(canyon)
    (out / "audio" / "intro.txt").write_text(intro)
    (out / "audio" / "SOURCE.md").write_text(TOUR_AUDIO_SOURCE)
    (c / "game.yaml").write_text(TOUR_GAME)
    text = (template / "config" / "text.yaml").read_text().replace("TEMPLATE GAME", "TOUR")
    head = text.split("areas:")[0]
    (c / "text.yaml").write_text(head + TOUR_TEXT_AREAS)
    for name, doc in tour_rooms(template).items():
        (out / "maps" / f"{name}.json").write_text(json.dumps(doc, indent=1) + "\n")
    trim_written(out)

# --------------------------------------------------------------------------------------------- writing
def write_graphics(out: Path) -> None:
    g = out / "graphics"
    template_tileset_png(g / "tiles.png")
    for f in range(1, TORCH_FRAMES):
        torch_frame_png(g / f"anim_meadow_{f}.png", f)
    hud_layout_png(g / "hud.png")
    hero_png(g / "hero.png")
    spark_png(g / "spark.png")
    metatiles_preview(out / "maps" / "metatiles.png", out / "maps" / "metatiles.tsx", TEMPLATE_METATILES, {**TILE_PICTURES, **torch_tiles(0)})


def write_maps(out: Path, width: int = 48, height: int = 40, only: tuple[str, ...] = ()) -> None:
    """Write the three Tiled maps, or only the named ones (`only`; the other maps may hold edits made in Tiled)."""
    for name, doc in make_rooms(width, height).items():
        if only and name not in only:
            continue
        (out / "maps").mkdir(parents=True, exist_ok=True)
        (out / "maps" / f"{name}.json").write_text(json.dumps(doc, indent=1) + "\n")
    trim_written(out)


def trim_written(out: Path, keep_state: bool = True) -> None:
    """Task 30: the maps above are drawn 13 rows tall; the 48-pixel HUD_Band leaves 12 (R10.9). Remove the top row the way build_tool/scripts/trim_room_row.py did for games/."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import trim_room_row
    state = out / "config" / "starting_state.yaml"
    kept = state.read_bytes() if keep_state and state.exists() else None      # copied from the committed (already trimmed) files: not trimmed twice
    problems = trim_room_row.trim_project(out)
    if kept is not None:
        state.write_bytes(kept)
    if problems:
        raise SystemExit("trim_room_row: " + "; ".join(problems))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=ROOT / "games" / "template", help="the Game_Project directory (default games/template)")
    ap.add_argument("--maps", action="store_true", help="also write the three Tiled maps (erases edits made in Tiled)")
    ap.add_argument("--only", nargs="+", choices=("start", "climb", "hub"), default=(), help="with --maps: write only these maps (the hub Room is the one of task 8.7)")
    ap.add_argument("--width", type=int, default=48, help="width of Room 0 in Metatiles (32 to 256)")
    ap.add_argument("--height", type=int, default=40, help="height of Room 1 in Metatiles (26 to 240)")
    ap.add_argument("--tour", action="store_true", help="write the Game_Project games/tour (task 9.6): a copy of games/template plus six Rooms in two Areas; --out names another directory, the template is only read")
    a = ap.parse_args()
    if a.tour:
        write_tour(a.out if a.out != ROOT / "games" / "template" else ROOT / "games" / "tour", TEMPLATE_BASE)
        return
    write_graphics(a.out)
    if a.maps:
        write_maps(a.out, a.width, a.height, tuple(a.only))


if __name__ == "__main__":
    main()
