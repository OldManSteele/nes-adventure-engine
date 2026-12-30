"""Write the Game_Project `games/anim_demo` (task 13A.13 part C1, decision 5 of docs/spec-proposals/anim-tiles-13a.md): the ROM of `nesbuild build games/anim_demo --anim-tiles`, the tour code base
(its main loop calls anim_tick) with animated background Tiles. Two Areas, three Rooms:
  Harbor (4 frames, frame_time 8):  dock 0 (a pool with a water surface and torches) and quay 1 (a waterfall column and torches); the east Doorway of the dock and the west Doorway of the quay
                                    are a Transition_Scroll.
  Forge  (3 frames, frame_time 20): forge 2 (lava and torches, other art); the Door `gate` of the dock leads there (Fade_Transition with the Area_Intro), so the speed changes at the Area change.
Tiles 128 to 255 of the tileset are the animated half (R10.27). Used here: Tile 128 and 129 the water (or lava) surface, 130 and 131 the water (or lava) below it, 132 and 133 the flame of a torch,
134 and 135 the torch's stick (the same in every frame). Two speeds in the Harbor: the flame changes every frame (7.5 steps a second), the water every second frame (3.75 a second).
The files: graphics/tiles_harbor.png and graphics/tiles_forge.png (16 x 16 Tiles, the tour's Tiles 0 to 19 and the animated Tiles), graphics/anim_harbor_1..3.png and
graphics/anim_forge_1..2.png (128 x 64 pixels, the frames after Tiles 128 to 255), the Metatiles water_top, water, fall and torch, the Rooms.
    .venv/bin/python build_tool/scripts/make_anim_demo.py [--out DIR]       # default: games/anim_demo
It reads games/template and writes only the output directory. Nothing of Mars (the third-party rule of test_third_party_fixtures): the two tracks are Theme and Blip of spike_sample.txt."""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_arena as ma                                                     # noqa: E402
import make_template as mt                                                  # noqa: E402
ROOT = mt.ROOT
GAME_ID, GAME_TITLE = "anim_demo", "Anim Demo"
GAME = f"""# The animation demo's identity. `id` names the ROM file (build/{GAME_ID}-animtiles/{GAME_ID}-animtiles.nes, `nesbuild build games/{GAME_ID} --anim-tiles`).
id: {GAME_ID}
config_version: 1
title: {GAME_TITLE}
player_sprite: hero
"""
# ---------------------------------------------------------------------------------------------------- the animated Tiles
T_SURFACE, T_DEEP, T_FLAME, T_STICK = 128, 130, 132, 134        # first Tile of each pair; Tile 128 + k of the tileset is Tile k of every animation frame
HARBOR_FRAMES, HARBOR_TIME = 4, 8                               # the Harbor: 4 frames (the tileset's own second bank and 3 files), one step every 8 passes
FORGE_FRAMES, FORGE_TIME = 3, 20                                # the Forge: 3 frames, one step every 20 passes
Tile = list[list[int]]
def water_surface(half: int, step: int) -> Tile:
    """8 x 8 Tile of the water surface: sky above a wave crest (colour 1) over water (colour 2, some 3). `step` moves the crest."""
    rows = []
    for y in range(8):
        row = []
        for x in range(8):
            crest = 1 + (1 if (x + 8 * half + step) % 8 < 4 else 0)
            row.append(0 if y < crest else 1 if y == crest else 3 if (x + y + 8 * half + step) % 8 == 0 else 2)
        rows.append(row)
    return rows
def water_deep(half: int, step: int) -> Tile:
    return [[1 if (3 * x + y + 8 * half + step) % 11 == 0 else 3 if (x + y + 8 * half + step) % 8 < 2 else 2 for x in range(8)] for y in range(8)]
def flame(half: int, frame: int, style: int) -> Tile:
    """The two Tiles of the flame form one 16 x 8 picture. Style 0 (Harbor): the flame sways and its tip flickers every frame. Style 1 (Forge): a wider flame that swells."""
    sway = (0, 1, 0, -1)[frame % 4] if style == 0 else 0
    tip = (1, 0, 1, 2)[frame % 4] if style == 0 else (2, 1, 0)[frame % 3]
    wmax = 4 if style == 0 else (3, 4, 6)[frame % 3]
    tile = [[0] * 8 for _ in range(8)]
    for y in range(tip, 8):
        w = min(wmax, y - tip + 1)
        c = 8 + sway * (7 - y) // 4
        for x in range(16):
            if abs(x - c) < w and x // 8 == half:
                tile[y][x % 8] = 2 if abs(x - c) < w - 1 and y >= tip + 2 else 1
    return tile
def stick(half: int) -> Tile:
    return [[3 if (x >= 6 if half == 0 else x <= 1) else 0 for x in range(8)] for y in range(8)]
def animated_tiles(frame: int, style: int) -> dict[int, Tile]:
    """Tiles 128 to 135 of one frame. Harbor (style 0): water steps every second frame (phase 0, 0, 4, 4), the flame every frame. Forge (style 1): the lava steps every frame, bubbling."""
    phase = (frame // 2) * 4 if style == 0 else frame * 3
    tiles = {}
    for half in (0, 1):
        tiles[T_SURFACE + half] = water_surface(half, phase)
        tiles[T_DEEP + half] = water_deep(half, phase)
        tiles[T_FLAME + half] = flame(half, frame, style)
        tiles[T_STICK + half] = stick(half)
    return tiles
def tileset_tiles(style: int) -> list[Tile]:
    """The Area's tileset in a 16 Tiles wide picture: the tour's Tiles 0 to 19, the animated Tiles of frame 0 at 128 to 135, blank elsewhere."""
    anim = animated_tiles(0, style)
    return [mt.tile_rows(mt.TILE_PICTURES[n]) if n in mt.TILE_PICTURES else anim.get(n, [[0] * 8 for _ in range(8)]) for n in range(256)]
def frame_tiles(frame: int, style: int) -> list[Tile]:
    anim = animated_tiles(frame, style)
    return [anim.get(128 + k, [[0] * 8 for _ in range(8)]) for k in range(128)]
def write_pictures(g: Path) -> None:
    for name, style, frames in (("harbor", 0, HARBOR_FRAMES), ("forge", 1, FORGE_FRAMES)):
        mt.write_indexed(g / f"tiles_{name}.png", *mt.sheet(tileset_tiles(style), 16))
        for f in range(1, frames):
            mt.write_indexed(g / f"anim_{name}_{f}.png", *mt.sheet(frame_tiles(f, style), 16))
# ---------------------------------------------------------------------------------------------------- Metatiles, Areas, files
METATILE_ROWS = """  - {name: water_top, tiles: [128, 129, 130, 131], palette: 2, collision: solid}      # the pool's surface: the water Tiles step every second frame
  - {name: water, tiles: [130, 131, 130, 131], palette: 2, collision: solid}
  - {name: fall, tiles: [130, 131, 130, 131], palette: 2}                               # the waterfall, not solid
  - {name: torch, tiles: [132, 133, 134, 135], palette: 1}                              # the flame changes every frame; the stick never does
"""
WATER_TOP, WATER, FALL, TORCH = 9, 10, 11, 12
PREVIEW = mt.TOUR_METATILES + [("water_top", (128, 129, 130, 131), 2, "solid"), ("water", (130, 131, 130, 131), 2, "solid"), ("fall", (130, 131, 130, 131), 2, "empty"), ("torch", (132, 133, 134, 135), 1, "empty")]
AREAS = f"""# Two Areas, three Rooms: dock 0 and quay 1 (Harbor), forge 2 (Forge). The order of `rooms` is the Room index. The Door between dock and forge is a Fade_Transition with the Area_Intro (R11.8).
# NES colours are numbers 0 to 63. Background palette 3 belongs to the HUD, so only palettes 0 to 2 are listed. Palette 1 holds the torch, palette 2 the water (the lava in the Forge).
# `tile_animation` (R10.27): the frames after Tiles 128 to 255 of the tileset (the tileset is frame 0), 128 x 64 pixels each, and `frame_time` main-loop passes (60 a second) per step.
areas:
  - name: Harbor
    tileset: graphics/tiles_harbor.png
    backdrop: 33                  # light blue sky
    tile_animation:
      frames: [graphics/anim_harbor_1.png, graphics/anim_harbor_2.png, graphics/anim_harbor_3.png]
      frame_time: {HARBOR_TIME}                 # 4 frames in all: 7.5 steps a second (the flame), 3.75 a second (the water, which changes every second frame)
    background_palettes:
      - [26, 23, 7]               # palette 0: grass, dirt, dark soil (the ground, the planks)
      - [39, 22, 6]               # palette 1: orange, red, dark red (the bricks, the flame)
      - [49, 17, 2]               # palette 2: pale blue, blue, dark blue (the water)
    sprite_palettes:
      - [22, 39, 48]
      - [39, 55, 48]
      - [26, 42, 48]
      - [18, 33, 48]
    music: theme
    rooms: [dock, quay]
  - name: Forge
    tileset: graphics/tiles_forge.png
    backdrop: 15                  # black
    tile_animation:
      frames: [graphics/anim_forge_1.png, graphics/anim_forge_2.png]
      frame_time: {FORGE_TIME}                # 3 frames in all: 3 steps a second, with other art for the same Tiles
    background_palettes:
      - [39, 23, 8]               # palette 0: orange rock, brown, dark brown
      - [55, 39, 6]               # palette 1: cream, orange, dark red (the bricks, the flame)
      - [39, 22, 6]               # palette 2: orange, red, dark red (the lava)
    sprite_palettes:
      - [22, 39, 48]
      - [39, 55, 48]
      - [26, 42, 48]
      - [18, 33, 48]
    music: theme
    rooms: [forge]
"""
CONNECTIONS = """# The Door `gate` joins dock and forge both ways (R11.12, R11.27): a Fade_Transition with the Area_Intro, because the Areas differ (R11.8).
# The Doorways dock.east and quay.west join dock and quay both ways: a Transition_Scroll (the same Area, both Rooms Non_Scrolling).
connections:
  - {room: dock, doorway: east, to_room: quay, to_doorway: west}
  - {room: quay, doorway: west, to_room: dock, to_doorway: east}
doors:
  - {room: dock, door: gate, to_room: forge, to_door: gate}
  - {room: forge, door: gate, to_room: dock, to_door: gate}
"""
AUDIO = """# The two tracks of the animation demo: Theme (the music of both Areas) and Blip (the stand-in Area_Intro jingle), both from the project's own test_harness/fixtures/audio/spike_sample.txt (CC0).
tracks:
  - {name: theme, file: audio/theme.txt}
  - {name: intro, file: audio/intro.txt}
title_music: theme
ready_jingle: theme
game_over_jingle: theme
area_intro_jingle: intro
"""
AUDIO_SOURCE = """# Audio of the animation demo
Two tracks, one FamiStudio text export each (`config/audio.yaml`; song 0 theme, 1 intro). No third-party music.
| File | Used for | What it is |
|---|---|---|
| `theme.txt` | the music of both Areas (song 0) | the `Theme` song of `test_harness/fixtures/audio/spike_sample.txt` (original test data, CC0), in FamiTracker tempo |
| `intro.txt` | the Area_Intro jingle (song 1), a stand-in | the `Blip` song of the same file, in FamiTracker tempo |
Written by `build_tool/scripts/make_anim_demo.py` (`derive_spike_songs` of `make_template.py`).
"""
STARTING_STATE = f"""room: dock
entry_x: 24
entry_y: {ma.FLOOR_ENTRY}
max_health: 50
main_weapon: short_blade
"""
# ---------------------------------------------------------------------------------------------------- the Rooms
def torches(g, cols: list[int], row: int = 10) -> None:
    for c in cols:
        g.put(row, c, TORCH)
def room_dock() -> dict:
    """Non_Scrolling 16 by 13, closed on the left: a floor with a pool (columns 4 to 8: water_top on the floor row, water under it), torches on the wall, a plank, the east Doorway and the Door `gate` at column 12."""
    g = mt.Grid(16, 13)
    ma.floor(g, 16)
    for c in range(4, 9):
        g.put(11, c, WATER_TOP)
        g.put(12, c, WATER)
    g.vline(0, 0, 10, ma.BRICK)
    g.vline(15, 0, 8, ma.BRICK)                     # rows 9 and 10 stay open: the east Doorway
    g.hline(0, 1, 14, ma.BRICK)
    g.hline(2, 3, 6, ma.WALL)
    torches(g, [2, 10, 14])
    g.hline(7, 9, 11, ma.PLANK)
    g.put(9, 12, mt.DOOR_TOP)
    g.put(10, 12, mt.DOOR_BOTTOM)
    doc = mt.tiled_map("Non_Scrolling", g, (24, ma.FLOOR_ENTRY), [ma.doorway("east", "right", (16, ma.FLOOR_ENTRY))])
    ma.door_object(doc, "gate", 12, (16 * 7, ma.FLOOR_ENTRY), 2)
    return doc
def room_quay() -> dict:
    """Non_Scrolling 16 by 13, the Harbor: a floor, a waterfall (a column of water in the wall, from the ceiling to the floor), torches, and the west Doorway."""
    g = mt.Grid(16, 13)
    ma.floor(g, 16)
    g.vline(0, 0, 8, ma.BRICK)
    g.vline(15, 0, 10, ma.BRICK)
    g.hline(0, 1, 14, ma.BRICK)
    for c in (9, 10):
        g.vline(c, 1, 10, FALL)                     # the waterfall: a column of water Tiles in front of the wall, not solid
    g.hline(2, 3, 6, ma.WALL)
    torches(g, [3, 6, 13])
    g.hline(7, 2, 4, ma.PLANK)
    return mt.tiled_map("Non_Scrolling", g, (16, ma.FLOOR_ENTRY), [ma.doorway("west", "left", (16 * 14, ma.FLOOR_ENTRY))])
def room_forge() -> dict:
    """Non_Scrolling 16 by 13, the Forge: a floor with a lava pit (columns 6 to 9 on the floor row), torches, a plank, and the Door `gate` (the way back) at column 12."""
    g = mt.Grid(16, 13)
    ma.floor(g, 16)
    for c in range(6, 10):
        g.put(11, c, WATER_TOP)
        g.put(12, c, WATER)
    g.vline(0, 0, 10, ma.BRICK)
    g.vline(15, 0, 10, ma.BRICK)
    g.hline(0, 1, 14, ma.BRICK)
    g.hline(2, 3, 6, ma.WALL)
    torches(g, [2, 5, 10])
    g.hline(7, 7, 9, ma.PLANK)
    g.put(9, 12, mt.DOOR_TOP)
    g.put(10, 12, mt.DOOR_BOTTOM)
    doc = mt.tiled_map("Non_Scrolling", g, (24, ma.FLOOR_ENTRY), [])
    ma.door_object(doc, "gate", 12, (16 * 12, ma.FLOOR_ENTRY), 1)
    return doc
def write_anim_demo(out: Path, template: Path) -> None:
    mt.write_tour(out, template)
    (out / "audio" / "meadow.txt").unlink()
    (out / "audio" / "canyon.txt").unlink()
    theme, blip = mt.derive_spike_songs()
    (out / "audio" / "theme.txt").write_text(theme)
    (out / "audio" / "intro.txt").write_text(blip)
    (out / "audio" / "SOURCE.md").write_text(AUDIO_SOURCE)
    c = out / "config"
    (c / "audio.yaml").write_text(AUDIO)
    (c / "game.yaml").write_text(GAME)
    (c / "areas.yaml").write_text(AREAS)
    (c / "connections.yaml").write_text(CONNECTIONS)
    (c / "starting_state.yaml").write_text(STARTING_STATE)
    (c / "metatiles.yaml").write_text((c / "metatiles.yaml").read_text() + METATILE_ROWS)
    (c / "text.yaml").write_text((c / "text.yaml").read_text().replace("title: TOUR", "title: " + GAME_TITLE.upper()).replace("Meadow: MEADOW", "Harbor: HARBOR").replace("Canyon: CANYON", "Forge: FORGE"))
    (out / "graphics" / "tiles.png").unlink()
    write_pictures(out / "graphics")
    old = (dict(mt.TILE_PICTURES), list(mt.PALETTES), dict(mt.NES_RGB))
    try:                                                    # the Tiled picture of the Metatiles: the animated Tiles of frame 0 in the Harbor's colours
        for n, tile in animated_tiles(0, 0).items():
            mt.TILE_PICTURES[n] = ["".join(".123"[v] for v in row) for row in tile]
        mt.PALETTES[:] = [[26, 23, 7], [39, 22, 6], [49, 17, 2]]
        mt.NES_RGB.update({26: (0, 168, 0), 23: (172, 124, 0), 7: (120, 44, 8), 39: (248, 152, 56), 22: (216, 40, 0), 6: (136, 20, 0), 49: (164, 228, 252), 17: (0, 88, 248), 2: (0, 0, 168), 33: (60, 188, 252)})
        mt.BACKDROP = 33
        mt.metatiles_preview(out / "maps" / "metatiles.png", out / "maps" / "metatiles.tsx", PREVIEW)
    finally:
        mt.TILE_PICTURES.clear()
        mt.TILE_PICTURES.update(old[0])
        mt.PALETTES[:] = old[1]
        mt.NES_RGB.clear()
        mt.NES_RGB.update(old[2])
        mt.BACKDROP = 0x11
    for stale in (out / "maps").glob("*.json"):
        stale.unlink()
    for name, doc in {"dock": room_dock(), "quay": room_quay(), "forge": room_forge()}.items():
        (out / "maps" / f"{name}.json").write_text(json.dumps(doc, indent=1) + "\n")
    mt.trim_written(out, keep_state=False)                                   # task 30: the Rooms above are drawn 13 rows tall, 12 are legal
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=None, help="the Game_Project directory (default games/anim_demo)")
    a = ap.parse_args()
    write_anim_demo(a.out or ROOT / "games" / "anim_demo", mt.TEMPLATE_BASE)
if __name__ == "__main__":
    main()
