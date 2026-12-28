"""Write the Game_Project `games/splash_world` (task 30 part B2): the fixture of splash damage (R62, design 5.26) for build_tool/tests/test_splash_build_world.py and test_harness/tests/test_splash.py.
It is games/game_env (the template's assets, the plain game ROM `nesbuild build games/splash_world --game`) with one one-screen Room `pit` (Non_Scrolling, 16 x 13 Metatiles): a floor at rows 11 and 12, a ceiling
at row 0 and brick side walls. The Player starts at x 24 on the floor with the Main_Weapon `launcher` (ranged, damage 3, the projectile `boom`: straight, detonation radius 1, splash_damage 2, hurts_player true).
Three Enemies `dummy` (Patrol, speed 0, health 9, contact damage 0) stand on the floor at x 120, x 130 and x 168 (a, b: 10 pixels apart, c: 48 pixels from a). max_health 50.
    .venv/bin/python build_tool/scripts/make_splash_world.py [--out DIR]       # default: games/splash_world
It reads games/game_env and writes only the output directory."""
from __future__ import annotations
import argparse
import json
import shutil
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "games" / "game_env"
GAME_ID = "splash_world"
SKY, GROUND, BRICK = 1, 2, 3                                                      # the Tiled cell values (the Metatile index plus 1) of config/metatiles.yaml
W, H = 16, 13
PLACEMENTS = [("dummy", 120, 152), ("dummy", 130, 152), ("dummy", 168, 152)]      # the origin of the 8 x 24 hitbox of `post` standing on the floor (top y 176)
AREAS = """# One Area with the one Room `pit` (task 30 part B2). No Environment (the template's drain would hurt the Player).
areas:
  - name: Meadow
    tileset: graphics/tiles.png
    backdrop: 17                  # blue sky
    background_palettes:
      - [26, 23, 7]               # palette 0: grass, dirt, dark soil (the ground)
      - [22, 39, 6]               # palette 1: brick red, orange, dark red (bricks)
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
ENEMIES = """# The target of the splash fixture (task 30 part B2): a Patrol that does not move and does not hurt, with the sprite `post` (hitbox 8 x 24) so that the bullet of a Player on the floor meets it.
enemies:
  - name: dummy
    archetype: Patrol
    speed: 0
    health: 9
    contact_damage: 0
    sprite: post
"""
SPRITE_POST = """  - name: post                  # the Enemy of the fixture: the one Tile of `spark` with a tall hitbox (8 x 24), so that the bullet of a Player on the floor meets it
    sheet: graphics/spark.png
    frame_width: 1
    frame_height: 1
    frames: 1
    origin_x: 0
    origin_y: 0
    palette: 1
    placement: shared
    hitbox: {width: 8, height: 24, offset_x: 0, offset_y: 0}
    animations:
      - name: idle
        steps:
          - {frame: 0, duration: 1}
"""
WEAPONS = """main_weapons:
  - {name: launcher, kind: ranged, damage: 3, projectile: boom, max_projectiles: 3}
"""
PROJECTILES = """projectiles:
  - {name: boom, motion: straight, speed: 48, sprite: spark, detonation: {radius: 1, splash_damage: 2, hurts_player: true}}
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
    return [v for row in g for v in row]
def map_doc() -> dict:
    things = [{"id": i + 1, "class": "Enemy", "name": n, "x": x, "y": y, "width": 0, "height": 0, "visible": True} for i, (n, x, y) in enumerate(PLACEMENTS)]
    props = [prop("room_type", "string", "Non_Scrolling"), prop("entry_x", "int", 24), prop("entry_y", "int", 152)]
    return {"type": "map", "orientation": "orthogonal", "infinite": False, "width": W, "height": H, "tilewidth": 16, "tileheight": 16, "properties": props,
            "tilesets": [{"firstgid": 1, "source": "metatiles.tsx"}],
            "layers": [{"type": "tilelayer", "name": "metatiles", "width": W, "height": H, "data": cells(), "visible": True, "opacity": 1, "x": 0, "y": 0},
                       {"type": "objectgroup", "name": "things", "objects": things, "visible": True, "opacity": 1, "x": 0, "y": 0}]}
def write_splash_world(out: Path, base: Path = BASE) -> None:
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
    (c / "sprites.yaml").write_text((c / "sprites.yaml").read_text().rstrip("\n") + "\n" + SPRITE_POST)
    (c / "weapons.yaml").write_text(WEAPONS)
    (c / "projectiles.yaml").write_text(PROJECTILES)
    (c / "starting_state.yaml").write_text("room: pit\nentry_x: 24\nentry_y: 152\nmax_health: 50\nmain_weapon: launcher\n")
    (m / "pit.json").write_text(json.dumps(map_doc(), indent=1) + "\n")
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=None, help="the Game_Project directory (default games/splash_world)")
    a = ap.parse_args()
    write_splash_world(a.out or ROOT / "games" / GAME_ID)
if __name__ == "__main__":
    main()
