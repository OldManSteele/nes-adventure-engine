"""Write the Game_Project `games/spell_world` (task 28.7): the eight spells, their weapon icons and Abilities (R56.8, R23.9, R23.16, D5). The fixture itself and its tests were removed 2026-12
(games/mage covers the spell select); this module stays because make_mage_budget.py takes its ABILITIES, WEAPONS, STARTING_STATE, HUD_ELEMENTS and TEXT.
It is games/mana_world (task 28.6; its Rooms, its Mana, its Item set) with these changes:
  abilities.yaml   Canteen (key), Levitate, and eight spell Abilities (weapon_unlock): Firebolt, Frost, Thunder, Gale, Stone, Shadow, Holy, Meteor
  weapons.yaml     Main_Weapon arcane_blast (melee: R23.22) and eight Special_Items in this file order: firebolt 3, frost_nova 4, thunder 5, gale 6, stone_spike 7, shadow_bolt 8, holy_light 9, meteor 10 Mana
  hud.yaml         weapon_icon at x 1, y 2 (2 x 2 Tiles) with a `weapon_icons` row for each of the nine weapons (Tiles 64, 66 ... 78 and 96 of the placeholder picture), health_bar x 4, mana_bar x 16
  starting_state   main_weapon arcane_blast, abilities Levitate and the eight spell Abilities (a test takes some away at run time)
    .venv/bin/python build_tool/scripts/make_spell_world.py [--out DIR]       # default: games/spell_world
It reads games/mana_world (run make_mana_world.py first when that project changes) and writes only the output directory."""
from __future__ import annotations
import argparse
import re
import shutil
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "games" / "mana_world"
GAME_ID = "spell_world"
SPELLS = (("firebolt", "Firebolt", 3, 3, 64), ("frost_nova", "Frost", 4, 4, 66), ("thunder", "Thunder", 6, 5, 68), ("gale", "Gale", 7, 6, 70),
          ("stone_spike", "Stone", 8, 7, 72), ("shadow_bolt", "Shadow", 9, 8, 74), ("holy_light", "Holy", 11, 9, 76), ("meteor", "Meteor", 12, 10, 78))   # name, Ability, Ability id, Mana cost, icon Tile
ARCANE_ICON = 96
ABILITIES = ("# The key item of the template, the hover of task 28.8 and the eight spells of task 28.7 (weapon_unlock Abilities of the Special_Items; ids 3 to 12 of the 16 the Ability_Mask holds).\n"
             "abilities:\n  - {name: Canteen, id: 10, effect: key, message: msg.canteen}\n  - {name: Levitate, id: 5, effect: levitate, params: {frames: 30}, message: msg.levitate}\n"
             + "".join(f"  - {{name: {a}, id: {i}, effect: weapon_unlock, message: msg.{n}}}\n" for n, a, i, _c, _t in SPELLS))
WEAPONS = ("# The weapons of the spell fixture (task 28.7). arcane_blast is the Main_Weapon (no Mana); the eight spells are in the order that SELECT cycles them.\nmain_weapons:\n"
           "  - {name: arcane_blast, kind: melee, damage: 3, melee_hitbox: {width: 20, height: 16, offset_x: 8, offset_y: 4}, startup_frames: 2, active_frames: 6, recovery_frames: 8}\nspecial_items:\n"
           + "".join(f"  - name: {n}\n    ability: {a}\n    action: weapon\n    weapon: {{kind: ranged, damage: {2 + c}, projectile: bullet, max_projectiles: 2, fire_interval: 20}}\n    pool: mana\n    cost: {c}\n"
                     for n, a, _i, c, _t in SPELLS))
STARTING_STATE = "room: start\nentry_x: 24\nentry_y: 168\nmax_health: 50\nmain_weapon: arcane_blast\nabilities: [Levitate, " + ", ".join(a for _n, a, _i, _c, _t in SPELLS) + "]\n"
HUD_ELEMENTS = ("elements:\n  weapon_icon: {x: 1, y: 2, width: 2, height: 2}\n  health_bar: {x: 4, y: 3, width: 10, height: 1, segment_size: 5}\n"
                "  mana_bar: {x: 16, y: 3, width: 10, height: 1, segment_size: 6, tile: 60}\n"
                f"weapon_icons:\n  - {{weapon: arcane_blast, tile: {ARCANE_ICON}}}\n" + "".join(f"  - {{weapon: {n}, tile: {t}}}\n" for n, _a, _i, _c, t in SPELLS))
TEXT = [f"  msg.{n}: {n.upper().replace('_', ' ')}" for n, _a, _i, _c, _t in SPELLS]
def write_spell_world(out: Path, base: Path = BASE) -> None:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(base, out)
    c = out / "config"
    game = (c / "game.yaml").read_text().replace("id: mana_world", f"id: {GAME_ID}")
    (c / "game.yaml").write_text(game)
    (c / "abilities.yaml").write_text(ABILITIES)
    (c / "weapons.yaml").write_text(WEAPONS)
    (c / "starting_state.yaml").write_text(STARTING_STATE)
    hud = (c / "hud.yaml").read_text()
    head = hud[:hud.index("elements:")]
    (c / "hud.yaml").write_text(head + HUD_ELEMENTS)
    text = (c / "text.yaml").read_text()
    text = "\n".join(ln for ln in text.splitlines() if not re.match(r"\s+msg\.(firebolt|frost|thunder):", ln))
    (c / "text.yaml").write_text(text + "\n" + "\n".join(TEXT) + "\n")
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=None, help="the Game_Project directory (default games/spell_world)")
    a = ap.parse_args()
    write_spell_world(a.out or ROOT / "games" / GAME_ID)
if __name__ == "__main__":
    main()
