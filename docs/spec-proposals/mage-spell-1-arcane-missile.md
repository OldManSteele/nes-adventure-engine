# Mage game spell 1: the arcane missile, and the ranged Main_Weapon
Ordered by the user (2026-12): "no melee in this game. The default is Arcane Missile ... it has a spell icon like the other spells." Applied.
## Spell 1 as the user gave it
| Property | Value | Config |
|---|---|---|
| Name | arcane missile | `main_weapons[arcane_missile]`, the Starting_State's `main_weapon` |
| Kind | ranged (no melee in the game) | `kind: ranged` |
| On screen at once | 2 | `max_projectiles: 2` |
| Range | a quarter of the screen (64 of 256 pixels); first built at half, tuned by the user | projectile `arcane_missile`: `speed: 64` (4 px a frame), `lifetime: 18` (on screen 16 frames; the lifetime counts the spawn frame and the last frame) |
| Damage | 1 | `damage: 1` |
| Mana | none (the Main_Weapon never spends) | no cost field |
| Icon | a spell icon like the other spells | `weapon_icons` row; Tile 82 (the template's pistol Tile) is a placeholder until the user gives the HUD |
Not set by the user and left at the Engine defaults: fire interval 15 frames, Armor_Piercing_Level 0, the `spark` sprite.
## The spec change
- **R23.22** (requirements/04-combat-and-enemies.md): the Main_Weapon may be melee or ranged; a ranged Main_Weapon spends no Item_Ammo and no Mana and fires under the maximum projectiles and the fire interval. The Config_Error for a ranged Starting_State Main_Weapon is removed.
- **Glossary, Main_Weapon**: "it is a melee or a ranged Weapon".
- **Design 4 (04-combat-enemies-bosses.md), Weapons**: the same; the sentence "A ranged Main_Weapon is a Config_Error (R23.22)" is removed.
- **Build_Tool**: `weapons._start_weapon_check` removed. `test_weapons.py::test_a_ranged_starting_main_weapon_is_refused...` became `test_a_ranged_starting_main_weapon_is_accepted`.
- **Engine**: no change. `weapon.s` already fires a ranged Main_Weapon (the probes use one); a Main_Weapon has `wpn_sel` 0, which never spends.
- **Pins**: only `games/mage` moved (c1af9b8b and ae7f60fa at half a screen, f8f6587f and f01a735b at a quarter). The check adds no bytes to any ROM; the pin tests of the other ROMs pass.
## Left as written
- The upgrade Item `upgrade_main_weapon` still needs a melee Main_Weapon (R23.43 compares Melee_Hitbox widths). The mage game has no such Item.
