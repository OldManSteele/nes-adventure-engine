"""Write the Game_Project `games/light_spell_world` (task 28.5 part 2A): the fixture of the projectile Lights and the light spell (R58.3, R58.6) for test_harness/tests/test_light_spell.py.
It is games/light_world (one unlit Room `dark`, `lights: {max: 3, max_bytes_per_frame: 1, player_radius: 1}`, the plain game ROM `nesbuild build games/light_spell_world --game`) with these changes:
  game.yaml         mana: {max: 50, start: 30}
  abilities.yaml    Canteen (key), Torch and Fireball (weapon_unlock: the two Special_Items)
  projectiles.yaml  bullet, bolt (speed 48 = 3 pixels a frame, lifetime 40 frames)
  weapons.yaml      Main_Weapon short_blade (melee), Special_Items torch (the light spell: utility archetype light, light_frames 90, pool mana, cost 10) and fireball (ranged, projectile bolt,
                    light_radius 2, max_projectiles 2, pool mana, cost 5)
  starting_state    abilities Torch, Fireball
    .venv/bin/python build_tool/scripts/make_light_spell_world.py [--out DIR]       # default: games/light_spell_world
It reads games/light_world and writes only the output directory."""
from __future__ import annotations
import argparse
import shutil
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "games" / "light_world"
GAME_ID = "light_spell_world"
ABILITIES = """# The key item of the template and the two Special_Items of the light fixture (task 28.5 part 2A).
abilities:
  - {name: Canteen, id: 10, effect: key, message: msg.canteen}
  - {name: Torch, id: 3, effect: weapon_unlock, message: msg.torch}
  - {name: Fireball, id: 4, effect: weapon_unlock, message: msg.fireball}
"""
PROJECTILES = """projectiles:
  - {name: bullet, motion: straight, speed: 48, sprite: spark}
  - {name: bolt, motion: straight, speed: 48, lifetime: 40, sprite: spark}
"""
WEAPONS = """# The weapons of the light fixture (task 28.5 part 2A). short_blade is the Main_Weapon. The torch is the light spell: it spends 10 Mana and lights the Player for 90 frames. The fireball spends 5 Mana
# and its projectile carries a Light of radius 2 while it is alive.
main_weapons:
  - {name: short_blade, kind: melee, damage: 3, melee_hitbox: {width: 20, height: 16, offset_x: 8, offset_y: 4}, startup_frames: 2, active_frames: 6, recovery_frames: 8}
special_items:
  - name: torch
    ability: Torch
    action: utility
    utility: {archetype: light}
    light_frames: 90
    pool: mana
    cost: 10
  - name: fireball
    ability: Fireball
    action: weapon
    weapon: {kind: ranged, damage: 4, projectile: bolt, max_projectiles: 2, fire_interval: 10, light_radius: 2}
    pool: mana
    cost: 5
"""
def write_light_spell_world(out: Path, base: Path = BASE) -> None:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(base, out)
    c = out / "config"
    g = (c / "game.yaml").read_text().replace("id: light_world", f"id: {GAME_ID}")
    (c / "game.yaml").write_text(g.rstrip("\n") + "\nmana: {max: 50, start: 30}\n")
    (c / "abilities.yaml").write_text(ABILITIES)
    (c / "projectiles.yaml").write_text(PROJECTILES)
    (c / "weapons.yaml").write_text(WEAPONS)
    s = (c / "starting_state.yaml").read_text()
    (c / "starting_state.yaml").write_text(s.rstrip("\n") + "\nabilities: [Torch, Fireball]\n")
    t = (c / "text.yaml").read_text()
    (c / "text.yaml").write_text(t.rstrip("\n") + "\n  msg.torch: TORCH\n  msg.fireball: FIREBALL\n")
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=None, help="the Game_Project directory (default games/light_spell_world)")
    a = ap.parse_args()
    write_light_spell_world(a.out or ROOT / "games" / GAME_ID)
if __name__ == "__main__":
    main()
