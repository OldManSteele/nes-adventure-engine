"""Write the Game_Project `games/hud_demo` (task 13.1 part C1; redesigned in task 13A.12 part A): the ROM of `nesbuild build games/hud_demo --hud` that shows the HUD. The tour's files
(make_template.write_tour, read only) with three Rooms (yard, annex, cellar; a Door between yard and cellar is a Fade_Transition with the Area_Intro, as the two Areas differ; the east Doorway of
the yard and the west Doorway of the annex, the same Area, are a Transition_Scroll), the HUD of config/hud.yaml, the weapons of every kind of Weapon_Meter (a Main_Weapon, a use-limited and a
time-limited Temporary_Weapon, two Special_Items one of them with Item_Ammo), a key item Ability (Canteen) and graphics/hud.png with the HUD pictures. The HUD (rows 2 and 3, columns 1 to 30):
  the weapon icon (2 x 2 Tiles) at x 1, y 2; the Weapon_Meter (2 digits) at x 3, y 3; the label PLAYER at x 6, y 2 and the Health bar at x 12, y 2 (10 Tiles); the key item icons at x 23, y 2.
  The Boss label and the Boss bar (x 6 and x 12, y 3) are in the HUD files of the Boss demos (games/hud_boss and the others), which are copies of this layout with those two elements and no key item.
    .venv/bin/python build_tool/scripts/make_hud_demo.py [--out DIR]       # default: games/hud_demo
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
GAME_ID, GAME_TITLE = "hud_demo", "HUD Demo"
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
main_weapon: short_blade
"""
PROJECTILES = """projectiles:
  - {name: bullet, motion: straight, speed: 48, sprite: spark}
  - {name: grenade, motion: arc, speed: 48, sprite: spark, gravity: 4, lift: 48, detonation: {fuse: 60, radius: 2}}
"""
ABILITIES = """abilities:
  - {name: Dynamite, id: 3, effect: weapon_unlock, message: msg.dynamite}
  - {name: Lasso, id: 4, effect: weapon_unlock, message: msg.lasso}
  - {name: Boots, id: 9, effect: extra_jump, message: msg.boots}
  - {name: Canteen, id: 10, effect: key, message: msg.canteen}
"""
WEAPONS = """# The weapons of the HUD demo: every kind of Weapon_Meter. Main_Weapon (a melee one: a blank meter), a use-limited and a time-limited Temporary_Weapon (buckshot rounds, timed_burst seconds),
# a Special_Item with Item_Ammo (dynamite_blast) and one without (lasso, a blank meter). Ability ids: Dynamite 3, Lasso 4.
main_weapons:
  - {name: short_blade, kind: melee, damage: 3, melee_hitbox: {width: 20, height: 16, offset_x: 8, offset_y: 4}, startup_frames: 2, active_frames: 6, recovery_frames: 8}
temporary_weapons:
  - {name: buckshot, kind: ranged, damage: 3, projectile: bullet, max_projectiles: 3, fire_interval: 30, shot_pattern: {count: 3, angle_step: 2}, uses: 10, max: 30}
  - {name: timed_burst, kind: ranged, damage: 1, projectile: bullet, max_projectiles: 4, fire_interval: 6, seconds: 20, max: 60}
special_items:
  - name: dynamite_blast
    ability: Dynamite
    action: weapon
    weapon: {kind: ranged, damage: 8, armor_piercing: 1, projectile: grenade, max_projectiles: 1}
    item_ammo_max: 9
    item_ammo_start: 3
  - name: lasso
    ability: Lasso
    action: utility
    utility: {archetype: grapple, range: 64, pull_speed: 4.0}
"""
STRINGS = "strings:\n  msg.dynamite: DYNAMITE\n  msg.lasso: LASSO\n  msg.boots: BOOTS\n  msg.canteen: CANTEEN\n"
# Tiles of graphics/hud.png (16 Tiles across; Tile n is ASCII n + 32 for the font, as in every game): the font Tiles 0 to 58, the new ones below (task 13A.12: 128 Tiles, none of 126 and 127).
T_BAR_FULL, T_BAR_EMPTY = 60, 61        # the Health bar segments (hud.yaml health_bar tile = the full one; the empty one is the next Tile)
T_METER = 62               # the 10 Tiles of the Weapon_Meter, colour 1 on colour 2 (decision 7): the digits 0 to 9 (hud.yaml weapon_meter tile); the infinity symbol is gone
T_WEAPONS = {"short_blade": 80, "buckshot": 82, "timed_burst": 84, "dynamite_blast": 86, "lasso": 88}     # 2 by 2 weapon icons in the 16-wide layout: tile, tile + 1, tile + 16, tile + 17 (Tiles 80 to 89 and 96 to 105)
T_PLAYER, T_BOSS = 106, 112             # the labels: PLAYER (Tiles 106 to 111) and BOSS (Tiles 112 to 115), one Tile a letter
T_KEY_CANTEEN = 116                     # the 1 by 1 icon of the key item Canteen
HUD = f"""# The HUD of the HUD demo (task 13A.12). Positions are in Tiles of the HUD_Band (32 across, 4 down), all inside the HUD_Safe_Area (rows 2 and 3, columns 1 to 30). `graphics` is the 128-Tile HUD bank.
# Row 2 and 3, columns 1 and 2: the weapon icon (2 x 2); column 3 and 4, row 3: the Weapon_Meter (two digits); row 2: the label PLAYER (6 Tiles from Tile {T_PLAYER}) and the Health bar; columns 23 to 30:
# the icons of the key items. The Boss label and the Boss bar (row 3) are in the Boss demos' files; this demo has no Boss.
graphics: graphics/hud.png
palette: [32, 15, 48]
elements:
  weapon_icon: {{x: 1, y: 2, width: 2, height: 2}}
  weapon_meter: {{x: 3, y: 3, width: 2, height: 1, normal_color: 32, highlight_color: 22, tile: {T_METER}}}
  player_label: {{x: 6, y: 2, width: 6, height: 1, tile: {T_PLAYER}}}
  health_bar: {{x: 12, y: 2, width: 10, height: 1, segment_size: 5, tile: {T_BAR_FULL}}}
weapon_icons:
""" + "".join(f"  - {{weapon: {w}, tile: {t}}}\n" for w, t in T_WEAPONS.items()) + f"""icons:
  - {{ability: Canteen, x: 23, y: 2, width: 1, height: 1, tile: {T_KEY_CANTEEN}}}
"""
# ---------------------------------------------------------------------------------------------------- hud.png
BAR_FULL = ["........", ".333333.", ".333333.", ".333333.", ".333333.", ".333333.", ".333333.", "........"]
BAR_EMPTY = ["........", ".333333.", ".3....3.", ".3....3.", ".3....3.", ".3....3.", ".333333.", "........"]
SHORT_BLADE = ["..............XX", ".............XXX", "............XXX.", "...........XXX..", "..........XXX...", ".........XXX....", "..X.....XXX.....", "..XX...XXX......",
               "...XX.XXX.......", "....XXXX........", ".....XXX........", "....XXXXX.......", "...XX..XXX......", "..XX....XX......", ".XX......X......", "................"]
BUCKSHOT = ["................", "................", "....XX..........", "...XXXX.....XX..", "....XX.....XXXX.", "............XX..", "..XX............", ".XXXX....XX.....",
            "..XX....XXXX....", "..........XX....", "....XX..........", "...XXXX.........", "....XX..........", "................", "................", "................"]
TIMED_BURST = ["................", ".....XXXXXX.....", "...XXX....XXX...", "..XX........XX..", "..X....XX....X..", ".XX....XX....XX.", ".X.....XX.....X.", ".X.....XXXX...X.",
               ".X............X.", ".XX..........XX.", "..X..........X..", "..XX........XX..", "...XXX....XXX...", ".....XXXXXX.....", "................", "................"]
DYNAMITE = ["................", "..........33....", "...........3....", "..111111111111..", "..111111111111..", "..133333333331..", "..133333333331..",
            "..111111111111..", "..111111111111..", "..133333333331..", "..133333333331..", "..111111111111..", "..111111111111..", "................", "................", "................"]
LASSO = ["................", ".....333333.....", "....33....33....", "...33......33...", "...3........3...", "...3........3...", "...33......33...", "....33....33....",
         ".....333333.....", "........1.......", ".......11.......", "......11........", ".....11.........", "....11..........", "...11...........", "................"]
KEY_8 = ["........", "..XXX...", "..X.X...", "..XXX...", "...X....", "...XX...", "...X....", "...XX..."]
def picture(rows: list[str], ink: int) -> list[list[int]]:
    """An 8 by 8 Tile: '.' is colour 2 (the background), a character other than '.' is colour `ink`; a digit is its own colour."""
    return [[2 if ch == "." else int(ch) if ch.isdigit() else ink for ch in row] for row in rows]
def icon_tiles(rows: list[str]) -> list[list[list[int]]]:
    """The four Tiles of a 16 by 16 weapon icon (top left, top right, bottom left, bottom right). Colours 2 and 3 only (colour 1 flashes with the Weapon_Meter, decision 7): a '1' pixel of the art
    is drawn in colour 3, a '3' pixel in colour 2, '.' in colour 2 and any other character ('X') in colour 3."""
    px = [[{"1": 3, "3": 2, ".": 2}.get(ch, 3) for ch in row] for row in rows]
    return [[row[x:x + 8] for row in px[y:y + 8]] for y in (0, 8) for x in (0, 8)]
def font_tiles() -> list[list[list[int]]]:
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
    return tiles
def hud_tiles() -> list[list[list[int]]]:
    tiles = font_tiles()
    font = list(tiles)
    tiles[T_BAR_FULL] = picture(BAR_FULL, 3)
    tiles[T_BAR_EMPTY] = picture(BAR_EMPTY, 3)
    for d in range(10):                                         # the Weapon_Meter's own digits: the glyph in colour 1 only, on the background colour 2
        tiles[T_METER + d] = [[1 if v == 3 else v for v in row] for row in font[16 + d]]
    for word, first in (("PLAYER", T_PLAYER), ("BOSS", T_BOSS)):          # a label is the word spelled by consecutive Tiles, in the font's own glyphs
        for k, ch in enumerate(word):
            tiles[first + k] = font[ord(ch) - 32]
    for weapon, art in (("short_blade", SHORT_BLADE), ("buckshot", BUCKSHOT), ("timed_burst", TIMED_BURST), ("dynamite_blast", DYNAMITE), ("lasso", LASSO)):
        for k, tile in enumerate(icon_tiles(art)):
            tiles[T_WEAPONS[weapon] + 16 * (k // 2) + k % 2] = tile
    tiles[T_KEY_CANTEEN] = picture(KEY_8, 3)
    return tiles
def hud_png(path: Path) -> None:
    mt.write_indexed(path, *mt.sheet(hud_tiles(), 16))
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
def write_hud_demo(out: Path, template: Path) -> None:
    game_id, title = GAME_ID, GAME_TITLE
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
    (c / "hud.yaml").write_text(HUD)
    (c / "text.yaml").write_text((c / "text.yaml").read_text().replace("title: TOUR", "title: " + title.upper()).rstrip("\n") + "\n" + STRINGS)
    hud_png(out / "graphics" / "hud.png")
    for stale in (out / "maps").glob("*.json"):
        stale.unlink()
    for name, doc in {"yard": room_yard(), "annex": room_annex(), "cellar": room_cellar()}.items():
        (out / "maps" / f"{name}.json").write_text(json.dumps(doc, indent=1) + "\n")
BOSS_DEMOS = ("hud_boss",)      # the trim of 2026-12 retired hud_item, message_demo, hook_demo and boss_sprites to unused/games; the Boss demos (`--hud --boss-probe` code base) share the HUD files of this layout, with the BOSS label and bar and no key item
BOSS_HUD = (HUD.replace("The Boss label and the Boss bar (row 3) are in the Boss demos' files; this demo has no Boss.",
                        f"Row 3, columns 6 to 9 and 12 to 21: the label BOSS (4 Tiles from Tile {T_BOSS}) and the Boss bar, drawn only while a Boss is active. No key item.")
            .replace("weapon_icons:\n", f"  boss_label: {{x: 6, y: 3, width: 4, height: 1, tile: {T_BOSS}}}\n  boss_health_bar: {{x: 12, y: 3, width: 10, height: 1, tile: {T_BAR_FULL}}}\nweapon_icons:\n", 1))
BOSS_HUD = BOSS_HUD[:BOSS_HUD.index("icons:\n  - {ability: Canteen")]
def write_boss_demo_huds(root: Path) -> None:
    """The HUD file and the HUD picture of each Boss demo (games/<name>/config/hud.yaml, graphics/hud.png): the same picture as the HUD demo, the layout of BOSS_HUD."""
    for name in BOSS_DEMOS:
        (root / name / "config" / "hud.yaml").write_text(BOSS_HUD)
        hud_png(root / name / "graphics" / "hud.png")
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=None, help="the Game_Project directory (default games/hud_demo)")
    ap.add_argument("--boss-demos", action="store_true", help="write only the hud.yaml and hud.png of the Boss demos (games/hud_boss, hud_item, message_demo, hook_demo, boss_sprites)")
    a = ap.parse_args()
    if a.boss_demos:
        write_boss_demo_huds(ROOT / "games")
        return
    write_hud_demo(a.out or ROOT / "unused" / "games" / "hud_demo", mt.TEMPLATE_BASE)      # games/hud_demo was retired in the trim of 2026-12
if __name__ == "__main__":
    main()
