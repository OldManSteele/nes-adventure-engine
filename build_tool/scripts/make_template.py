"""Makes the pictures and the three Rooms of `games/template` (task 7.9, part B).

    .venv/bin/python build_tool/scripts/make_template.py            # writes the PNG files into games/template/graphics and maps
    .venv/bin/python build_tool/scripts/make_template.py --maps     # also rewrites the three Tiled maps (this erases edits made in Tiled)
    .venv/bin/python build_tool/scripts/make_template.py --out DIR  # write into another Game_Project directory

The pictures are drawn here from text, so they can be reviewed as text and rebuilt byte for byte:
  graphics/tiles.png   the Area tileset: 16 Tiles (8 across, 2 down), 4 colours (indices 0 to 3)
  graphics/hud.png     the HUD bank: 128 Tiles (16 across, 8 down); Tile n is the character with ASCII code n + 32 (Tile 0 is a space,
                       Tile 16 is '0', Tile 33 is 'A'); only digits and capital letters are drawn, the other Tiles stay blank
  graphics/hero.png    the Player sprite sheet: two frames of 2 x 3 Tiles
  graphics/spark.png   the projectile sprite: one Tile
  maps/metatiles.png, maps/metatiles.tsx   the Metatiles as a Tiled tileset (a picture to paint with; the game never reads them)
The Rooms are `room_start` (Horizontal_Scrolling), `room_climb` (Vertical_Scrolling) and `room_hub` (Non_Scrolling).
The width of the first and the height of the second can be chosen, so a test can make a second Game_Project with other Room sizes."""
from __future__ import annotations
import argparse
import json
import re
import sys
from pathlib import Path
from PIL import Image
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
}
TILES_ACROSS, TILES_DOWN = 8, 2
GREY = [0, 0, 0, 85, 85, 85, 170, 170, 170, 255, 255, 255]       # the colours stored in the PNG; the build never reads them (R5.11)


def tile_rows(picture: list[str]) -> list[list[int]]:
    return [[0 if ch == "." else int(ch) for ch in row] for row in picture]


def write_indexed(path: Path, width: int, height: int, pixels: list[int], palette: list[int] = GREY) -> None:
    """Write an indexed-colour PNG. The file has no date and no software tag, so a second run gives the same bytes."""
    img = Image.new("P", (width, height))
    img.putpalette(palette)
    img.putdata(pixels)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, optimize=False)


def sheet(tiles: list[list[list[int]]], across: int) -> tuple[int, int, list[int]]:
    """Put 8 x 8 pixel Tiles in rows of `across` Tiles (row-major, as chrconv reads them)."""
    down = -(-len(tiles) // across)
    pixels = [0] * (across * 8 * down * 8)
    for n, tile in enumerate(tiles):
        for r in range(8):
            for c in range(8):
                pixels[(n // across * 8 + r) * across * 8 + n % across * 8 + c] = tile[r][c]
    return across * 8, down * 8, pixels


def tileset_png(path: Path) -> None:
    tiles = [tile_rows(TILE_PICTURES.get(n, ["........"] * 8)) for n in range(TILES_ACROSS * TILES_DOWN)]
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


def hud_png(path: Path) -> None:
    glyphs = font_glyphs()
    tiles = []
    for n in range(128):
        rows = [[0] * 8 for _ in range(8)]
        rows_bits = glyphs.get(chr(n + 32))
        if rows_bits:
            for r, bits in enumerate(rows_bits):
                for c in range(5):
                    if bits >> (4 - c) & 1:
                        rows[r][c + 1] = 1            # colour 1 of the HUD palette; one blank column left and two right, one blank row below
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
]
SKY, GROUND, BRICK, PLANK, LADDER, WALL = range(6)
# an approximate RGB for each NES colour the template uses, for the Tiled preview only
NES_RGB = {0x21: (60, 188, 252), 0x1A: (0, 168, 0), 0x17: (172, 124, 0), 0x07: (120, 44, 8), 0x16: (216, 40, 0), 0x06: (136, 20, 0),
           0x27: (248, 152, 56), 0x37: (252, 224, 168), 0x2A: (88, 216, 84), 0x3C: (164, 228, 252)}
PALETTES = [[0x1A, 0x17, 0x07], [0x16, 0x27, 0x06], [0x37, 0x17, 0x07]]    # the three background palettes of the Area
BACKDROP = 0x21


def metatiles_preview(path: Path, tsx: Path) -> None:
    """A picture of every Metatile and a Tiled tileset (.tsx) that uses it, so a Room can be painted in Tiled."""
    n = len(METATILES)
    img = Image.new("RGB", (16 * n, 16))
    for i, (_name, tiles, pal, _coll) in enumerate(METATILES):
        colours = [NES_RGB[BACKDROP]] + [NES_RGB[c] for c in PALETTES[pal]]
        for t, tile in enumerate(tiles):
            rows = tile_rows(TILE_PICTURES.get(tile, ["........"] * 8))
            for r in range(8):
                for c in range(8):
                    img.putpixel((16 * i + t % 2 * 8 + c, t // 2 * 8 + r), colours[rows[r][c]])
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)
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
    g.hline(12, 0, width - 1, GROUND)
    g.vline(0, 0, 11, BRICK)                               # no walkable outermost column (R10.23)
    g.vline(width - 1, 0, 9, BRICK)                        # ...except the Doorway on the right, rows 10 and 11
    for c0, row, length in ((6, 9, 4), (14, 7, 5), (23, 9, 4), (31, 6, 5), (width - 14, 9, 4)):
        if c0 + length <= width - 2:                       # a narrow Room has fewer ledges
            g.hline(row, c0, c0 + length - 1, PLANK)
    g.vline(19, 10, 11, BRICK)                             # a low step of two bricks
    g.vline(20, 11, 11, BRICK)
    right = {"name": "east", "x": 16 * width - 16, "y": 160, "w": 16, "h": 32, "direction": "right", "entry": (128, 168)}   # the Player arrives in the hub
    return tiled_map("Horizontal_Scrolling", g, (24, 12 * 16 - STAND), [right])


def room_climb(height: int = 40) -> dict:
    """Room 1, Vertical_Scrolling, 16 by `height` Metatiles (26 to 240). A ladder up the middle with ledges on both sides, a Doorway at the bottom."""
    g = Grid(16, height)
    for r in range(3, height - 3, 6):                      # the wall pattern, on both sides of the ladder
        for c in (2, 4, 10, 12):
            g.put(r, c, WALL)
    g.vline(0, 0, height - 1, BRICK)
    g.vline(15, 0, height - 1, BRICK)
    g.hline(0, 0, 15, BRICK)
    g.hline(height - 1, 1, 14, GROUND)                     # the bottom row is not walkable, except through the Doorway's ladder
    g.vline(7, 1, height - 1, LADDER)
    for n, r in enumerate(range(height - 5, 3, -4)):       # a ledge every 4 rows, left then right
        if n % 2 == 0:
            g.hline(r, 1, 6, PLANK)
        else:
            g.hline(r, 8, 14, PLANK)
    down = {"name": "down", "x": 112, "y": 16 * height - 16, "w": 16, "h": 16, "direction": "down", "entry": (112, 24)}    # arrives in the hub on its ladder
    return tiled_map("Vertical_Scrolling", g, (48, 16 * (height - 1) - STAND), [down])


def room_hub(width: int = 16, height: int = 13) -> dict:
    """Room 2, Non_Scrolling, 16 by 13 Metatiles (the only legal size): the joint of the other two Rooms. Doorway left (to Room 0), up (to Room 1)."""
    g = Grid(width, height)
    g.hline(height - 1, 0, width - 1, GROUND)
    g.vline(width - 1, 0, height - 2, BRICK)
    g.vline(0, 0, 9, BRICK)                                # the Doorway on the left, rows 10 and 11
    g.hline(0, 1, width - 2, BRICK)                        # a ceiling with an opening over the ladder (column 7)
    g.put(0, 7, LADDER)
    g.vline(7, 1, height - 2, LADDER)
    for r, c0, c1 in ((2, 2, 5), (3, 9, 13)):              # the wall pattern
        g.hline(r, c0, c1, WALL)
    g.hline(8, 2, 5, PLANK)
    g.hline(8, 9, 13, PLANK)
    left = {"name": "west", "x": 0, "y": 160, "w": 16, "h": 32, "direction": "left", "entry": (16 * 64 - 48, 168)}      # arrives in Room 0 near its right end
    up = {"name": "up", "x": 112, "y": 0, "w": 16, "h": 16, "direction": "up", "entry": (112, 16 * 40 - 48)}              # arrives in Room 1 on its ladder
    return tiled_map("Non_Scrolling", g, (96, 16 * 12 - STAND), [left, up])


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
    set_entry(doorway(hub, "west"), pw - 48, 168)             # hub.west leads into Room 0, within its last screen, left of its right Doorway
    set_entry(doorway(hub, "up"), 112, ph - 48)               # hub.up leads into Room 1 on the ladder at its bottom
    set_entry(doorway(start, "east"), 32, 168)                # start.east leads into the hub, inside the span of its west Doorway
    set_entry(doorway(climb, "down"), 112, 24)                # climb.down leads into the hub, on its ladder below the up Doorway


def make_rooms(width: int = 48, height: int = 40) -> dict[str, dict]:
    start, climb, hub = room_start(width), room_climb(height), room_hub()
    fix_partner_entries(start, climb, hub)
    return {"start": start, "climb": climb, "hub": hub}


# --------------------------------------------------------------------------------------------- writing
def write_graphics(out: Path) -> None:
    g = out / "graphics"
    tileset_png(g / "tiles.png")
    hud_png(g / "hud.png")
    hero_png(g / "hero.png")
    spark_png(g / "spark.png")
    metatiles_preview(out / "maps" / "metatiles.png", out / "maps" / "metatiles.tsx")


def write_maps(out: Path, width: int = 48, height: int = 40) -> None:
    for name, doc in make_rooms(width, height).items():
        (out / "maps").mkdir(parents=True, exist_ok=True)
        (out / "maps" / f"{name}.json").write_text(json.dumps(doc, indent=1) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=ROOT / "games" / "template", help="the Game_Project directory (default games/template)")
    ap.add_argument("--maps", action="store_true", help="also write the three Tiled maps (erases edits made in Tiled)")
    ap.add_argument("--width", type=int, default=48, help="width of Room 0 in Metatiles (32 to 256)")
    ap.add_argument("--height", type=int, default=40, help="height of Room 1 in Metatiles (26 to 240)")
    a = ap.parse_args()
    write_graphics(a.out)
    if a.maps:
        write_maps(a.out, a.width, a.height)


if __name__ == "__main__":
    main()
