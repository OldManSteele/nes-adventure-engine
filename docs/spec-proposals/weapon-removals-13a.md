# Decisions for task 13A.7 (weapon removals, rapid fire in rounds)
Status: DECIDED by the orchestrator under the user's instruction for this task ("go with any recommendations you have"). Each decision can be reversed; the user saw them in the task report. The removal follows `feature-removals.md`: ids stay reserved, tables keep their numbering, pins move once on purpose.
## 1. Spec wording
- **R48.40:** "the whip ... progression whip 0" became "the pocketknife (and the Bowie knife) ... progression knife 0" ("Decided: knife and lasso" in `catalog-13b.md` says to read whip as pocketknife). Nothing else of the criterion changed.
- **Design 06, the Reference_Game table:** the Abilities row named Pickaxe and Rifle; it now reads "Double_Jump, Slide, the Abilities of the Special_Items Dynamite_Blast and the lasso, at most 16 in total".
- R48.6 and R48.47 already had the decided text (no pickaxe, rounds only); R23 names no removed item. No other spec file changed.
## 2. Engine paths that only the removed items covered
The removed demo items were the only rows for three Engine paths: a melee Special_Item with a swing projectile, Armor_Piercing_Level 2 and Item_Ammo (pickaxe); a ranged Special_Item without Item_Ammo (flare); a time-limited Temporary_Weapon (rapid fire in seconds). Removing the rows would leave those paths untested, and R23.1 still allows a time limit. Decided: the test projects keep one row for each, with names that are no game item: `melee_special` (Ability `Melee_Skill`, id 7), `zap_special` (Ability `Zap_Skill`, id 8) and `timed_burst` (seconds 20). Ids 5 and 6 stay unused. The pistol stays a ranged Main_Weapon row that no Starting_State names, for the probes that fire a Main_Weapon shot.
## 3. A melee Temporary_Weapon is a Config_Error
R23.1 says a Temporary_Weapon is a ranged Weapon, but the Build_Tool accepted the melee spear. With the spear gone, `check_weapons` refuses a melee Temporary_Weapon (naming the file and `temporary_weapons[<name>].kind`). The spear's tests go with it; if the user later asks for a melee ammo upgrade, this check and R23.1 change together.
## 4. Tests that used the removed items
- Tests of a removed item's own behaviour moved to the row that keeps the path (decision 2), with the same assertions.
- Tests that used the pistol as the start now use the melee start: a Swing is checked where a shot was (for example the arena Patrol kill and the Main_Weapon after an Ammo_Warning), and the shots come from rapid fire given by RAM writes.
- The save tests stored `wpn_main = 1` as "the other Main_Weapon"; the start is row 1 now, so they store 0, which keeps a restore distinct from a New Game.
- The arena pickup of rapid fire is 30 rounds (the approved default), so the session rule "the pickup amount is the configured use limit" holds.
## 5. HUD demo weapons table size
The first HUD demo table (pistol, short_blade, rapid_fire, timed_burst, buckshot, dynamite, lasso) was 21 bytes over the fixed bank of the `hook_demo` ROM. The HUD demos keep only what the HUD tests use: `short_blade`, buckshot (uses), `timed_burst` (seconds), dynamite (Item_Ammo) and the lasso (no Item_Ammo, the icon of Ability 4).
## 6. Arena meter latency
Found while rewriting `test_arena_hud.py`: in the arena the meter looks on every fourth frame and a flash event takes the HUD frame, so in one of four phases the meter waits for the flash to end. Not fixed here (no HUD code is in scope); carried to 13A.12, which redesigns the HUD.
