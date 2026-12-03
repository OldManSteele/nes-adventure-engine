# Proposal: main weapon, temporary weapons, special items, name entry and the HUD (not applied)

Status: draft for the user's approval (second version, replacing the sidearm-only draft). Nothing in `.kiro/specs/` has been changed.

User decisions (2026-12-03): the engine does not force ranged weapons. There is one **Main_Weapon** per game (a sidearm in the western example), and it is ranged or melee as the game's design says. A pickup gives a **Temporary_Weapon** that replaces the Main_Weapon until it expires, and it ends either by a use counter (shots or swings) or by a time limit; the Main_Weapon then returns. **Special_Items** (mostly Boss rewards, shown as icons, chosen with SELECT) are each ranged or melee and may have their own ammo. Passive items show as collected icons. Details: one Temporary_Weapon slot; the same pickup again adds (uses, or seconds up to the maximum) and a different pickup replaces; the time limit keeps running while a Special_Item is selected; the meter shows seconds remaining for a timed weapon; a death removes the Temporary_Weapon; the meter flashes near expiry (configurable); a melee weapon swings in the facing direction only; SELECT cycles the Main_Weapon, then each Special_Item held, then the Main_Weapon; an empty Special_Item gives the warning flash and falls back to the Main_Weapon; the Player enters a name at New Game (character grid, ERASE, START).

## 1. Model in one paragraph

Every Weapon, in any role, has a **Weapon_Kind** (ranged or melee) and the fields of that kind. The **Main_Weapon** never runs out. While a **Temporary_Weapon** is active (one slot, with its remaining uses or remaining seconds) it is the equipped Weapon in place of the Main_Weapon; when its uses or time reach zero it is removed and the Main_Weapon returns. **Special_Items** are Abilities that carry a Weapon; SELECT cycles Main_Weapon (or the active Temporary_Weapon), Special_Item 1, 2, ... held, then back. A Special_Item may have **Item_Ammo** (a count), or be infinite. **Passive_Items** are Abilities with no Weapon.

## 2. Requirement 23 (Combat System): changes in place, keeping the numbers

| Criterion | Change |
|---|---|
| R23.1 | "THE Game_Config SHALL define every Weapon (the Main_Weapon, each Temporary_Weapon, and the Weapon of each Special_Item) with a Weapon_Kind (ranged or melee), a damage value (1 to 255), and an Armor_Piercing_Level (0 to 3, default 0); a ranged Weapon SHALL also define a projectile reference (a projectile definition of criterion 24), a maximum number of simultaneous projectiles, and a fire interval (1 to 255 frames, default 15), and a melee Weapon SHALL also define the Melee_Hitbox parameters of criterion 10. A Temporary_Weapon SHALL also define its limit, either uses (1 to 255) or seconds (1 to 99), and a maximum equal to or above its pickup amounts. A Special_Item SHALL also define its Ability_ID and optionally an Item_Ammo maximum (1 to 255; none means infinite) and a starting Item_Ammo (0 to the maximum, default 0)." |
| R23.2 | "WHEN the attack button is pressed, THE Player SHALL use the equipped Weapon (the active Temporary_Weapon, or else the Main_Weapon, or the Special_Item that SELECT chose): a ranged Weapon fires its projectile in the Aim_Direction of criterion 8, and a melee Weapon starts a Swing in the direction the Player is facing." |
| R23.3 | unchanged (projectile limit, fire interval, Swing in progress) |
| R23.9 | "WHEN a Special_Item's Ability_ID is missing from the Ability_Mask, THE Engine SHALL leave that Special_Item out of the SELECT cycle." |
| R23.10 to R23.12, R23.19 | **Kept**: the melee rules apply to a melee Weapon in any role. R23.12 also names "a Boss" and "an Enemy" as today. |
| R23.13 | "WHEN the attack button is pressed while the selected Special_Item has an Item_Ammo count of zero, THE Engine SHALL fire no projectile and start no Swing, SHALL give the Ammo_Warning, and SHALL equip the Main_Weapon (or the active Temporary_Weapon); the next attack press uses it." |
| R23.14 | unchanged (sound effect and HUD flash of Requirement 45, criterion 15) |
| R23.15 | "WHEN a Temporary_Weapon with a use limit fires or starts a Swing, THE Engine SHALL reduce its remaining uses by 1, and WHEN a Special_Item with Item_Ammo fires or starts a Swing, THE Engine SHALL reduce its Item_Ammo by 1; the Main_Weapon, a timed Temporary_Weapon, and a Special_Item without Item_Ammo spend no use." |
| R23.16 | "WHEN the Select button is pressed, THE Engine SHALL equip the next entry of the cycle: the Main_Weapon (or the active Temporary_Weapon), then each Special_Item held in the order of the weapons file, then the Main_Weapon again; the HUD SHALL highlight the icon of the equipped Special_Item and no icon WHILE the Main_Weapon or a Temporary_Weapon is equipped; Select SHALL change nothing during a Room_Transition and SHALL be ignored WHILE a Swing is in progress." |
| R23.17 | unchanged except "a melee Weapon" now covers every role |
| R23.18 | update: also rejects a Temporary_Weapon with no limit or with both limits, a pickup amount above its maximum, a Special_Item whose Ability_ID another Special_Item uses, a Starting_State that holds a Temporary_Weapon or a Special_Item, and an unknown projectile reference or Ability_ID. |
| R23.20 | "FOR ALL attack presses with a selected Special_Item at zero Item_Ammo, the Item_Ammo, the Temporary_Weapon, the projectile count, and the Swing state SHALL equal their values before the press (invariant property)." |
| R23.22 | "THE Player SHALL start with the Main_Weapon equipped, as set by the Starting_State, with no Temporary_Weapon and no Special_Item; the Main_Weapon SHALL require no Ability and SHALL be slow compared with the Game_Project's other Weapons of the same Weapon_Kind." |
| New R23.27 | "THE Engine SHALL hold the Temporary_Weapon as one type index and one remaining value (uses, or frames for a time limit)." |
| New R23.28 | "WHEN the Player collects an Item that adds a Temporary_Weapon, THE Engine SHALL add the Item's amount to the remaining value, capped at the maximum, WHEN the Temporary_Weapon is the active type (uses for a use limit, seconds for a time limit), and SHALL replace the active type and set the remaining value to the Item's amount (capped) otherwise." |
| New R23.29 | "WHEN the remaining uses reach zero, or the remaining time reaches zero, THE Engine SHALL remove the Temporary_Weapon, so that the Main_Weapon is equipped again." |
| New R23.30 | "THE remaining time of a timed Temporary_Weapon SHALL decrease by one frame on each frame in which a Physics_Step runs, including while a Special_Item is selected, and SHALL not decrease while a Room_Transition, a pause, or a FROZEN state is in progress; the HUD SHALL show the remaining time in whole seconds rounded up." |
| New R23.31 | "WHEN the Player dies, THE Engine SHALL remove the Temporary_Weapon; the Special_Items and their Item_Ammo SHALL stay (Requirement 51, criterion 11); WHEN the Player selects Continue or New Game, THE Engine SHALL remove the Temporary_Weapon and set every Item_Ammo to the starting value of its Special_Item." |
| New R23.32 | "WHEN the Player collects a Special_Item, THE Engine SHALL set its Item_Ammo to its starting Item_Ammo." |
| New R23.33 | "FOR ALL fire events, the remaining uses and the Item_Ammo SHALL never be negative or above their maxima, and the Main_Weapon SHALL never be blocked for lack of ammo (invariant property)." |

Glossary: **Weapon** becomes "The Main_Weapon, a Temporary_Weapon, or the attack of a Special_Item, with a Weapon_Kind, a damage value, an Armor_Piercing_Level, and the fields of its kind." Keep Weapon_Kind, Swing and Melee_Hitbox. Add Main_Weapon, Temporary_Weapon, Special_Item, Passive_Item, Item_Ammo, Weapon_Meter.

Requirements that mention a Player melee Swing (R26.11 to R26.13, R32.8, R33.15, R46.1) stay as they are.

## 3. Items and drops (Requirements 40, 41, 42, 39)

* R40.1: the Starting_State defines no initial maximum Ammo. R40.4 (restore Ammo) becomes: "WHEN the Player collects an add-temporary-weapon Item, THE Engine SHALL apply Requirement 23, criterion 28; WHEN the Player collects an add-item-ammo Item, THE Engine SHALL add the amount to the named Special_Item's Item_Ammo, capped at its maximum." R40.6 (raise maximum Ammo) is removed. R40.8 and R40.9: ammo values are one byte.
* R41.1 effect types: restore Health, add temporary weapon (names a Temporary_Weapon, amount in uses or seconds), add item ammo (names a Special_Item, amount), raise maximum Health, raise maximum breath, grant Ability, extra life. R41.2 and R41.3: the add-weapon and add-ammo effects are Evictable_Drops like restore Health.
* New R42.21: "THE Game_Config SHALL accept for an Item the optional field requires Ability (an Ability_ID); WHEN a drop roll succeeds for an Enemy whose Item requires an Ability that the Ability_Mask lacks, THE Engine SHALL draw the roll as usual and SHALL create no Drop."
* R39.11 (armor progression check): the highest Armor_Piercing_Level available is the maximum over the Main_Weapon, every Temporary_Weapon that an Item reachable in the fixpoint of R39.13 can give, and every Special_Item whose Ability is reachable.

## 4. Player name and the New Game flow (Requirements 51, 44, 47)

* New R51.17: "WHEN the Player selects New Game (and confirms the erase of criterion 15 where a save exists), THE Engine SHALL show the name entry screen: a grid of the characters that the text file defines for names, the entries ERASE and START, and the name so far. The cursor moves with the D-pad, A adds the highlighted character (up to the name length, 1 to 12, default 8), B deletes the last character, ERASE clears the whole name, and START accepts the name; START with an empty name SHALL do nothing."
* R51.5 changes to: New Game goes title, (erase confirm), name entry, fade out, Ready_Screen, fade in. The Save_Slots are erased when START accepts the name, so leaving the screen by power-off loses nothing.
* R44.1 and R44.13: the Save_Record also holds the name (12 bytes, fixed length with a terminator), and the name is in the checksum. R44.3: Continue restores the name. R44.9 and the Limit_Report count the extra bytes.
* R47.1: the text file defines the name grid, the ERASE and START labels, the name prompt, and the HUD label strings. New R51.18: Config_Error if a name character is absent from the character map.

## 5. HUD (Requirement 45)

* R45.1 elements: player name, Health bar, Weapon_Meter, weapon icon for the active Temporary_Weapon (optional), item icon strip, lives counter, Minimap, Boss Health bar, breath meter (optional).
* R45.4 replaced: "THE HUD SHALL show the Weapon_Meter as the infinity symbol WHILE the Main_Weapon is equipped, or WHILE a Special_Item without Item_Ammo is equipped; as the remaining uses WHILE a Temporary_Weapon with a use limit is active; as the remaining seconds WHILE a timed Temporary_Weapon is active; and as the Item_Ammo WHILE a Special_Item with Item_Ammo is equipped."
* New R45.21 (name): the HUD shows the Player's name at the configured position, left aligned, up to the configured length.
* New R45.22 (icons): "THE HUD file SHALL define for each Ability that has an icon a fixed position, a size of 1×1 to 2×2 Tiles, a normal graphic, and for each Special_Item a highlighted graphic; THE HUD SHALL draw the icon of an Ability only WHILE the Ability_Mask holds it, and the highlighted graphic for the equipped Special_Item (Passive_Items never highlight); the Build_Tool SHALL emit a Config_Error naming the Ability and the HUD element WHEN two icons overlap or extend outside the HUD_Band, and a Config_Error naming the Tile count WHEN the HUD graphics, the font, the icons and their highlighted graphics exceed the 128 Tiles of the HUD bank (design DR2)."
* New R45.23 (expiry flash): "WHEN the remaining seconds or the remaining uses of a Temporary_Weapon fall to the HUD file's flash threshold (1 to 15, default 3), THE HUD SHALL flash the Weapon_Meter as in criterion 15 until the Temporary_Weapon is removed."
* R45.15 unchanged (the Ammo_Warning flash). R45.16 replaced by R45.22. R45.13: icons and the meter update only on change, through the PPU update buffer.
* One palette: the HUD uses background palette 3 only, so "highlighted" is a second graphic (different Tiles), not a different palette.
* Space: the HUD_Band is 32×4 Tiles; the name (up to 8 Tiles), Health bar, Weapon_Meter, lives, Minimap window and the icon strip must fit; the Build_Tool rejects overlaps (R45.7).

## 6. Reference_Game (Requirement 48) and the design

* R48.6 is rewritten: passive Abilities Double_Jump and Wall_Climb; Special_Items Dynamite (ranged, thrown, timed detonation, own Item_Ammo, Armor_Piercing_Level 1) and Pickaxe (melee, Armor_Piercing_Level 2); a Main_Weapon pistol (ranged, slow); Temporary_Weapons rapid fire (timed, 15 seconds), incendiary (use limit, 20), and rifle rounds (use limit, Armor_Piercing_Level 3). Balancing values are set later.
* R48.12 loses "30 Ammo"; R48.13 loses the Ammo pickup and Ammo Upgrade (replaced by Temporary_Weapon and item-ammo Items); R48.14 pistol wording becomes the Main_Weapon; R48.40 progression 0, 1, 2, 3 comes from Temporary_Weapons and Special_Items.
* Design: `weapon_table` (Main_Weapon, Special_Items), new `temp_weapon_table`, `item_table` effect types, Save_Record name field (design 5.9), HUD tile budget (design 5.10), name entry flow (design 5.21), runtime state (about 10 RAM bytes: active Temporary_Weapon type and value, equipped index, Item_Ammo for up to 6 Special_Items; the name 12 bytes), mode table row NAME_ENTRY.

## 7. Tasks

* 10.1 becomes "Implement the Main_Weapon, Temporary_Weapons, Special_Items, Swings, aiming and the Ammo_Warning" with the Verify of R23 (a use limit counts down and the Main_Weapon returns; a time limit shows seconds and keeps running while a Special_Item is selected; the same pickup adds, a different one replaces; death clears it; SELECT cycle; empty Special_Item warns and falls back; melee and ranged in every role; drop gating).
* 6.3 Schemas: weapons (Main_Weapon, Special_Items, Temporary_Weapons), items (new effect types, requires Ability), text (name grid), hud (icons, expiry threshold).
* New task after 12.4 for the name entry screen, with the Save_Record change in 12.1.
* The HUD task of Milestone 2 (task 13): icon strip, highlight, Weapon_Meter with the infinity symbol and seconds, name.
* 23.1 and 23.2 (Reference_Game definitions) updated; the Build_Tool table for `temp_weapon_table`.

## 8. Assumptions to confirm

1. A Special_Item's Item_Ammo is kept through a death and reset on Continue and New Game; a Temporary_Weapon is removed by a death, Continue and New Game.
2. The equipped Special_Item stays equipped through a death and a Room_Transition.
3. Up to 6 Special_Items, a name length of 1 to 12, a time limit of 1 to 99 seconds.
4. The raise-maximum-Ammo Item is removed.
5. The expiry flash threshold applies to uses and seconds with the same number.

## 9. Changes from the genre review (these override sections 2 and 6 where they differ)

The user reviewed Western, medieval, sci-fi and urban weapon sets against the model and decided as follows. New criteria continue the numbering of Requirement 23.

* **R23.24 (projectile definition) is replaced by R23.34:** "THE Game_Config SHALL define every projectile in `projectiles.yaml` with a unique name, a motion (straight, arc, homing, or the name of a Custom motion registered through a hook), a speed (1 to 127 in 1/16 px/frame, default 32), a sprite reference (required), and a lifetime in frames (1 to 255, default 120); an arc projectile SHALL also define gravity (0 to 16 in 1/16 px/frame squared, default 4) and lift (0 to 127 in 1/16 px/frame, default 0, subtracted from the vertical start velocity), with the downward velocity limited to 7.9375 pixels per frame; a homing projectile SHALL also define a turn rate (1 to 16 steps per frame of a 64-step circle, default 2); a projectile MAY define a detonation with a fuse (1 to 255 frames, default 60) and a radius (1 to 4 Metatiles, default 2, or screen); THE Build_Tool SHALL precompute the velocities of each Aim_Direction, and SHALL emit a Config_Error naming `projectiles.yaml`, the definition, and the field IF a value lies outside its range or a reference is unknown (assumption stated for review)." The built-in archetypes of R7.3 become the motions straight, arc and homing, with the optional detonation.
* **R23.35 (homing):** "WHILE a homing projectile is active, THE Engine SHALL on each frame turn its heading toward the center of the hitbox of the nearest target in the Camera_View (for a Player projectile, an Enemy, Miniboss, or Boss, the lowest pool index winning a tie; for an enemy projectile, the Player) by at most the turn rate, and SHALL keep its heading WHEN no target exists; IF a Weapon with a homing projectile allows more than 4 simultaneous projectiles, THEN THE Build_Tool SHALL emit a Config_Error naming the Weapon and the field (CPU budget, assumption stated for review)."
* **R23.36 (spread):** "A ranged Weapon MAY define a shot pattern with a count (1 to 5, default 1) and an angle step (1 to 8 steps of the 64-step circle, default 2); WHEN the Weapon fires, THE Engine SHALL create count projectiles whose headings fan symmetrically around the Aim_Direction by the angle step, SHALL count each projectile against the maximum simultaneous projectiles and the Sprite_Budget, and SHALL spend one use for the shot; IF a pattern produces a projectile heading straight down, or if the maximum simultaneous projectiles multiplied by the projectile's Sprite count exceeds the Player projectiles and weapons category of the Sprite_Budget, THEN THE Build_Tool SHALL emit a Config_Error."
* **R23.37 (hybrid weapon):** "A melee Weapon MAY define a swing projectile (a projectile reference and optionally a shot pattern); WHEN the active frames of a Swing begin, THE Engine SHALL create the swing projectile in the facing direction once per Swing and SHALL spend no extra use; the melee hit and the projectile hit are separate hits, so an Enemy may take both, and the once-per-Swing rule of R23.19 applies to the Melee_Hitbox only."
* **R23.38 (armor piercing, unchanged rule, restated):** "THE Armor_Piercing_Level of a Weapon applies to every hit of that Weapon (melee hit, projectile hit, area damage), and a hit SHALL deal its damage if and only if the level is at or above the target's Armor_Level (Requirement 26, criteria 12 and 13)." A projectile is still destroyed by a hit; passing through enemies is deferred.
* **R23.39 (full-screen damage):** "WHERE a detonation has the radius screen, THE Engine SHALL apply the area damage to every Enemy, Miniboss, and Boss whose hitbox overlaps the Camera_View on the frame of the detonation, each with its own armor test and with the Boss_Vulnerable_Flag respected, and SHALL damage the Player with none of them."
* **R23.40 (utility special items):** "THE Game_Config SHALL accept for a Special_Item the action utility with a built-in utility archetype grapple (range 16 to 128 pixels, default 64; pull speed 1.0 to 8.0 pixels per frame, default 4.0); a lasso is the same archetype with a different Sprite_Definition. WHEN the attack button is pressed with a grapple Special_Item selected and a Grapple_Point of the Room lies within the range, in the facing direction or above the Player, THE Engine SHALL move the Player in the grappling state toward the Grapple_Point's landing position at the pull speed, ignoring input and gravity, and then place the Player standing at the landing position; WHEN no Grapple_Point is in range, THE Engine SHALL do nothing but play the miss sound."
* **R3.4 and Requirement 39 (Grapple_Point placement):** "THE Tiled_Map SHALL place a Grapple_Point with a position, a landing position, the Ability_ID of the Special_Item that uses it, and an optional guards list (Doorway and Placed_Item identifiers); THE Build_Tool SHALL treat the Grapple_Point as an Ability_Gate for the reachability analysis (R39.13) and SHALL emit a Config_Error naming the Tiled_Map file and the Grapple_Point WHEN the landing position puts the standing Player_Hitbox on a solid Metatile or outside the Room, or a guards entry names no Doorway or Placed_Item of the Room." Only Grapple_Points are targets, so a grapple is useful only where the designer placed one.
* **Player state:** the state machine gains GRAPPLING (design 5.4: the 9x9 transition matrix becomes 10x10; R22 lists the states).
* **HUD and SELECT:** a utility Special_Item is an icon in the SELECT cycle like any Special_Item; the Weapon_Meter shows the infinity symbol while it is equipped.
* **Reference_Game:** the western set adds the rifle rounds as a plain Armor_Piercing_Level 3 Temporary_Weapon, a buckshot Temporary_Weapon (shot pattern), a Dynamite Special_Item (arc with detonation), a Lasso Special_Item (grapple, with Grapple_Points in the Canyon), and an EMP-style full-screen item is not needed there.

## 10. Deferred, to revisit

1. **Shared resources (mana)** for several Special_Items, possibly with regeneration. The user likes the idea and wants to revisit it.
2. **Defensive items** (shield, reflect), shelved together with shared resources.
3. Lingering fire or flames left by a blast (not addressed).
4. Projectiles that pass through enemies (not yet).
5. Proximity-triggered mines (not now).
6. Beam weapons (not addressed; a long Melee_Hitbox could stand in).
7. Stun weapons stay forbidden (R23.7). Revisit if a game needs a flashbang or taser.

## 11. Assumptions added by the genre review

1. At most 4 simultaneous projectiles for a homing Weapon.
2. Spread patterns of 1 to 5 projectiles in steps of 1 to 8 of the 64-step circle.
3. A grapple pulls to the landing position and then stands; a lasso uses the same rules.
4. A grapple has no ammo.
