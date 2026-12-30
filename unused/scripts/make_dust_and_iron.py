"""Makes the pictures and the Rooms of `games/dust_and_iron` (task 14.2, part B1: the Reference_Game slice, Frontier Town).
    .venv/bin/python build_tool/scripts/make_dust_and_iron.py            # writes the pictures and the Tiled maps (this erases edits made in Tiled)
    .venv/bin/python build_tool/scripts/make_dust_and_iron.py --out DIR  # write into another Game_Project directory
The config files and the audio files are written by hand and committed; the script writes only:
  graphics/tiles.png, anim_frontier_1.png, anim_frontier_2.png   the Area tileset (256 Tiles; Tiles 128 to 131 are the water, animated by two more frames)
  graphics/hud.png, hero.png, spark.png                          the HUD bank, the Player and the shot (the HUD and the shot are the template's)
  graphics/rattler.png, outlaw.png, vulture.png, armadillo.png, chief.png   the Enemies and the Boss
  maps/metatiles.png, metatiles.tsx                              the Metatiles as a Tiled tileset (a picture to paint with; the game never reads them)
  maps/*.json                                                    the twelve Rooms of Frontier Town, in the order of config/areas.yaml (part B1: street, store, stream; part B2: the others)
Pictures are drawn here from text, so they can be reviewed as text and rebuilt byte for byte (the same writer as make_template.py)."""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_template as mt                                                    # noqa: E402  (the PNG writer, the HUD bank, the shot and the Tiled map writer)
from make_template import Grid, tiled_map, write_indexed, write_png, tile_rows   # noqa: E402
ROOT = Path(__file__).resolve().parents[2]
# --------------------------------------------------------------------------------------------- the Area tileset
# Each Tile is 8 lines of 8 characters; '.' is colour 0, '1', '2' and '3' are the colours of the background palette that the Metatile uses.
CHEVRON_R = ["33333333", "12111211", "11211121", "11121112", "11211121", "12111211", "33333333", "22222222"]
CHEVRON_L = ["33333333", "11121112", "11211121", "12111211", "11211121", "11121112", "33333333", "22222222"]
ROLLERS = ["22222222", "21111112", "21322312", "21111112", "22222222", "11111111", "11111111", "11111111"]
TILE_PICTURES = {
    0: ["........"] * 8,                                                                                    # sky
    1: ["22222222", "21111112", "21111112", "21111112", "22222222", "11112111", "11112111", "22222222"],     # adobe brick, top left
    2: ["22222222", "21111112", "21111112", "21111112", "22222222", "11112111", "11112111", "22222222"],
    3: ["11112111", "11112111", "22222222", "21111112", "21111112", "21111112", "22222222", "11112111"],
    4: ["11112111", "11112111", "22222222", "21111112", "21111112", "21111112", "22222222", "11112111"],
    5: ["22222222", "21111112", "21111112", "22222222", "........", "........", "........", "........"],       # plank (platform)
    6: ["2......2", "2......2", "22222222", "2......2", "2......2", "22222222", "2......2", "2......2"],       # ladder
    7: ["2......2", "2......2", "22222222", "2......2", "2......2", "22222222", "2......2", "2......2"],
    8: ["11111111", "13131311", "22222222", "23232323", "22222222", "32222322", "22222222", "22322232"],       # street, top (sand over dirt)
    9: ["22232222", "22222322", "33222222", "22222223", "22322222", "22222232", "32222222", "22223222"],       # street, deeper
    10: ["11111112", "11111112", "11311112", "11111112", "11111112", "11111132", "11111112", "11111112"],      # boards (the front of a building), left
    11: ["21111111", "21111111", "21111111", "21113111", "21111111", "21111111", "23111111", "21111111"],       # boards, right
    12: ["........", "...22...", "...22...", "..2112..", "..2112..", "..2112..", ".211112.", ".211112."],      # spikes, top (stakes); 13 is the same
    13: ["........", "...22...", "...22...", "..2112..", "..2112..", "..2112..", ".211112.", ".211112."],
    14: ["21111112", "21111112", "21111112", "21111112", "21111112", "22222222", "22222222", "22222222"],      # spikes, base; 15 is the same
    15: ["21111112", "21111112", "21111112", "21111112", "21111112", "22222222", "22222222", "22222222"],
    20: CHEVRON_R, 21: CHEVRON_R, 22: ROLLERS, 23: ROLLERS,                                                    # belt, drifting right
    24: ["33333333", "32111111", "31211111", "31121111", "31112111", "31111211", "31111121", "31111112"],     # crate
    25: ["33333333", "11111123", "11111213", "11112113", "11121113", "11211113", "12111113", "21111113"],
    26: ["31111112", "31111121", "31111211", "31112111", "31121111", "31211111", "32111111", "33333333"],
    27: ["21111113", "12111113", "11211113", "11121113", "11112113", "11111213", "11111123", "33333333"],
    28: CHEVRON_L, 29: CHEVRON_L,                                                                              # belt, drifting left (the base is Tiles 22 and 23)
    # the wooden Door (Metatiles door_top and door_bottom, painted under every Door object, see paint_doors): a dark frame and lintel, planks with grooves, a cream handle
    16: ["33333333", "33333333"] + ["33222322"] * 6,                                                          # door top, left: the lintel and the left post
    17: ["33333333", "33333333"] + ["22322233"] * 6,                                                          # door top, right
    18: ["33222322"] * 8,                                                                                     # the planks, left
    19: ["22322233"] * 8,                                                                                     # the planks, right
    30: ["22322233", "22322233", "22311233", "22311233"] + ["22322233"] * 4,                                  # the planks, right, with the handle
}
WATER_FRAMES = 3
def water_tiles(frame: int) -> dict[int, list[str]]:
    """Tiles 128 to 131 of one frame: the surface of a stream (ripples that move one Tile pixel pair every frame) over deep water. Colour 2 is the water, 1 the ripples, 3 the shadow."""
    pics = {}
    for half in (0, 1):
        top = []
        for y in range(8):
            row = ["2"] * 8
            if y in (1, 2):
                for x in range(8):
                    if (x + 3 * y + 3 * frame + 4 * half) % 8 in (0, 1, 2):
                        row[x] = "1"
            if y == 0:
                row = ["."] * 8
            top.append("".join(row))
        deep = []
        for y in range(8):
            row = ["2"] * 8
            if (y + frame * 2) % 5 == 0:
                for x in range(8):
                    if (x + 2 * y + 4 * half + 2 * frame) % 8 in (0, 1):
                        row[x] = "3"
            deep.append("".join(row))
        pics[128 + half] = top
        pics[130 + half] = deep
    return pics
def tileset_png(path: Path) -> None:
    water = water_tiles(0)
    tiles = [tile_rows(water.get(n) or TILE_PICTURES.get(n, ["........"] * 8) if n >= 128 or n < 64 else ["........"] * 8) for n in range(256)]
    write_indexed(path, *mt.sheet(tiles, 16))
def water_frame_png(path: Path, frame: int) -> None:
    pics = water_tiles(frame)
    tiles = [tile_rows(pics.get(128 + k, ["........"] * 8)) for k in range(128)]
    write_indexed(path, *mt.sheet(tiles, 16))
# --------------------------------------------------------------------------------------------- the sprites
def picture_png(path: Path, frames: list[list[str]], width: int) -> None:
    """A sprite sheet: the frames side by side, `width` pixels each; a short line is padded with '.' on the right."""
    height = len(frames[0])
    pixels = [0] * (width * len(frames) * height)
    for f, rows in enumerate(frames):
        assert len(rows) == height, (path.name, f)
        for y, row in enumerate(rows):
            assert len(row) <= width, (path.name, f, y, row)
            for x, ch in enumerate(row.ljust(width, ".")):
                pixels[y * width * len(frames) + f * width + x] = 0 if ch == "." else int(ch)
    write_indexed(path, width * len(frames), height, pixels)
HERO_UPPER = ["................", "................", "......3333......", "......3333......", "....33333333....", "..333333333333..", ".....222222.....", ".....232232.....",
              ".....222222.....", "......2222......", "....11111111....", "...1111111111...", "..221111111122..", "..221111111122..", "..2.11111111.2..", "..2.11111111.2..",
              "....11111111....", "....33333333....", "....33333333...."]
HERO_LEGS_A = ["....33.33.33....", "....33....33....", "....33....33....", "....33....33....", "....33....33....", "....33....33....", "....33....33....", "....33....33....",
               "...333....333...", "..3333....3333.."]
HERO_LEGS_B = ["....33....33....", "...33......33...", "...33......33...", "..33........33..", "..33........33..", ".33..........33.", ".33..........33.", "33............33",
               "333..........333", "333..........333"]
HERO = [HERO_UPPER + legs + [legs[-1]] * (13 - len(legs)) for legs in (HERO_LEGS_A, HERO_LEGS_B)]        # 19 + 13 rows
RATTLER = [["................", "............33..", "...........1221.", "...11.11...1111.", "..1221221111111.", ".12122122111221.", "1.1111111111111.", "..333333333333.."],
           ["................", "............33..", "...........1221.", "....11.11..1111.", "..1.1221221111..", ".1.1222122111.1.", "1.1111111111111.", "..333333333333.."]]
OUTLAW = [["................", "....33333333....", "..333333333333..", ".....222222.....", ".....232232.....", ".....233332.....", "....33333333....", "...3333333333...",
           "..223333333322..", "..2.33333333.2..", "....11111111....", "....33333333....", "....33....33....", "....33....33....", "...333....333...", "..3333....3333.."]]
VULTURE = [["................", "3..............3", "13............31", "113....33....311", ".1133.1221.3311.", "..11111111111...", "....1111111.....", ".....3.3........"],
           ["................", "................", "................", "......33........", "..11113333111...", ".1111112211111..", "1.....1111.....1", ".......3.3......"]]
ARMADILLO = [["................", "................", "....33333333....", "..3333333333....", ".333333333333.33", ".3333333333332.2", ".33333333333322.", "..333333333333..", ".33.33333333.33.",
              "133333333333333.", "1333.3333.33333.", ".13333333333331.", "..1133333333311.", "...2.2....2.2...", "..33.33..33.33..", "................"]]
CHIEF = [["................3.......", "......3333333333333.....", "....3333333333333333....", "..333333333333333333333.", ".....22222222222........", ".....22322223222........", ".....22222222222........",
          ".....33333333333........", "....2233333333322.......", "..22223333333332222.....", "..2222113311111222......", "..222.11111111.2222.....", "..22..11111111..222.....", "......11111111..........",
          "......11333311..........", "......11333311..........", "......33....33..........", "......33....33..........", "......33....33..........", "......33....33..........",
          ".....333....333.........", ".....333....333.........", "....3333....3333........", "................"]]
def rows(*parts: list[str]) -> list[str]:
    return [r for p in parts for r in p]
def sprite_pictures(out: Path) -> None:
    g = out / "graphics"
    picture_png(g / "hero.png", HERO, 16)
    picture_png(g / "rattler.png", RATTLER, 16)
    picture_png(g / "outlaw.png", OUTLAW, 16)
    picture_png(g / "vulture.png", VULTURE, 16)
    picture_png(g / "armadillo.png", ARMADILLO, 16)
    picture_png(g / "chief.png", CHIEF, 24)
# --------------------------------------------------------------------------------------------- the Metatiles (config/metatiles.yaml)
METATILES = [  # name, four Tiles, palette, collision; the index in this list is the Metatile index (Tiled cell value minus 1)
    ("sky", (0, 0, 0, 0), 0, "empty"),
    ("ground", (8, 8, 9, 9), 0, "solid"),
    ("adobe", (1, 2, 3, 4), 0, "solid"),
    ("plank", (5, 5, 0, 0), 1, "platform"),
    ("ladder", (6, 7, 6, 7), 1, "ladder"),
    ("wall", (10, 11, 11, 10), 1, "empty"),
    ("spikes", (12, 13, 14, 15), 1, "hazard"),
    ("belt_right", (20, 21, 22, 23), 1, "solid"),
    ("belt_left", (28, 29, 22, 23), 1, "solid"),
    ("crate", (24, 25, 26, 27), 1, "solid"),
    ("water", (128, 129, 130, 131), 2, "empty"),
    ("door_top", (16, 17, 18, 19), 1, "empty"),
    ("door_bottom", (18, 30, 18, 19), 1, "empty"),
]
SKY, GROUND, ADOBE, PLANK, LADDER, WALL, SPIKES, BELT_RIGHT, BELT_LEFT, CRATE, WATER, DOOR_TOP, DOOR_BOTTOM = range(13)
NES_RGB = {0x21: (60, 188, 252), 0x27: (248, 152, 56), 0x17: (172, 124, 0), 0x07: (120, 44, 8), 0x37: (252, 224, 168), 0x31: (164, 228, 252), 0x11: (0, 88, 248),
           0x01: (0, 32, 168), 0x0F: (0, 0, 0)}
PALETTES = [[0x27, 0x17, 0x07], [0x17, 0x07, 0x0F], [0x31, 0x11, 0x01]]       # the three background palettes of Frontier Town (areas.yaml: 39 23 7, 23 7 15, 49 17 1)
BACKDROP = 0x21
def metatiles_preview(path: Path, tsx: Path) -> None:
    n = len(METATILES)
    pictures = {**TILE_PICTURES, **water_tiles(0)}
    from PIL import Image
    img = Image.new("RGB", (16 * n, 16))
    for i, (_name, tiles, pal, _coll) in enumerate(METATILES):
        colours = [NES_RGB[BACKDROP]] + [NES_RGB[c] for c in PALETTES[pal]]
        for t, tile in enumerate(tiles):
            pic = tile_rows(pictures.get(tile, ["........"] * 8))
            for r in range(8):
                for c in range(8):
                    img.putpixel((16 * i + t % 2 * 8 + c, t // 2 * 8 + r), colours[pic[r][c]])
    write_png(path, img.width, img.height, 2, img.tobytes())
    tsx.write_text(f'<?xml version="1.0" encoding="UTF-8"?>\n<tileset version="1.10" tiledversion="1.10.2" name="metatiles" tilewidth="16" '
                   f'tileheight="16" tilecount="{n}" columns="{n}">\n <image source="metatiles.png" width="{16 * n}" height="16"/>\n</tileset>\n')
# --------------------------------------------------------------------------------------------- the Rooms
# The Player's frame is 32 pixels high (hitbox 10 x 24, offset 3 and 8), so standing on a floor whose top is y means entry_y = y - 32. The floor top of every Room is y = 176 (rows 11 and 12).
STAND = 32
FLOOR = 176
FULL_JUMP = 60                  # pixels (5.5 squared over 2 x 0.25): every ledge below is at most 48 above the surface it is reached from
def thing(oid: int, kind: str, name: str, x: int, y: int) -> dict:
    obj = {"id": oid, "class": kind, "name": name, "x": x, "y": y, "width": 0, "height": 0, "visible": True}
    if kind == "Checkpoint":
        obj["properties"] = [{"name": "save", "type": "bool", "value": True}]       # task 15F.4 (R52.12): the Checkpoint is a Save_Point, as every Checkpoint was before the key existed
    return obj
def doorway(name: str, side: str, entry: tuple[int, int]) -> dict:
    return {"name": name, "x": 0, "y": 144, "w": 8, "h": 32, "direction": side, "entry": entry}       # rows 9 and 10 of a 13-row Room; tiled_map puts it flush with the edge
def room_street(width: int = 64) -> dict:
    """Room `street`, Horizontal_Scrolling, 64 by 13 Metatiles: the Player starts at the left end. Two buildings (boards, a plank roof reached by a crate), spikes between them, a
    Doorway on the right into the store. Rattlesnake and outlaw (Shooter), both well away from the two ends (no Enemy joins the entry wave of an arrival), and one pickup on a roof."""
    g = Grid(width, 13)
    g.hline(11, 0, width - 1, GROUND)
    g.hline(12, 0, width - 1, GROUND)
    g.vline(0, 0, 10, ADOBE)                                                          # no walkable outermost column (R10.23)
    g.vline(width - 1, 0, 8, ADOBE)                                                   # ...except the Doorway on the right, rows 9 and 10
    for c0, c1 in ((8, 15), (34, 43)):                                                # the buildings: boards, a plank roof one Metatile wider on each side
        for r in (8, 9, 10):
            g.hline(r, c0, c1, WALL)
        g.hline(7, c0 - 1, c1 + 1, PLANK)                                             # roof, top y 112: 48 above the crate
        g.put(10, c0 - 2, CRATE)                                                      # the step: top y 160 (16 above the street), the roof is 48 above it
    g.put(10, 24, SPIKES)                                                             # a hazard between the buildings: jump over it
    right = doorway("east", "right", (24, FLOOR - STAND))                               # arrives in the store, left
    things = [thing(10, "Enemy", "rattlesnake", 304, FLOOR - 8), thing(11, "Enemy", "outlaw", 704, FLOOR - 16),
              thing(13, "Item", "rapid_pack", 640, 112 - 16)]
    doc = tiled_map("Horizontal_Scrolling", g, (24, FLOOR - STAND), [right])
    doc["layers"][1]["objects"] += things
    return doc
def room_store(width: int = 16, height: int = 13) -> dict:
    """Room `store`, Non_Scrolling, 16 by 13 Metatiles: shelves of planks, a counter of crates, the armor-piercing ammunition (the armadillo of the stream run needs it). One Item a Room: a Transition_Scroll arrival creates the Items of the Room in one pass, each Item costs about 3,000 cycles of it, and the pass must stay under 29,780 (task 14.2 parts C2b and C3; test_dust_arrivals_game.py). The Dynamite lies in `desert`, before its gate. Doorways left (the street) and right (the stream run)."""
    g = Grid(width, height)
    g.hline(11, 0, width - 1, GROUND)
    g.hline(12, 0, width - 1, GROUND)
    g.hline(0, 0, width - 1, ADOBE)                                                   # the ceiling
    g.vline(0, 0, 8, ADOBE)
    g.vline(width - 1, 0, 8, ADOBE)
    for r in range(1, 11):
        g.hline(r, 1, width - 2, WALL)
    g.hline(8, 3, 6, PLANK)                                                           # a shelf: top y 128, 48 above the floor
    g.hline(5, 9, 12, PLANK)                                                          # a second shelf: top y 80, 48 above the counter
    g.hline(10, 8, 10, CRATE)                                                         # the counter: top y 160
    left = doorway("west", "left", (16 * 64 - 48, FLOOR - STAND))                      # arrives in the street, right end
    right = doorway("east", "right", (24, FLOOR - STAND))                              # arrives in the stream run, left end
    doc = tiled_map("Non_Scrolling", g, (96, FLOOR - STAND), [left, right])
    doc["layers"][1]["objects"] += [thing(12, "Item", "piercing_pack", 176, 80 - 16)]
    return doc
def room_stream(width: int = 64) -> dict:
    """Room `stream`, Horizontal_Scrolling, 64 by 13: a stream run. The street bed (row 12) is ground all along; on row 11 the Player crosses water (one Metatile below the street,
    not solid: the Player wades and jumps out), a belt drifting right, water, a belt drifting left, solid ground with the armadillo, water, a belt right and the far bank. The rattlesnake patrols the plank over the first belt: off the entry waves of both Doorways and
    off the armadillo's scanlines (task 14.2). The belts drift at 1 pixel
    a frame, below the walking speed of 2. Doorways on the left (the store) and the right (the square)."""
    g = Grid(width, 13)
    g.hline(12, 0, width - 1, GROUND)
    g.hline(11, 0, width - 1, GROUND)
    for c0, c1, kind in ((10, 12, WATER), (13, 20, BELT_RIGHT), (21, 23, WATER), (24, 31, BELT_LEFT), (37, 39, WATER), (40, 47, BELT_RIGHT)):
        g.hline(11, c0, c1, kind)
    g.vline(0, 0, 8, ADOBE)
    g.vline(width - 1, 0, 8, ADOBE)                                                   # the Doorway on the right, rows 9 and 10 (part B2)
    g.hline(8, 14, 21, PLANK)                                                         # a plank over the first belt: top y 128, 48 above the belt; its right half holds the rattlesnake (task 14.2)
    g.hline(8, 42, 45, PLANK)
    left = doorway("west", "left", (16 * 16 - 48, FLOOR - STAND))                      # arrives in the store, right
    right = doorway("east", "right", (24, FLOOR - STAND))                              # arrives in the square, left (part B2)
    doc = tiled_map("Horizontal_Scrolling", g, (24, FLOOR - STAND), [left, right])
    doc["layers"][1]["objects"] += [thing(10, "Enemy", "vulture", 716, 100), thing(11, "Enemy", "armadillo", 528, FLOOR - 16),
                                    thing(12, "Enemy", "rattlesnake", 328, 128 - 8), thing(13, "Item", "buckshot_pack", 15 * 16, 128 - 16)]
    return doc

# --------------------------------------------------------------------------------------------- part B2: the other Rooms
HOLE = 7                                      # the column (pixels 112 to 127) of the Doorways at the top and the bottom of a Vertical_Scrolling Room, as in the tour
def prop(name: str, value, kind: str = "string") -> dict:
    return {"name": name, "type": kind, "value": value}
def environment(doc: dict, name: str) -> dict:
    doc["properties"].append(prop("environment", name))
    return doc
def vdoorway(name: str, side: str, col: int, entry: tuple[int, int]) -> dict:
    return {"name": name, "x": 16 * col, "y": 0, "w": 16, "h": 8, "direction": side, "entry": entry}       # tiled_map puts it flush with the top or bottom edge
def door(oid: int, name: str, col: int, entry: tuple[int, int]) -> dict:
    return {"id": oid, "class": "Door", "name": name, "x": 16 * col, "y": 144, "width": 16, "height": 32, "visible": True,
            "properties": [prop("entry_x", entry[0], "int"), prop("entry_y", entry[1], "int")]}
def gate(oid: int, name: str, ability: str, guards: str, col: int) -> dict:
    return {"id": oid, "class": "Ability_Gate", "name": name, "x": 16 * col, "y": 144, "width": 16, "height": 32, "visible": True,
            "properties": [prop("ability", ability), prop("guards", guards)]}
def pocket(g: Grid, col: int) -> None:
    """A closed nook for a Door on the street floor: the Ability_Gate Metatiles at `col` (rows 9 and 10), the Door at col + 1, a wall at col + 2 and a roof of three Metatiles at row 8. The Player
    cannot jump over it (the roof is solid), so only an open gate leads to the Door."""
    g.vline(col, 9, 10, ADOBE)
    g.vline(col + 2, 9, 10, ADOBE)
    g.hline(8, col, col + 2, ADOBE)
def closed_room(width: int = 16) -> Grid:
    """A one-screen Room: a floor of two rows, solid walls and ceiling, the wall picture behind."""
    g = Grid(width, 13)
    for r in range(1, 11):
        g.hline(r, 1, width - 2, WALL)
    g.hline(11, 0, width - 1, GROUND)
    g.hline(12, 0, width - 1, GROUND)
    g.hline(0, 0, width - 1, ADOBE)
    g.vline(0, 0, 10, ADOBE)
    g.vline(width - 1, 0, 10, ADOBE)
    return g
SQUARE_DOOR = 13                              # the town gate Door of `square` (the entries of every Room with an Ability_Gate are Doors: a Door arrival is a Fade_Transition, which has room for a gate; a Transition_Scroll arrival does not)
DESERT_WEST, DESERT_EAST, ENTRANCE_WEST, ENTRANCE_EAST, TUNNEL_WEST, TUNNEL_EAST, BOSS_DOOR = 2, 61, 2, 29, 2, 45, 2
def room_square() -> dict:
    """Room `square`, Non_Scrolling, 16 by 13: the hub of the town. Doorway west (the stream run), the Door `town_gate` (the desert edge) and up (the well shaft, in the hole at column 7 of the ceiling). Three planks one
    rise of 48 apart (rows 8, 5 and 2, tops y 128, 80 and 32) lead from the floor to the hole. The Canteen lies on the floor (the Lasso is in `powder`: one Item a Room keeps the Transition_Scroll arrival under 29,780 cycles); a Checkpoint stands on the floor."""
    g = closed_room()
    g.vline(0, 0, 8, ADOBE)                                                           # the Doorway on the left, rows 9 and 10 (open: the wall picture, not solid)
    g.vline(0, 9, 10, WALL)
    g.put(0, HOLE, SKY)                                                               # the hole of the up Doorway
    g.hline(8, 3, 8, PLANK)
    g.hline(5, 5, 9, PLANK)
    g.hline(2, 6, 9, PLANK)
    west = doorway("west", "left", (16 * 64 - 48, FLOOR - STAND))                      # arrives in the stream run, right end
    up = vdoorway("up", "up", HOLE, (16 * HOLE, 16 * 28 - STAND))                      # arrives in the well shaft, on the entry plank at its bottom
    doc = tiled_map("Non_Scrolling", g, (96, FLOOR - STAND), [west, up])
    doc["layers"][1]["objects"] += [thing(10, "Item", "canteen", 40, FLOOR - 16),
                                    {**thing(12, "Checkpoint", "square_cp", 192, FLOOR - STAND)}, door(20, "town_gate", SQUARE_DOOR, (16 * DESERT_WEST, FLOOR - STAND))]
    return doc
WELL_HEIGHT = 30
def room_well(height: int = WELL_HEIGHT) -> dict:
    """Room `well`, Vertical_Scrolling, 16 by 30 Metatiles. Planks (one-way platforms) every 3 rows, alternately on the left (columns 1 to 8) and the right (columns 7 to 14), a rise of 48 each, so a
    Full_Jump (60) climbs them. Bottom: the Doorway in the hole at column 7 of the bottom row with the entry plank flush with the floor above it. Top: the Doorway in the hole at column 7 of row 0, to the
    cache; the last plank (row 4) holds the Player arriving from it. A Grapple_Point for the Lasso on the right end of the plank at row 13 (a shortcut for the pull). No Item and no Enemy: the arrival at the top, from the cache, is the dearest pass of the slice (the scroll of a vertical Room costs 12,000 cycles) and one heart took it to 29,588 cycles. A vertical arrival at either end has the whole shaft within the entry margin of one of the two views, so an Enemy would join the entry wave of one of them."""
    g = Grid(16, height)
    for r in range(3, height - 3, 6):
        for c in (2, 4, 10, 12):
            g.put(r, c, WALL)
    g.vline(0, 0, height - 1, ADOBE)
    g.vline(15, 0, height - 1, ADOBE)
    g.hline(0, 0, 15, ADOBE)
    g.put(0, HOLE, SKY)
    for row in (height - 1, height - 2):
        g.hline(row, 1, 14, GROUND)
    g.put(height - 1, HOLE, SKY)
    g.put(height - 2, HOLE, PLANK)
    for n, r in enumerate(range(height - 5, 3, -3)):                                  # rows 25, 22, ..., 4
        if n % 2 == 0:
            g.hline(r, 1, 8, PLANK)
        else:
            g.hline(r, 7, 14, PLANK)
    down = vdoorway("down", "down", HOLE, (16 * HOLE, 16 * 2 - STAND))                  # arrives in the square on its top plank (row 2)
    up = vdoorway("up", "up", HOLE, (16 * HOLE, 16 * 11 - STAND))                      # arrives in the cache on its entry plank
    doc = tiled_map("Vertical_Scrolling", g, (16 * HOLE, 16 * (height - 2) - STAND), [down, up])
    doc["layers"][1]["objects"] += [{**thing(12, "Grapple_Point", "shortcut", 144, 16 * 13), "properties": [prop("ability", "Lasso")]}]
    return doc
def room_cache() -> dict:
    """Room `cache`, Non_Scrolling, 16 by 13: a dead end under the well shaft. The Doorway down is the hole at column 7 of the bottom floor row with an entry plank flush with the floor. It holds the
    Item `health_upgrade` (R48.16)."""
    g = closed_room()
    g.put(12, HOLE, SKY)
    g.put(11, HOLE, PLANK)
    g.hline(8, 10, 13, PLANK)
    down = vdoorway("down", "down", HOLE, (16 * HOLE, 16 * 4 - STAND))                 # arrives in the well shaft on its top plank
    doc = tiled_map("Non_Scrolling", g, (16 * HOLE, 16 * 11 - STAND), [down])
    doc["layers"][1]["objects"] += [thing(10, "Item", "health_upgrade", 176, FLOOR - 16)]
    return doc
DESERT_GATE = 30
def room_desert(width: int = 64) -> dict:
    """Room `desert`, Horizontal_Scrolling, 64 by 13, map property environment `desert` (a drain; the Canteen protects). Doors west (the square) and east (the mine entrance). At column 30 a closed
    nook holds the Door `powder`: the Ability_Gate `blast_gate` (Dynamite) is its left wall. A vulture and an outlaw (the rattlesnake moved to the mine rooms, task 14.2), the Dynamite before the gate and a plank with the Lantern near the east end (a Door arrival is a fade: two Items are fine)."""
    g = Grid(width, 13)
    g.hline(11, 0, width - 1, GROUND)
    g.hline(12, 0, width - 1, GROUND)
    g.vline(0, 0, 10, ADOBE)
    g.vline(width - 1, 0, 10, ADOBE)
    pocket(g, DESERT_GATE)
    g.put(10, 44, SPIKES)
    g.hline(8, 52, 55, PLANK)
    doc = environment(tiled_map("Horizontal_Scrolling", g, (16 * DESERT_WEST, FLOOR - STAND), []), "desert")
    doc["layers"][1]["objects"] += [thing(11, "Enemy", "vulture", 640, 100), thing(12, "Enemy", "outlaw", 900, FLOOR - 16),
                                    thing(13, "Item", "lantern", 52 * 16 + 24, 128 - 16), thing(14, "Item", "dynamite", 12 * 16, FLOOR - 16), door(20, "powder", DESERT_GATE + 1, (16 * HOLE, FLOOR - STAND)),
                                    gate(21, "blast_gate", "Dynamite", "powder", DESERT_GATE),
                                    door(22, "town_gate_back", DESERT_WEST, (16 * SQUARE_DOOR, FLOOR - STAND)), door(23, "mine_road", DESERT_EAST, (16 * ENTRANCE_WEST, FLOOR - STAND))]
    return doc
def room_mine_entrance(width: int = 32) -> dict:
    """Room `mine_entrance`, Horizontal_Scrolling, 32 by 13, environment `mine` (dark; the Lantern lights it). A Checkpoint, a rattlesnake and the Red_Key on a plank."""
    g = Grid(width, 13)
    g.hline(11, 0, width - 1, GROUND)
    g.hline(12, 0, width - 1, GROUND)
    g.vline(0, 0, 10, ADOBE)
    g.vline(width - 1, 0, 10, ADOBE)
    g.hline(8, 20, 23, PLANK)
    doc = environment(tiled_map("Horizontal_Scrolling", g, (16 * ENTRANCE_WEST, FLOOR - STAND), []), "mine")
    doc["layers"][1]["objects"] += [thing(10, "Checkpoint", "mine_cp", 64, FLOOR - STAND), thing(11, "Enemy", "rattlesnake", 240, FLOOR - 8),
                                    thing(12, "Item", "red_key", 20 * 16 + 24, 128 - 16),
                                    door(20, "desert_road", ENTRANCE_WEST, (16 * DESERT_EAST, FLOOR - STAND)), door(21, "mine_door", ENTRANCE_EAST, (16 * TUNNEL_WEST, FLOOR - STAND))]
    return doc
TUNNEL_GATE = 20
def room_mine_tunnel(width: int = 48) -> dict:
    """Room `mine_tunnel`, Horizontal_Scrolling, 48 by 13, environment `mine`. Doors west (the mine entrance) and east (the Boss Room). At column 20 a closed nook holds the Door `lockbox`; the
    Ability_Gate `red_gate` (Red_Key) is its left wall. Spikes, an outlaw, a rattlesnake and the box of Dynamite ammunition."""
    g = Grid(width, 13)
    g.hline(11, 0, width - 1, GROUND)
    g.hline(12, 0, width - 1, GROUND)
    g.vline(0, 0, 10, ADOBE)
    g.vline(width - 1, 0, 10, ADOBE)
    pocket(g, TUNNEL_GATE)
    g.put(10, 30, SPIKES)
    g.hline(8, 36, 39, PLANK)
    doc = environment(tiled_map("Horizontal_Scrolling", g, (16 * TUNNEL_WEST, FLOOR - STAND), []), "mine")
    doc["layers"][1]["objects"] += [thing(10, "Enemy", "rattlesnake", 180, FLOOR - 8), thing(11, "Enemy", "outlaw", 560, FLOOR - 16),
                                    thing(12, "Item", "dynamite_box", 26 * 16, FLOOR - 16),
                                    door(20, "lockbox", TUNNEL_GATE + 1, (16 * HOLE, FLOOR - STAND)), gate(21, "red_gate", "Red_Key", "lockbox", TUNNEL_GATE),
                                    door(22, "mine_back", TUNNEL_WEST, (16 * ENTRANCE_EAST, FLOOR - STAND)), door(23, "boss_door", TUNNEL_EAST, (16 * BOSS_DOOR, FLOOR - STAND))]
    return doc
def room_side(items: list[tuple[str, int, int]], back_entry: tuple[int, int]) -> dict:
    """A closed one-screen Room with one Door `back` at column 7 (the way out) and Items on the floor."""
    g = closed_room()
    g.hline(8, 10, 13, PLANK)
    doc = tiled_map("Non_Scrolling", g, (16 * HOLE, FLOOR - STAND), [])
    doc["layers"][1]["objects"] += [thing(10 + n, "Item", name, x, y) for n, (name, x, y) in enumerate(items)] + [door(20, "back", HOLE, back_entry)]
    return doc
def room_powder() -> dict:
    """Room `powder`, Non_Scrolling, 16 by 13, behind the Dynamite gate of the desert edge: the Bowie knife upgrade and the Lasso (a Door arrival is a fade: at most 2 Items a Room)."""
    return room_side([("bowie_upgrade", 176, FLOOR - 16), ("lasso_item", 168, 128 - 16)], (16 * (DESERT_GATE + 1), FLOOR - STAND))
def room_lockbox() -> dict:
    """Room `lockbox`, Non_Scrolling, 16 by 13, behind the Red_Key gate of the mine tunnel: an extra life and a heart."""
    return room_side([("one_up", 176, FLOOR - 16), ("heart", 48, FLOOR - 16)], (16 * (TUNNEL_GATE + 1), FLOOR - STAND))
def room_boss() -> dict:
    """Room `boss`, Non_Scrolling, 16 by 13: the arena of the Bandit Chief (R32.9: no Enemy, Item or Checkpoint here). One Door on the left; the Boss stands at the right (its 24 by 24 picture on
    the floor). The reward (a health upgrade, bosses.yaml) appears where the Boss falls."""
    g = closed_room()
    doc = tiled_map("Non_Scrolling", g, (16 * BOSS_DOOR, FLOOR - STAND), [])
    doc["layers"][1]["objects"] += [thing(10, "Boss", "bandit_chief", 176, FLOOR - 24), door(20, "boss_back", BOSS_DOOR, (16 * TUNNEL_EAST, FLOOR - STAND))]
    return doc
def paint_doors(doc: dict) -> dict:
    """Every Door object gets the door picture under it (a Door region is 16 by 32 pixels, one Metatile column and two rows): door_top over door_bottom, so that the Player can see where it is."""
    layer = doc["layers"][0]
    for o in doc["layers"][1]["objects"]:
        if o["class"] == "Door":
            col, row = o["x"] // 16, o["y"] // 16
            layer["data"][row * layer["width"] + col] = DOOR_TOP + 1
            layer["data"][(row + 1) * layer["width"] + col] = DOOR_BOTTOM + 1
    return doc
def make_rooms() -> dict[str, dict]:
    rooms = {"street": room_street(), "store": room_store(), "stream": room_stream(), "square": room_square(), "well": room_well(), "cache": room_cache(), "desert": room_desert(),
             "mine_entrance": room_mine_entrance(), "mine_tunnel": room_mine_tunnel(), "powder": room_powder(), "lockbox": room_lockbox(), "boss": room_boss()}
    return {name: paint_doors(doc) for name, doc in rooms.items()}
# --------------------------------------------------------------------------------------------- writing
T_ICON_LANTERN, T_ICON_RED_KEY = 117, 118       # free Tiles of the 128-Tile HUD bank (the hud_demo bank ends at 116, the Canteen)
LANTERN_8 = ["...XX...", "..X..X..", "..XXXX..", ".X.XX.X.", ".X.XX.X.", ".X....X.", ".XXXXXX.", "..XXXX.."]
RED_KEY_8 = ["..XXX...", ".X...X..", ".X...X..", "..XXX...", "...X....", "...XX...", "...X....", "...XX..."]
def hud_png(path: Path) -> None:
    """The HUD bank of hud_demo (make_hud_demo.hud_tiles, left as it is) plus the Tiles of the Lantern and the Red_Key icons (colour 3 on colour 2)."""
    import make_hud_demo as mh
    tiles = mh.hud_tiles()
    tiles[T_ICON_LANTERN] = mh.picture(LANTERN_8, 3)
    tiles[T_ICON_RED_KEY] = mh.picture(RED_KEY_8, 3)
    mt.write_indexed(path, *mt.sheet(tiles, 16))
def write_graphics(out: Path) -> None:
    g = out / "graphics"
    tileset_png(g / "tiles.png")
    for f in range(1, WATER_FRAMES):
        water_frame_png(g / f"anim_frontier_{f}.png", f)
    hud_png(g / "hud.png")
    mt.spark_png(g / "spark.png")
    sprite_pictures(out)
    metatiles_preview(out / "maps" / "metatiles.png", out / "maps" / "metatiles.tsx")
def write_maps(out: Path) -> None:
    (out / "maps").mkdir(parents=True, exist_ok=True)
    for name, doc in make_rooms().items():
        (out / "maps" / f"{name}.json").write_text(json.dumps(doc, indent=1) + "\n")
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=ROOT / "games" / "dust_and_iron", help="the Game_Project directory to write into")
    a = ap.parse_args()
    write_graphics(a.out)
    write_maps(a.out)
if __name__ == "__main__":
    main()
