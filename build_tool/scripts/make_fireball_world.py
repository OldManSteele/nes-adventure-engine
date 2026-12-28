"""Write the Game_Project `games/fireball_world` (task 29.2): the fixture of the Fireball archetype (R61, design 5.26) for build_tool/tests/test_fireball_build.py, test_harness/tests/test_fireball.py
and test_game_screens.py.
It is games/game_env (the template's assets, the plain game ROM `nesbuild build games/fireball_world --game`) with one one-screen Room `pit` (Non_Scrolling, 16 x 13 Metatiles): a floor at rows 11 and 12,
a ceiling at row 0, brick side walls, and a lava pit of four `spikes` Metatiles (the hazard Metatile, cell value 7) at row 10, columns 6 to 9, standing on the solid floor below them. One Enemy `fireball` (archetype
Fireball, rise_height 48, wait 2 seconds, gravity 4, contact damage 2) is placed at the lava surface (x 112, y 160). The Player starts at x 24 on the floor with the pistol (Starting_State main_weapon pistol).
    .venv/bin/python build_tool/scripts/make_fireball_world.py [--out DIR]       # default: games/fireball_world
It reads games/game_env and writes only the output directory."""
from __future__ import annotations
import argparse
import json
import shutil
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "games" / "game_env"
GAME_ID = "fireball_world"
SKY, GROUND, BRICK, LAVA = 1, 2, 3, 7                                             # the Tiled cell values (the Metatile index plus 1) of config/metatiles.yaml; 7 = spikes (collision hazard)
W, H = 16, 13
LAVA_COLUMNS = range(6, 10)
FIREBALL_X, FIREBALL_Y = 112, 160                                                 # the lava surface: the top of row 10
AREAS = """# One Area with the one Room `pit` (task 29.2). No Environment (the template's drain would hurt the Player).
areas:
  - name: Meadow
    tileset: graphics/tiles.png
    backdrop: 17                  # blue sky
    background_palettes:
      - [26, 23, 7]               # palette 0: grass, dirt, dark soil (the ground)
      - [22, 39, 6]               # palette 1: brick red, orange, dark red (bricks and the lava)
      - [55, 23, 7]               # palette 2
    sprite_palettes:
      - [22, 39, 48]              # palette 0: the Player
      - [39, 55, 48]              # palette 1: shots and sparks
      - [26, 42, 48]
      - [18, 33, 48]
    music: theme
    save_on_enter: true
    rooms: [pit]
"""
ENEMIES = """# The Fireball of the lava pit (task 29.2, R61): it rises 48 pixels out of the lava, waits 2 seconds hidden, with the gravity 4/16 px/frame squared.
enemies:
  - name: fireball
    archetype: Fireball
    params: {rise_height: 48, wait: 2, gravity: 4}
    health: 1
    contact_damage: 2
    sprite: spark
"""
def prop(name: str, kind: str, value) -> dict:
    return {"name": name, "type": kind, "value": value}
def cells() -> list[int]:
    g = [[SKY] * W for _ in range(H)]
    for r in (11, 12):
        g[r] = [GROUND] * W
    g[0] = [BRICK] * W
    for r in range(1, 11):
        g[r][0] = BRICK
        g[r][W - 1] = BRICK
    for c in LAVA_COLUMNS:
        g[10][c] = LAVA
    return [v for row in g for v in row]
def map_doc() -> dict:
    things = [{"id": 1, "class": "Enemy", "name": "fireball", "x": FIREBALL_X, "y": FIREBALL_Y, "width": 0, "height": 0, "visible": True}]
    props = [prop("room_type", "string", "Non_Scrolling"), prop("entry_x", "int", 24), prop("entry_y", "int", 152)]
    return {"type": "map", "orientation": "orthogonal", "infinite": False, "width": W, "height": H, "tilewidth": 16, "tileheight": 16, "properties": props,
            "tilesets": [{"firstgid": 1, "source": "metatiles.tsx"}],
            "layers": [{"type": "tilelayer", "name": "metatiles", "width": W, "height": H, "data": cells(), "visible": True, "opacity": 1, "x": 0, "y": 0},
                       {"type": "objectgroup", "name": "things", "objects": things, "visible": True, "opacity": 1, "x": 0, "y": 0}]}
def write_fireball_world(out: Path, base: Path = BASE) -> None:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(base, out)
    c, m = out / "config", out / "maps"
    for name in ("start", "climb", "hub"):
        (m / f"{name}.json").unlink()
    game = (c / "game.yaml").read_text().replace("id: game_env", f"id: {GAME_ID}")
    (c / "game.yaml").write_text(game)
    (c / "areas.yaml").write_text(AREAS)
    (c / "connections.yaml").write_text("connections: []\n")
    (c / "enemies.yaml").write_text(ENEMIES)
    (c / "starting_state.yaml").write_text("room: pit\nentry_x: 24\nentry_y: 152\nmax_health: 50\nmain_weapon: pistol\n")
    (m / "pit.json").write_text(json.dumps(map_doc(), indent=1) + "\n")
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=None, help="the Game_Project directory (default games/fireball_world)")
    a = ap.parse_args()
    write_fireball_world(a.out or ROOT / "games" / GAME_ID)
if __name__ == "__main__":
    main()
