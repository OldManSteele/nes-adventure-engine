"""Write the Game_Project `games/hud_demo` (task 13.1 part C1; layout 2 since part G2): the ROM of `nesbuild build games/hud_demo --hud` that shows the HUD. The tour's files
(make_template.write_tour, read only) with three Rooms (yard, annex, cellar; a Door between yard and cellar is a Fade_Transition with the Area_Intro, as the two Areas differ; the east Doorway of
the yard and the west Doorway of the annex, the same Area, are a Transition_Scroll), the HUD of config/hud.yaml, the weapons of every kind of Weapon_Meter (a Main_Weapon, a use-limited and a
time-limited Temporary_Weapon, two Special_Items one of them with Item_Ammo) and graphics/hud.png with the HUD pictures. Two layouts of the same HUD (part G):
  layout 1 (only with --layout 1, a test writes it to a temporary directory): the name and the Weapon_Meter on row 2, the Health bar and the message line on row 3, three 2 by 2 icons on rows 2 and 3.
  layout 2 (the default, games/hud_demo): the name and the Health bar side by side on row 2, the Weapon_Meter and three 1 by 1 icons on row 3, the message line on row 3 (it covers the meter and the icons).
    .venv/bin/python build_tool/scripts/make_hud_demo.py [--layout 1|2] [--out DIR]       # default layout 2 into games/hud_demo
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
GAME = """# The HUD demo's identity. `id` names the ROM file (build/{id}-hud/{id}-hud.nes, `nesbuild build games/{id} --hud`).
id: {id}
config_version: 1
title: {title}
player_sprite: hero
"""
LAYOUTS = {1: ("hud_demo", "HUD Demo"), 2: ("hud_demo", "HUD Demo")}      # one game id: the two layouts are the same game (task 13.1 part G2, decision 29)
AREAS_HEAD = """# Two Areas, three Rooms: yard 0 and annex 1 (Meadow), cellar 2 (Canyon). The order of `rooms` is the Room index. The Door between yard and cellar is a Fade_Transition with the Area_Intro (R11.8).
# NES colours are numbers 0 to 63. Background palette 3 belongs to the HUD, so only palettes 0 to 2 are listed. Both Areas share graphics/tiles.png.
"""
CONNECTIONS = """# The Door `gate` joins yard and cellar both ways (R11.12, R11.27): a Fade_Transition with the Area_Intro, because the Areas differ (R11.8).
# The Doorways yard.east and annex.west join yard and annex both ways: a Transition_Scroll (the same Area, both Rooms Non_Scrolling; part G).
connections:
  - {room: yard, doorway: east, to_room: annex, to_doorway: west}
  - {room: annex, doorway: west, to_room: yard, to_doorway: east}
doors:
  - {room: yard, door: gate, to_room: cellar, to_door: gate}
  - {room: cellar, door: gate, to_room: yard, to_door: gate}
"""
AUDIO = """# The two tracks of the HUD demo: Theme (the music of both Areas) and Blip (the stand-in Area_Intro jingle), both from the project's own test_harness/fixtures/audio/spike_sample.txt (CC0).
tracks:
  - {name: theme, file: audio/theme.txt}
  - {name: intro, file: audio/intro.txt}
title_music: theme
ready_jingle: theme
game_over_jingle: theme
area_intro_jingle: intro
"""
AUDIO_SOURCE = """# Audio of the HUD demo
Two tracks, one FamiStudio text export each (`config/audio.yaml`; song 0 theme, 1 intro). No third-party music.
| File | Used for | What it is |
|---|---|---|
| `theme.txt` | the music of both Areas (song 0) | the `Theme` song of `test_harness/fixtures/audio/spike_sample.txt` (original test data, CC0), in FamiTracker tempo |
| `intro.txt` | the Area_Intro jingle (song 1), a stand-in | the `Blip` song of the same file, in FamiTracker tempo. The real jingle comes with task 13.4 |
Written by `build_tool/scripts/make_hud_demo.py` (`derive_spike_songs` of `make_template.py`).
"""
STARTING_STATE = """room: yard
entry_x: 96
entry_y: 152
max_health: 50
main_weapon: pistol
player_name: HERO
"""
PROJECTILES = """projectiles:
  - {name: bullet, motion: straight, speed: 48, sprite: spark}
  - {name: grenade, motion: arc, speed: 48, sprite: spark, gravity: 4, lift: 48, detonation: {fuse: 60, radius: 2}}
"""
ABILITIES = """abilities:
  - {name: Dynamite, id: 3, effect: weapon_unlock, message: msg.dynamite}
  - {name: Torch, id: 6, effect: weapon_unlock, message: msg.torch}
  - {name: Boots, id: 9, effect: extra_jump, message: msg.boots}
"""
WEAPONS = """# The weapons of the HUD demo: every kind of Weapon_Meter. Main_Weapon (infinity), a use-limited and a time-limited Temporary_Weapon (uses, seconds),
# a Special_Item with Item_Ammo (dynamite_blast) and one without (flare, shown as infinity). Ability ids: Dynamite 3, Torch 6.
main_weapons:
  - {name: pistol, kind: ranged, damage: 2, projectile: bullet, max_projectiles: 3, fire_interval: 15}
temporary_weapons:
  - {name: rapid_fire, kind: ranged, damage: 1, projectile: bullet, max_projectiles: 4, fire_interval: 6, seconds: 20, max: 60}
  - {name: buckshot, kind: ranged, damage: 3, projectile: bullet, max_projectiles: 3, fire_interval: 30, shot_pattern: {count: 3, angle_step: 2}, uses: 10, max: 30}
special_items:
  - name: dynamite_blast
    ability: Dynamite
    action: weapon
    weapon: {kind: ranged, damage: 8, armor_piercing: 1, projectile: grenade, max_projectiles: 1}
    item_ammo_max: 9
    item_ammo_start: 3
  - name: flare
    ability: Torch
    weapon: {kind: ranged, damage: 1, projectile: bullet, max_projectiles: 2, fire_interval: 20}
"""
# `hud_messages` (task 13.1 part F): the strings of the HUD_Message_Line, the id is the position. 0 is a short one, 1 fills the 28 Tile line exactly (the test action "send message" alternates them).
STRINGS = ("strings:\n  msg.dynamite: DYNAMITE\n  msg.torch: TORCH\n  msg.boots: BOOTS\n"
           "hud_messages:\n  hud.door_locked: DOOR LOCKED\n  hud.full_line: THE DOOR IS LOCKED USE A KEY\n")
# Tiles of graphics/hud.png (16 Tiles across; Tile n is ASCII n + 32 for the font, as in every game): the font Tiles 0 to 58, the new ones below.
T_INFINITY = 59            # the infinity symbol in the colours of the font (2 and 3)
T_BAR_FULL, T_BAR_EMPTY = 60, 61        # the Health bar segments (hud.yaml health_bar tile = the full one; the empty one is the next Tile)
T_METER = 62               # the 11 Tiles of the Weapon_Meter, colour 1 on colour 2 (decision 7): digits 0 to 9, then the infinity symbol (hud.yaml weapon_meter tile)
T_ICON_DYNAMITE, T_ICON_DYNAMITE_HI = 80, 82     # 2 by 2 icons in the 16-wide layout (decision 13): tile, tile + 1, tile + 16, tile + 17
T_ICON_TORCH, T_ICON_TORCH_HI = 84, 86
T2_DYNAMITE, T2_TORCH, T2_BOOTS = 80, 82, 84     # layout 2: 1 by 1 icons, the normal Tile and the next one the highlighted
T_ICON_BOOTS = 88          # a Passive_Item's Ability (no Special_Item): no highlighted graphic (R45.22: Passive_Items never highlight)
HUD_1 = f"""# Positions are in Tiles of the HUD_Band (32 across, 4 down). `graphics` is the 128-Tile HUD bank: the font and the HUD pictures.
graphics: graphics/hud.png
# Background palette 3, the HUD's own in every Area (R45.12, R45.28): colours 1 to 3. Colour 0 is the shared backdrop (the Area's sky), so the
# HUD Tiles never use it. Part E (decision 7): colour 1 is the Weapon_Meter's own entry and the one that flashes (normal_color 32 white, highlight_color 22 red); the stripes and every
# other HUD Tile use colours 2 and 3 only: colour 2 black 15 (the background of the band and the black stripe), colour 3 white 48 (the text and the white stripe).
palette: [32, 15, 48]
# Rows 2 and 3 are the HUD_Safe_Area (R45.24). Row 2: the name, the Weapon_Meter at the right; row 3: the Health bar, then the message line over it and the icons while a message shows.
elements:
  player_name: {{x: 1, y: 2, width: 8, height: 1, length: 8}}
  health_bar: {{x: 1, y: 3, width: 10, height: 1, segment_size: 5, tile: {T_BAR_FULL}}}
  weapon_meter: {{x: 26, y: 2, width: 4, height: 1, normal_color: 32, highlight_color: 22, tile: {T_METER}}}
  message_line: {{x: 2, y: 3, width: 28, message_frames: 120}}
icons:
  - {{ability: Dynamite, x: 14, y: 2, width: 2, height: 2, tile: {T_ICON_DYNAMITE}, highlight_tile: {T_ICON_DYNAMITE_HI}}}
  - {{ability: Torch, x: 17, y: 2, width: 2, height: 2, tile: {T_ICON_TORCH}, highlight_tile: {T_ICON_TORCH_HI}}}
  - {{ability: Boots, x: 20, y: 2, width: 2, height: 2, tile: {T_ICON_BOOTS}}}
"""
HUD_2 = f"""# Layout 2 (task 13.1 part G). Positions are in Tiles of the HUD_Band (32 across, 4 down). Row 2: the name (columns 1 to 8) and the Health bar (columns 10 to 19) side by side. Row 3: the Weapon_Meter
# (columns 1 to 4) and the three 1 by 1 icons (columns 7, 9, 11); the message line (row 3, columns 2 to 29) covers them while a message shows. `graphics` is the 128-Tile HUD bank.
graphics: graphics/hud.png
palette: [32, 15, 48]
elements:
  player_name: {{x: 1, y: 2, width: 8, height: 1, length: 8}}
  health_bar: {{x: 10, y: 2, width: 10, height: 1, segment_size: 5, tile: {T_BAR_FULL}}}
  weapon_meter: {{x: 1, y: 3, width: 4, height: 1, normal_color: 32, highlight_color: 22, tile: {T_METER}}}
  message_line: {{x: 2, y: 3, width: 28, message_frames: 120}}
icons:
  - {{ability: Dynamite, x: 7, y: 3, width: 1, height: 1, tile: {T2_DYNAMITE}, highlight_tile: {T2_DYNAMITE + 1}}}
  - {{ability: Torch, x: 9, y: 3, width: 1, height: 1, tile: {T2_TORCH}, highlight_tile: {T2_TORCH + 1}}}
  - {{ability: Boots, x: 11, y: 3, width: 1, height: 1, tile: {T2_BOOTS}}}
"""
HUDS = {1: HUD_1, 2: HUD_2}
# ---------------------------------------------------------------------------------------------------- hud.png
BAR_FULL = ["........", ".333333.", ".333333.", ".333333.", ".333333.", ".333333.", ".333333.", "........"]
BAR_EMPTY = ["........", ".333333.", ".3....3.", ".3....3.", ".3....3.", ".3....3.", ".333333.", "........"]
INFINITY = ["........", "........", ".XX..XX.", "X..XX..X", "X..XX..X", ".XX..XX.", "........", "........"]
DYNAMITE = ["................", "..........33....", "...........3....", "..111111111111..", "..111111111111..", "..133333333331..", "..133333333331..",
            "..111111111111..", "..111111111111..", "..133333333331..", "..133333333331..", "..111111111111..", "..111111111111..", "................", "................", "................"]
TORCH = [".......33.......", "......3333......", ".....333333.....", "......3333......", ".......33.......", ".......11.......", ".......11.......", "......1111......",
         "......1111......", ".......11.......", ".......11.......", ".......11.......", ".......11.......", ".......11.......", "......1111......", "................"]
BOOTS = ["................", "................", "...11111........", "...1...1........", "...1...1........", "...1...1........", "...1...1........", "...1...1111.....",
         "...1.......1....", "...1........1...", "...1........1...", "...11111111111..", "................", "................", "................", "................"]
DYNAMITE_8 = ["........", "......X.", ".....X..", "..XXXX..", "..X..X..", "..X..X..", "..XXXX..", "........"]
TORCH_8 = ["...XX...", "..XXXX..", "...XX...", "...XX...", "...XX...", "...XX...", "...XX...", "........"]
BOOTS_8 = ["........", "..XX....", "..XX....", "..XX....", "..XXXXX.", "..XXXXXX", "..XXXXXX", "........"]
def picture(rows: list[str], ink: int) -> list[list[int]]:
    """An 8 by 8 Tile: '.' is colour 2 (the background), a character other than '.' is colour `ink`; a digit is its own colour."""
    return [[2 if ch == "." else int(ch) if ch.isdigit() else ink for ch in row] for row in rows]
def icon_tiles(rows: list[str], highlight: bool) -> list[list[list[int]]]:
    """The four Tiles of a 16 by 16 icon (top left, top right, bottom left, bottom right). Colours 2 and 3 only (colour 1 flashes with the Weapon_Meter, decision 7): the normal icon draws
    the '1' pixels of the art in colour 3 and the '3' pixels in colour 2; the highlight is the same icon with colours 2 and 3 swapped (a white box with the art in the band colour)."""
    px = [[{1: 3, 3: 2}.get(2 if ch == "." else int(ch), 2) for ch in row] for row in rows]
    if highlight:
        px = [[{2: 3, 3: 2}[p] for p in row] for row in px]
    return [[row[x:x + 8] for row in px[y:y + 8]] for y in (0, 8) for x in (0, 8)]
def hud_tiles(layout: int = 2) -> list[list[list[int]]]:
    glyphs = mt.font_glyphs()
    tiles = []
    for n in range(128):
        rows = [[2] * 8 for _ in range(8)]
        bits = glyphs.get(chr(n + 32))
        if bits:
            for r, b in enumerate(bits):
                for c in range(5):
                    if b >> (4 - c) & 1:
                        rows[r][c + 1] = 3
        tiles.append(rows)
    tiles[T_INFINITY] = picture(INFINITY, 3)
    tiles[T_BAR_FULL] = picture(BAR_FULL, 3)
    tiles[T_BAR_EMPTY] = picture(BAR_EMPTY, 3)
    for d in range(10):                                         # the Weapon_Meter's own digits: the glyph in colour 1 only, on the background colour 2
        tiles[T_METER + d] = [[1 if v == 3 else v for v in row] for row in tiles[16 + d]]
    tiles[T_METER + 10] = picture(INFINITY, 1)
    if layout == 2:                                             # 1 by 1 icons: the art in colour 3 on colour 2, the highlight the same with the colours swapped (a white box, the art in the band colour)
        for at, rows, hilite in ((T2_DYNAMITE, DYNAMITE_8, True), (T2_TORCH, TORCH_8, True), (T2_BOOTS, BOOTS_8, False)):
            tiles[at] = picture(rows, 3)
            if hilite:
                tiles[at + 1] = [[5 - v for v in row] for row in picture(rows, 3)]
        return tiles
    for base, rows, hilite in ((T_ICON_DYNAMITE, DYNAMITE, True), (T_ICON_TORCH, TORCH, True), (T_ICON_BOOTS, BOOTS, False)):
        for hi, at in ((False, base), (True, base + 2)):
            if hi and not hilite:
                continue
            for k, tile in enumerate(icon_tiles(rows, hi)):
                tiles[at + 16 * (k // 2) + k % 2] = tile
    return tiles
def hud_png(path: Path, layout: int = 2) -> None:
    mt.write_indexed(path, *mt.sheet(hud_tiles(layout), 16))
# ---------------------------------------------------------------------------------------------------- the Rooms
def room_yard() -> dict:
    """Non_Scrolling 16 by 13, closed: a floor, a frieze, planks, and the Door `gate` at column 12 (the Fade_Transition to the cellar)."""
    g = mt.Grid(16, 13)
    ma.floor(g, 16)
    g.vline(0, 0, 10, ma.BRICK)
    g.vline(15, 0, 8, ma.BRICK)                     # rows 9 and 10 stay open: the east Doorway
    g.hline(0, 1, 14, ma.BRICK)
    for r, c0, c1 in ((1, 2, 5), (2, 9, 13)):
        g.hline(r, c0, c1, ma.WALL)
    for r, c0, c1 in ((9, 3, 5), (7, 8, 10)):
        g.hline(r, c0, c1, ma.PLANK)
    g.put(9, 12, mt.DOOR_TOP)
    g.put(10, 12, mt.DOOR_BOTTOM)
    doc = mt.tiled_map("Non_Scrolling", g, (96, ma.FLOOR_ENTRY), [ma.doorway("east", "right", (16, ma.FLOOR_ENTRY))])
    ma.door_object(doc, "gate", 12, (16 * 7, ma.FLOOR_ENTRY), 2)
    return doc
def room_annex() -> dict:
    """Non_Scrolling 16 by 13, the same Area as the yard: a floor, a ceiling, a closed right wall, planks, and the west Doorway (rows 9 and 10) that joins the yard's east Doorway. Entering from the yard the
    Player arrives at x 16 (flush with the west Doorway); the way back is the west Doorway, which arrives in the yard at x 224."""
    g = mt.Grid(16, 13)
    ma.floor(g, 16)
    g.vline(0, 0, 8, ma.BRICK)
    g.vline(15, 0, 10, ma.BRICK)
    g.hline(0, 1, 14, ma.BRICK)
    for r, c0, c1 in ((2, 3, 6), (1, 9, 12)):
        g.hline(r, c0, c1, ma.WALL)
    for r, c0, c1 in ((9, 7, 9), (7, 10, 12)):
        g.hline(r, c0, c1, ma.PLANK)
    return mt.tiled_map("Non_Scrolling", g, (16, ma.FLOOR_ENTRY), [ma.doorway("west", "left", (16 * 14, ma.FLOOR_ENTRY))])
def room_cellar() -> dict:
    return ma.room_cellar()
def write_hud_demo(out: Path, template: Path, layout: int = 2) -> None:
    game_id, title = LAYOUTS[layout]
    mt.write_tour(out, template)
    (out / "audio" / "meadow.txt").unlink()
    (out / "audio" / "canyon.txt").unlink()
    theme, blip = mt.derive_spike_songs()
    (out / "audio" / "theme.txt").write_text(theme)
    (out / "audio" / "intro.txt").write_text(blip)
    (out / "audio" / "SOURCE.md").write_text(AUDIO_SOURCE)
    c = out / "config"
    (c / "audio.yaml").write_text(AUDIO)
    (c / "game.yaml").write_text(GAME.format(id=game_id, title=title))
    areas = mt.TOUR_AREAS.split("areas:\n", 1)[1]
    areas = areas.replace("rooms: [start, climb, hub]", "rooms: [yard, annex]").replace("rooms: [arrival, corridor, vault]", "rooms: [cellar]")
    areas = areas.replace("music: meadow", "music: theme").replace("music: canyon", "music: theme")
    (c / "areas.yaml").write_text(AREAS_HEAD + "areas:\n" + areas)
    (c / "connections.yaml").write_text(CONNECTIONS)
    (c / "starting_state.yaml").write_text(STARTING_STATE)
    (c / "projectiles.yaml").write_text(PROJECTILES)
    (c / "abilities.yaml").write_text(ABILITIES)
    (c / "weapons.yaml").write_text(WEAPONS)
    (c / "hud.yaml").write_text(HUDS[layout])
    (c / "text.yaml").write_text((c / "text.yaml").read_text().replace("title: TOUR", "title: " + title.upper()).rstrip("\n") + "\n" + STRINGS)
    hud_png(out / "graphics" / "hud.png", layout)
    for stale in (out / "maps").glob("*.json"):
        stale.unlink()
    for name, doc in {"yard": room_yard(), "annex": room_annex(), "cellar": room_cellar()}.items():
        (out / "maps" / f"{name}.json").write_text(json.dumps(doc, indent=1) + "\n")
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--layout", type=int, choices=sorted(LAYOUTS), default=2, help="2 (the default): games/hud_demo; 1: the older layout, give --out")
    ap.add_argument("--out", type=Path, default=None, help="the Game_Project directory (default games/hud_demo)")
    a = ap.parse_args()
    write_hud_demo(a.out or ROOT / "games" / "hud_demo", ROOT / "games" / "template", a.layout)
if __name__ == "__main__":
    main()
