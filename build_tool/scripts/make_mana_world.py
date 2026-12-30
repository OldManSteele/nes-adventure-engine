"""Write the Game_Project `games/mana_world` (task 28.6): the fixture of the shared Mana pool (R56, design 5.22) and of the levitate-spends-no-Mana test (R57.5) for test_harness/tests/test_mana.py
and test_mana_build.py.
It is games/game_env (the template's three Rooms start, climb and hub, the plain game ROM `nesbuild build games/mana_world --game`) with these changes:
  game.yaml        mana: {max: 50, start: 30}                              (regen_frames 0: no regeneration; the tests build a copy with regen_frames set)
  abilities.yaml   Canteen (key), Levitate (30 frames), Firebolt, Frost, Thunder (weapon_unlock: the three spells)
  weapons.yaml     Main_Weapon arcane_blast (melee: the Starting_State's Main_Weapon is melee, R23.22), Special_Items firebolt (cost 5), frost_nova (12), thunder (20), all `pool: mana`
  projectiles.yaml bullet with lifetime 24 frames (a shot is gone before the next cast of a test)
  items.yaml       heart, canteen, mana_potion (+20 Mana), big_potion (+255 Mana, capped), mana_crystal (the maximum +10)    -> Item ids by name: big_potion 0, canteen 1, heart 2, mana_crystal 3, mana_potion 4
  hud.yaml         mana_bar: x 12, y 3, width 10, segment_size 6, tile 60 (60 Mana = 10 segments)
  starting_state   main_weapon arcane_blast, abilities Levitate, Firebolt, Frost, Thunder
  maps/hub.json    the Items mana_potion, mana_crystal and big_potion on the floor of Room hub (for a player; the tests put Items into the pool instead)
  areas.yaml       no Environment (the template's desert drain would change Health during a test)
    .venv/bin/python build_tool/scripts/make_mana_world.py [--out DIR]       # default: games/mana_world
It reads games/game_env and writes only the output directory."""
from __future__ import annotations
import argparse
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "games" / "game_env"
GAME_ID = "mana_world"
ABILITIES = """# The key item of the template (the Item `canteen` grants it), the hover of task 28.8 (30 frames) and the three spells of task 28.6 (weapon_unlock Abilities of the Special_Items).
abilities:
  - {name: Canteen, id: 10, effect: key, message: msg.canteen}
  - {name: Levitate, id: 5, effect: levitate, params: {frames: 30}, message: msg.levitate}
  - {name: Firebolt, id: 3, effect: weapon_unlock, message: msg.firebolt}
  - {name: Frost, id: 4, effect: weapon_unlock, message: msg.frost}
  - {name: Thunder, id: 6, effect: weapon_unlock, message: msg.thunder}
"""
WEAPONS = """# The weapons of the Mana fixture (task 28.6). arcane_blast is the Main_Weapon (it spends no Mana); each spell spends its `cost` from the shared Mana pool (`pool: mana`).
main_weapons:
  - {name: arcane_blast, kind: melee, damage: 3, melee_hitbox: {width: 20, height: 16, offset_x: 8, offset_y: 4}, startup_frames: 2, active_frames: 6, recovery_frames: 8}
special_items:
  - name: firebolt
    ability: Firebolt
    action: weapon
    weapon: {kind: ranged, damage: 4, projectile: bullet, max_projectiles: 2, fire_interval: 20}
    pool: mana
    cost: 5
  - name: frost_nova
    ability: Frost
    action: weapon
    weapon: {kind: ranged, damage: 6, projectile: bullet, max_projectiles: 2, fire_interval: 20}
    pool: mana
    cost: 12
  - name: thunder
    ability: Thunder
    action: weapon
    weapon: {kind: ranged, damage: 9, projectile: bullet, max_projectiles: 1, fire_interval: 20}
    pool: mana
    cost: 20
"""
ITEMS = """# The Items of the Mana fixture (task 28.6): the template's two, a Mana refill, a refill that the maximum caps, and a raise of the Mana maximum.
items:
  - name: heart
    effect: extra_life
    sprite: spark
  - name: canteen
    effect: grant_ability
    ability: Canteen
    sprite: spark
  - name: mana_potion
    effect: mana
    amount: 20
    sprite: spark
  - name: big_potion
    effect: mana
    amount: 255
    sprite: spark
  - name: mana_crystal
    effect: raise_max_mana
    amount: 10
    sprite: spark
"""
PROJECTILES = "# A short life (24 frames) so that a spell's shot is gone before the next cast of the tests (max_projectiles counts the live ones).\nprojectiles:\n  - {name: bullet, motion: straight, speed: 48, lifetime: 24, sprite: spark}\n"
STARTING_STATE = "room: start\nentry_x: 24\nentry_y: 152\nmax_health: 50\nmain_weapon: arcane_blast\nabilities: [Levitate, Firebolt, Frost, Thunder]\n"   # task 30: entry_y and the Item y are 16 up with the trimmed Rooms
MANA = "mana: {max: 50, start: 30}\n"
HUB_ITEMS = (("mana_potion", 40), ("mana_crystal", 56), ("big_potion", 72))      # on the floor of Room hub, away from the arrival point and from the canteen
TEXT = ["  msg.levitate: LEVITATE", "  msg.firebolt: FIREBOLT", "  msg.frost: FROST", "  msg.thunder: THUNDER"]


def write_mana_world(out: Path, base: Path = BASE) -> None:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(base, out)
    c = out / "config"
    game = (c / "game.yaml").read_text().replace("id: game_env", f"id: {GAME_ID}")
    (c / "game.yaml").write_text(game.rstrip("\n") + "\n" + MANA)
    areas = [ln for ln in (c / "areas.yaml").read_text().splitlines() if "environment" not in ln and "desert" not in ln and "drain" not in ln]
    (c / "areas.yaml").write_text("\n".join(areas) + "\n")
    (c / "abilities.yaml").write_text(ABILITIES)
    (c / "weapons.yaml").write_text(WEAPONS)
    (c / "items.yaml").write_text(ITEMS)
    (c / "projectiles.yaml").write_text(PROJECTILES)
    (c / "starting_state.yaml").write_text(STARTING_STATE)
    hud = (c / "hud.yaml").read_text().rstrip("\n")
    (c / "hud.yaml").write_text(hud + "\n  mana_bar: {x: 12, y: 3, width: 10, height: 1, segment_size: 6, tile: 60}\n")
    hub = out / "maps" / "hub.json"
    doc = json.loads(hub.read_text())
    things = next(layer for layer in doc["layers"] if layer["type"] == "objectgroup")["objects"]
    for i, (name, x) in enumerate(HUB_ITEMS):
        things.append({"id": 20 + i, "class": "Item", "name": name, "x": x, "y": 144, "width": 0, "height": 0, "visible": True})
    hub.write_text(json.dumps(doc, indent=1) + "\n")
    with (c / "text.yaml").open("a") as f:
        f.write("\n".join(TEXT) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=None, help="the Game_Project directory (default games/mana_world)")
    a = ap.parse_args()
    write_mana_world(a.out or ROOT / "games" / GAME_ID)


if __name__ == "__main__":
    main()
