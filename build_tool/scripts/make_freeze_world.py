"""Write the Game_Project `games/freeze_world` (task 29.2 part B): the fixture of freezing (R60, design 5.26) for build_tool/tests/test_freeze_build.py, test_harness/tests/test_freeze.py and
test_game_screens.py.
It is games/fireball_world (the one-screen Room `pit`, a lava pit of four `spikes` Metatiles on the floor) with these changes:
  weapons.yaml  Main_Weapons frost_gun (ranged, damage 2, `freezes: true`), pistol (ranged, damage 2, no freezing) and short_blade (melee); the Player starts with frost_gun
  enemies.yaml  fireball (Fireball, rise 48, wait 2 s, gravity 4, `freeze: {seconds: 2, frozen_palette: 2}`), fireball_slow (Fireball, `freeze: {}`: 10 seconds, the Enemy's own palette)
                and patrol (Patrol, speed 0, contact damage 0, no `freeze` entry), all with the placeholder sprite `spark`
  pit.json      the Fireballs at x 112 and x 144 at the lava surface (y 160), the Patrol at x 208 on the floor; a brick ledge (row 8, columns 11 to 14: x 176 to 239, top y 128) that the Player cannot
                reach from the floor (the jump rises about 42 pixels, the ledge is 48 above the floor) and reaches by standing on a frozen Fireball (part C, R60 criterion 4)
    .venv/bin/python build_tool/scripts/make_freeze_world.py [--out DIR]       # default: games/freeze_world
It reads games/game_env (through make_fireball_world) and writes only the output directory."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import make_fireball_world as fw
ROOT = fw.ROOT
GAME_ID = "freeze_world"
ENEMIES = """# The Enemies of the freeze fixture (task 29.2 part B, R60, R61): a Fireball that freezes for 2 seconds in palette 2, one with the defaults (10 seconds, own palette), a Patrol that cannot freeze.
enemies:
  - name: fireball
    archetype: Fireball
    params: {rise_height: 48, wait: 2, gravity: 4}
    freeze: {seconds: 2, frozen_palette: 2}
    health: 1
    contact_damage: 2
    sprite: spark
  - name: fireball_slow
    archetype: Fireball
    params: {rise_height: 48, wait: 2, gravity: 4}
    freeze: {}
    health: 1
    contact_damage: 2
    sprite: spark
  - name: patrol
    archetype: Patrol
    speed: 0
    health: 4
    contact_damage: 0
    sprite: spark
"""
WEAPONS = """main_weapons:
  - {name: frost_gun, kind: ranged, damage: 2, projectile: bullet, max_projectiles: 3, freezes: true}
  - {name: pistol, kind: ranged, damage: 2, projectile: bullet, max_projectiles: 3}
  - {name: short_blade, kind: melee, damage: 3, melee_hitbox: {width: 20, height: 16, offset_x: 8, offset_y: 4}, startup_frames: 2, active_frames: 6, recovery_frames: 8}
"""
LEDGE_ROW, LEDGE_COLUMNS = 8, range(11, 15)                                       # part C: the ledge that only a frozen Fireball gives access to
PLACEMENTS = [("fireball", 112, 160), ("fireball_slow", 144, 160), ("patrol", 208, 168)]
def map_doc() -> dict:
    doc = fw.map_doc()
    things = [{"id": i + 1, "class": "Enemy", "name": n, "x": x, "y": y, "width": 0, "height": 0, "visible": True} for i, (n, x, y) in enumerate(PLACEMENTS)]
    doc["layers"][1]["objects"] = things
    for c in LEDGE_COLUMNS:
        doc["layers"][0]["data"][LEDGE_ROW * fw.W + c] = fw.BRICK
    return doc
def write_freeze_world(out: Path, base: Path = fw.BASE) -> None:
    fw.write_fireball_world(out, base)
    c, m = out / "config", out / "maps"
    (c / "game.yaml").write_text((c / "game.yaml").read_text().replace(f"id: {fw.GAME_ID}", f"id: {GAME_ID}"))
    (c / "enemies.yaml").write_text(ENEMIES)
    (c / "weapons.yaml").write_text(WEAPONS)
    (c / "starting_state.yaml").write_text("room: pit\nentry_x: 24\nentry_y: 152\nmax_health: 50\nmain_weapon: frost_gun\n")
    (m / "pit.json").write_text(json.dumps(map_doc(), indent=1) + "\n")
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=None, help="the Game_Project directory (default games/freeze_world)")
    a = ap.parse_args()
    write_freeze_world(a.out or ROOT / "games" / GAME_ID)
if __name__ == "__main__":
    main()
