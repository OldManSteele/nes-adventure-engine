"""Write the Game_Project `games/weak_world` (task 29 part C3): the fixture of weak walls (R63, docs/maintainer-notes/task-29/29.2-weak-walls-plan.md) for build_tool/tests/test_weak_world_build.py and
test_harness/tests/test_weak.py.
It is games/game_env (the template's assets, the plain game ROM `nesbuild build games/weak_world --game`, which has items.yaml) with two one-screen Rooms (Non_Scrolling, 16 x 13 Metatiles).
Room `pit`: a floor at rows 11 and 12, a ceiling at row 0, a brick west wall, and a partition at column 10 (x 160 to 175): brick at rows 1 to 8 and the weak Metatile
`cracked` (solid, `weak: {broken_to: wall, by: launcher}`) at rows 9 and 10, so the wall is 1 x 2 Metatiles and the passage behind it (to the Doorway `east` at x 248, rows 9 and 10) is closed until it breaks.
Room `yard` (through the Doorway): a floor, brick walls, the Doorway `west` and a Checkpoint (save true) at x 120: the Player reaches it only through the broken wall, so the record written when `yard` opens holds the flag. Starting_State: room pit, x 24, main_weapon launcher.
Weapons (main_weapons, in this order, ids 0 to 2): `launcher` (ranged, damage 1; the projectile `boom`: straight, speed 48, detonation radius 1), `spark` (the projectile `zap`: the same, but `cracked` does not name
it) and `pebble` (the projectile `stone`: straight, no detonation). The tests put the id in wpn_main. `wall` (index 5, non-solid, Tiles 10, 11, 11, 10) is the Metatile that `cracked` turns into
(`cracked` shows the Tiles 1, 4, 3, 2 in palette 1), so the picture of the broken wall differs from Metatile 0.
    .venv/bin/python build_tool/scripts/make_weak_world.py [--out DIR]       # default: games/weak_world
It reads games/game_env and writes only the output directory."""
from __future__ import annotations
import argparse
import json
import shutil
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "games" / "game_env"
GAME_ID = "weak_world"
SKY, GROUND, BRICK, CRACKED = 1, 2, 3, 9                                          # the Tiled cell values (the Metatile index plus 1); cracked is the new entry 8 of config/metatiles.yaml
W, H = 16, 13
WALL_COLUMN, WALL_ROWS = 10, (9, 10)
CRACKED_LINE = "  - {name: cracked, tiles: [1, 4, 3, 2], palette: 1, collision: solid, weak: {broken_to: wall, by: launcher}}\n"
AREAS = """# One Area with the two Rooms `pit` and `yard` (task 29 part C3). No Environment (the template's drain would hurt the Player).
areas:
  - name: Meadow
    tileset: graphics/tiles.png
    backdrop: 17                  # blue sky
    background_palettes:
      - [26, 23, 7]               # palette 0: grass, dirt, dark soil (the ground)
      - [22, 39, 6]               # palette 1: brick red, orange, dark red (bricks and the cracked wall)
      - [55, 23, 7]               # palette 2
    sprite_palettes:
      - [22, 39, 48]              # palette 0: the Player
      - [39, 55, 48]              # palette 1: shots and sparks
      - [26, 42, 48]
      - [18, 33, 48]
    music: theme
    save_on_enter: true
    rooms: [pit, yard]
"""
CONNECTIONS = """connections:
  - {room: pit, doorway: east, to_room: yard, to_doorway: west}
  - {room: yard, doorway: west, to_room: pit, to_doorway: east}
"""
WEAPONS = """main_weapons:
  - {name: launcher, kind: ranged, damage: 1, projectile: boom, max_projectiles: 3}
  - {name: spark, kind: ranged, damage: 1, projectile: zap, max_projectiles: 3}
  - {name: pebble, kind: ranged, damage: 1, projectile: stone, max_projectiles: 3}
"""
PROJECTILES = """projectiles:
  - {name: boom, motion: straight, speed: 48, sprite: spark, detonation: {radius: 1}}
  - {name: zap, motion: straight, speed: 48, sprite: spark, detonation: {radius: 1}}
  - {name: stone, motion: straight, speed: 48, sprite: spark}
"""
def prop(name: str, kind: str, value) -> dict:
    return {"name": name, "type": kind, "value": value}
def cells(room: str) -> list[int]:
    g = [[SKY] * W for _ in range(H)]
    for r in (11, 12):
        g[r] = [GROUND] * W
    g[0] = [BRICK] * W
    for r in range(1, 9):
        g[r][0 if room == "pit" else W - 1] = BRICK                  # pit: west wall; yard: east wall
        g[r][W - 1 if room == "pit" else 0] = BRICK                  # the other side is brick above the Doorway opening (rows 9 and 10)
    for r in (9, 10):
        g[r][0 if room == "pit" else W - 1] = BRICK
    if room == "pit":
        for r in range(1, 9):
            g[r][WALL_COLUMN] = BRICK
        for r in WALL_ROWS:
            g[r][WALL_COLUMN] = CRACKED
    return [v for row in g for v in row]
def doorway(name: str, west: bool) -> dict:
    return {"id": 1, "class": "Doorway", "name": name, "x": 0 if west else 248, "y": 144, "width": 8, "height": 32, "visible": True,
            "properties": [prop("direction", "string", "left" if west else "right"), prop("entry_x", "int", 224 if west else 16), prop("entry_y", "int", 152)]}
def map_doc(room: str) -> dict:
    if room == "pit":
        things = [doorway("east", False)]
    else:
        things = [doorway("west", True), {"id": 2, "class": "Checkpoint", "name": "yard_cp", "x": 120, "y": 152, "width": 0, "height": 0, "visible": True,
                                          "properties": [prop("save", "bool", True)]}]
    props = [prop("room_type", "string", "Non_Scrolling"), prop("entry_x", "int", 24), prop("entry_y", "int", 152)]
    return {"type": "map", "orientation": "orthogonal", "infinite": False, "width": W, "height": H, "tilewidth": 16, "tileheight": 16, "properties": props,
            "tilesets": [{"firstgid": 1, "source": "metatiles.tsx"}],
            "layers": [{"type": "tilelayer", "name": "metatiles", "width": W, "height": H, "data": cells(room), "visible": True, "opacity": 1, "x": 0, "y": 0},
                       {"type": "objectgroup", "name": "things", "objects": things, "visible": True, "opacity": 1, "x": 0, "y": 0}]}
def write_weak_world(out: Path, base: Path = BASE) -> None:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(base, out)
    c, m = out / "config", out / "maps"
    for name in ("start", "climb", "hub"):
        (m / f"{name}.json").unlink()
    game = (c / "game.yaml").read_text().replace("id: game_env", f"id: {GAME_ID}")
    (c / "game.yaml").write_text(game)
    (c / "areas.yaml").write_text(AREAS)
    (c / "connections.yaml").write_text(CONNECTIONS)
    (c / "metatiles.yaml").write_text((c / "metatiles.yaml").read_text().rstrip("\n") + "\n" + CRACKED_LINE)
    (c / "weapons.yaml").write_text(WEAPONS)
    (c / "projectiles.yaml").write_text(PROJECTILES)
    (c / "starting_state.yaml").write_text("room: pit\nentry_x: 24\nentry_y: 152\nmax_health: 50\nmain_weapon: launcher\n")
    for room in ("pit", "yard"):
        (m / f"{room}.json").write_text(json.dumps(map_doc(room), indent=1) + "\n")
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=None, help="the Game_Project directory (default games/weak_world)")
    a = ap.parse_args()
    write_weak_world(a.out or ROOT / "games" / GAME_ID)
if __name__ == "__main__":
    main()
