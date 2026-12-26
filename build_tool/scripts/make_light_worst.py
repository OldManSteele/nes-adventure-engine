"""Write the Game_Project `games/light_worst` (task 28.5 part 2B-2): the worst-case frame of the Lights (R58.8) and the playable demo of the light spell.
It is games/light_vworld (three unlit Rooms: `start` Horizontal_Scrolling 48 x 13, `hub` Non_Scrolling 16 x 13, `climb` Vertical_Scrolling 16 x 40; Transition_Scrolls start east to hub and hub up to climb) with:
  game.yaml         lights: {max: 3, max_bytes_per_frame: 1, player_radius: 1} (the tests build copies with 2), mana: {max: 50, start: 50, regen_frames: 20}, max_health 50 in the Starting_State
  abilities.yaml    Canteen (key), Torch and Fireball (weapon_unlock)
  projectiles.yaml  bullet (the Main_Weapon's shot and the gunners'), bolt (the fireball, speed 3 pixels a frame, lifetime 40 frames)
  weapons.yaml      Main_Weapon short_blade (melee), Special_Items pistol (ranged, 1 shot at once, no Light), torch (the light spell, 90 frames, 5 Mana) and fireball (a shot with light_radius 2, 2 at once, 2 Mana)
  enemies.yaml      walker (Patrol), wave (Sine_Flyer) (no Shooter: see ENEMIES); physics.yaml max_active_enemies 2 (the slice's worst frame, task 15, has 2 live Enemies and 3 shots)
  maps              Enemy placements in `start` (4 in the first screens) and in `climb` (4 on the first rows above the floor), none in `hub`
  hud.yaml          health_bar and mana_bar
Controls in the ROM: D-pad move, A jump, B fire, SELECT changes the weapon (blade, pistol, torch, fireball), START pauses.
    .venv/bin/python build_tool/scripts/make_light_worst.py [--out DIR]       # default: games/light_worst
It reads games/light_vworld and writes only the output directory."""
from __future__ import annotations
import argparse
import json
import shutil
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "games" / "light_vworld"
GAME_ID = "light_worst"
ABILITIES = """# The key item of the template and the two Special_Items of the light fixture (task 28.5 part 2B-2).
abilities:
  - {name: Canteen, id: 10, effect: key, message: msg.canteen}
  - {name: Torch, id: 3, effect: weapon_unlock, message: msg.torch}
  - {name: Fireball, id: 4, effect: weapon_unlock, message: msg.fireball}
  - {name: Pistol, id: 5, effect: weapon_unlock, message: msg.pistol}
"""
PROJECTILES = """projectiles:
  - {name: bullet, motion: straight, speed: 48, sprite: spark}
  - {name: bolt, motion: straight, speed: 48, lifetime: 40, sprite: spark}
"""
WEAPONS = """# The weapons of the worst-case Light project (task 28.5 part 2B-2). short_blade is the Main_Weapon (the Player starts with a melee Weapon, R23.22). The pistol is a Special_Item (1 shot at once, no Light, free). The torch is the light spell (5 Mana, 90 frames); the fireball is a shot with
# a Light of radius 2 (2 Mana, 2 at once, a shot lives 40 frames).
main_weapons:
  - {name: short_blade, kind: melee, damage: 3, melee_hitbox: {width: 20, height: 16, offset_x: 8, offset_y: 4}, startup_frames: 2, active_frames: 6, recovery_frames: 8}
special_items:
  - name: pistol
    ability: Pistol
    action: weapon
    weapon: {kind: ranged, damage: 2, projectile: bullet, max_projectiles: 1, fire_interval: 6}
  - name: torch
    ability: Torch
    action: utility
    utility: {archetype: light}
    light_frames: 90
    pool: mana
    cost: 5
  - name: fireball
    ability: Fireball
    action: weapon
    weapon: {kind: ranged, damage: 4, projectile: bolt, max_projectiles: 2, fire_interval: 6, light_radius: 2}
    pool: mana
    cost: 2
"""
ENEMIES = """# The Enemies of the worst-case Light project (task 28.5 part 2B-2): a Patrol and a Sine_Flyer with the spark Sprite (as games/combat_world). Health is high so that they stay on the screen.
# No Shooter: with two Shooters (and their bullets) the same route lags without any Light code (the Engine's own limit, recorded in docs/maintainer-notes/task-28/28.5-plan.md).
enemies:
  - {name: walker, archetype: Patrol, health: 30, contact_damage: 1, speed: 12, sprite: spark}
  - {name: wave, archetype: Sine_Flyer, health: 30, contact_damage: 1, speed: 20, sprite: spark, params: {amplitude: 24, period: 100}}
"""
HUD_MANA = "  mana_bar: {x: 12, y: 3, width: 10, height: 1, segment_size: 5, tile: 60}\n"
STARTING_STATE = "room: climb\nentry_x: 48\nentry_y: 584\nmax_health: 50\nmain_weapon: short_blade\nabilities: [Pistol, Torch, Fireball]\n"
# Enemy placements (Room: name, x, y). A ground Enemy stands with y = floor top - 8 (the spark Sprite is 8 pixels high); the floor of `start` has its top at y 176, the floor of `climb` at y 608.
PLACEMENTS = {
    "start": [("walker", 120, 168), ("walker", 200, 168), ("wave", 232, 100), ("walker", 300, 168), ("walker", 360, 168), ("wave", 420, 100), ("walker", 520, 168), ("walker", 640, 168)],
    "climb": [("walker", 120, 600), ("walker", 160, 600), ("wave", 100, 540), ("walker", 140, 480), ("wave", 120, 400)],
}
def add_enemies(path: Path, items: list[tuple[str, int, int]]) -> None:
    doc = json.loads(path.read_text())
    objs = next(layer for layer in doc["layers"] if layer.get("type") == "objectgroup")["objects"]
    ident = max([o["id"] for o in objs], default=0)
    for name, x, y in items:
        ident += 1
        objs.append({"id": ident, "class": "Enemy", "name": name, "x": x, "y": y, "width": 0, "height": 0, "visible": True})
    path.write_text(json.dumps(doc, indent=1) + "\n")
def write_light_worst(out: Path, base: Path = BASE) -> None:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(base, out)
    c = out / "config"
    g = (c / "game.yaml").read_text().replace("id: light_vworld", f"id: {GAME_ID}")
    (c / "game.yaml").write_text(g.rstrip("\n") + "\nmana: {max: 50, start: 50, regen_frames: 20}\n")
    (c / "abilities.yaml").write_text(ABILITIES)
    (c / "projectiles.yaml").write_text(PROJECTILES)
    (c / "weapons.yaml").write_text(WEAPONS)
    (c / "enemies.yaml").write_text(ENEMIES)
    (c / "physics.yaml").write_text((c / "physics.yaml").read_text().rstrip("\n") + "\n# The Enemy_Pool of the worst-case Light project (task 28.5 part 2B-2): 2 live Enemies, as the slice's worst frame.\nmax_active_enemies: 2\n")
    (c / "starting_state.yaml").write_text(STARTING_STATE)
    (c / "hud.yaml").write_text((c / "hud.yaml").read_text().rstrip("\n") + "\n" + HUD_MANA)
    t = (c / "text.yaml").read_text()
    (c / "text.yaml").write_text(t.rstrip("\n") + "\n  msg.torch: TORCH\n  msg.fireball: FIREBALL\n  msg.pistol: PISTOL\n")
    for room, items in PLACEMENTS.items():
        add_enemies(out / "maps" / f"{room}.json", items)
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=None, help="the Game_Project directory (default games/light_worst)")
    a = ap.parse_args()
    write_light_worst(a.out or ROOT / "games" / GAME_ID)
if __name__ == "__main__":
    main()
