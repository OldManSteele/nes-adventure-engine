# Requirement proposals for 13A and 13B, part 1
Status: PROPOSED. Nothing in `.kiro/specs` is edited. Every decision comes from `catalog-13b.md` and `slice-rework-13a.md` (the user's answers). 13B.5 applies the edits the user approves.

Ids: the shorthand "R2.13", "R4.8", "R4.22" names the file (02, 04) and the criterion. The full id is the Requirement number plus the criterion: R2.13 is Requirement 10, criterion 13 (written R10.13 below); R4.8 and R4.22 are R23.8 and R23.22. "(new)" criteria take the next free number of their Requirement. Where a value is not set by the user the criterion names a Game_Config field and a range; the value is listed under "Values for 13B.2".

---
## 1. Camera locked on the Player (13A.1)

### R10.13 (R2.13)
**Current:** "13. WHILE a Horizontal_Scrolling Room is active, THE Camera SHALL change only its horizontal position and keep the Player within the central third of the screen width."
**Proposed:** "13. WHILE a Horizontal_Scrolling Room is active, THE Camera SHALL change only its horizontal position and keep the horizontal centre of the standing Player_Hitbox (the Player_Position, not the smaller hitbox of a slide) at the horizontal centre of the screen (pixel 128), except where the Camera is clamped by criterion 15 or 16."
**Effect:** Camera tests and the 50-sequence Room tests change their expected Camera values (13A.1); no dead zone, so Streaming still needs one column per 16 pixels.

### R10.14 (R2.14)
**Current:** "14. WHILE a Vertical_Scrolling Room is active, THE Camera SHALL change only its vertical position and keep the Player within the central third of the Playfield height, measured against the 208-scanline Playfield (the visible area below the HUD_Band) and not against the full 240-scanline screen."
**Proposed:** "14. WHILE a Vertical_Scrolling Room is active, THE Camera SHALL change only its vertical position and keep the vertical centre of the standing Player_Hitbox (the Player_Position, not the smaller hitbox of a slide) at the vertical centre of the 208-scanline Playfield (the visible area below the HUD_Band, not the full 240-scanline screen), except where the Camera is clamped by criterion 15 or 16."
**Effect:** as R10.13 (13A.1, 13A.9: the Camera does not jump when the slide hitbox shrinks).

R10.15 to R10.17 stay unchanged. The Camera initialisation of R14.17 and the Camera after a Room_Transition or Direct_Load centre the Player where the bounds allow (no new criterion).

---
## 2. Aim up or forward only (13A.2)

### R23.8 (R4.8)
**Current:** "8. WHEN the attack button is pressed with a ranged Weapon equipped, THE Engine SHALL choose the Aim_Direction from the directional input held on that frame: up and left or right held, up-forward toward the held horizontal side; up alone held, up; down and left or right held, down-forward toward the held horizontal side; left or right alone, or no direction, or down alone, forward in the facing direction (the facing direction first updated to the held horizontal side). THE Engine SHALL provide no Aim_Direction straight down."
**Proposed:** "8. WHEN the attack button is pressed with a ranged Weapon equipped, THE Engine SHALL choose the Aim_Direction from the directional input held on that frame: up held (alone or with left or right), up; otherwise forward in the facing direction (the facing direction first updated to the held horizontal side). THE Engine SHALL provide no diagonal Aim_Direction and no Aim_Direction straight down."
**Effect:** 13A.2. The Build_Tool precomputes two Player aim vectors (R23.24); the up-forward and down-forward rows leave the velocity tables; aim tests change.

### R23.21 (R4.21)
**Current:** "21. FOR ALL Aim_Directions and all ranged Weapons, the initial projectile velocity SHALL never have a downward vertical component together with a zero horizontal component (invariant property)."
**Proposed:** "21. FOR ALL Aim_Directions of the Player and all ranged Weapons, the initial projectile velocity SHALL have no downward vertical component (invariant property); the aimed shots of Enemies (the Turret `aimed` mode) and the shot patterns of R23.35 keep their own headings."
**Effect:** the invariant is stricter for the Player; the Turret keeps eight directions; 13A.2 tests.

### Glossary: Aim_Direction (00, line 55)
**Current:** "- **Aim_Direction**: The direction in which a ranged Weapon fires, one of forward (the facing direction), up-forward, up, and down-forward. The Engine provides no straight-down Aim_Direction."
**Proposed:** "- **Aim_Direction**: The direction in which a ranged Weapon of the Player fires, one of forward (the facing direction) and up. The Engine provides no diagonal and no straight-down Aim_Direction for the Player."
Other places that name diagonals or down-forward: R23.35 (shot pattern, "heading straight down": stays; it covers fans of Enemy and Temporary_Weapon shots), R23.24 (velocity per Aim_Direction: wording stays, the table is smaller). No other criterion names them. Design file `design/04-combat-enemies-bosses.md` and the tasks (R4.8 users: task line 778) must drop the diagonal rows (listed under "Conflicts found").

---
## 3. The whip is the Main_Weapon (13A.3)

### R23.22 (R4.22)
**Current:** "22. THE Player SHALL start with the Main_Weapon equipped, as set by the Starting_State, with no Temporary_Weapon and no Special_Item; the Main_Weapon SHALL require no Ability and SHALL be slow compared with the Game_Project's other Weapons of the same Weapon_Kind."
**Proposed:** "22. THE Player SHALL start with the Main_Weapon equipped, as set by the Starting_State, with no Temporary_Weapon and no Special_Item; the Main_Weapon SHALL be a melee Weapon (the whip in the Reference_Game), SHALL require no Ability, SHALL attack in the facing direction only, and SHALL never run out. IF the Starting_State names a ranged Weapon as the Main_Weapon, THEN THE Build_Tool SHALL emit a Config_Error naming the Game_Config file and the field path."
**Effect:** 13A.3; fixtures and demos that start with a pistol or sword change (14 projects listed in catalog-13b.md section 3). R23.13, R23.20 and R23.33 still hold. The "slow compared with other Weapons" clause is dropped.

### R48.14
**Current:** "14. THE Reference_Game SHALL define a ranged pistol as the Main_Weapon of the Starting_State, with an Armor_Piercing_Level of 0, a slow fire interval (value set during balancing), a maximum of 2 simultaneous projectiles, 2 seconds of Player invincibility after damage, a 2-second Boss title card, a second phase at 50 percent Health for each Phase_Runner Boss, and a HUD of at most 24 pixels in height."
**Proposed:** "14. THE Reference_Game SHALL define a melee whip as the Main_Weapon of the Starting_State, with an Armor_Piercing_Level of 0 and no starting gun, 2 seconds of Player invincibility after damage, a 2-second Boss title card, a second phase at 50 percent Health for each Phase_Runner Boss, and a HUD of at most 24 pixels in height."
**Effect:** 13A.3. The fire interval and the 2 simultaneous projectiles move to each ranged Temporary_Weapon (values for 13B.2).

### R23.2 and R23.17 (adjusted for the whip)
**Current R23.17:** "17. WHILE the Player is climbing, THE Engine SHALL ignore attack presses (assumption stated for review)."
**Proposed R23.17:** "17. WHILE the Player is climbing or sliding, THE Engine SHALL ignore attack presses."
R23.2 stays: a melee Weapon starts a Swing in the facing direction. The Swing can start in any airborne state (see new R23.42).
**Effect:** 13A.3, 13A.9; the State_Transition_Table of R22.4 lists "attack while sliding" as a Blocked_Transition.

### R23.42 (new): swing in the air
"42. THE Player SHALL be able to start a Swing of a melee Weapon while grounded or airborne (jumping or falling, including after a Double_Jump); the Melee_Hitbox follows R23.10 to R23.12 from the Player's current position and facing direction, and the attack SHALL be blocked only WHILE the Player is climbing, sliding, knocked back, dead, frozen or in a Room_Transition."
**Effect:** 13A.3; tests of a swing in the air hitting a high hitbox (the Weak_Point rule of section 9).

### R23.43 (new): the whip and the lasso reach
"43. THE Game_Config SHALL define the whip as the Main_Weapon with a Melee_Hitbox width within 1 to 64 pixels (field `whip.width`, value set in 13B.2), and the lasso as a second melee Main_Weapon definition with a Melee_Hitbox width greater than the width of the whip; IF the lasso width is not greater than the whip width, THEN THE Build_Tool SHALL emit a Config_Error naming the Game_Config file and both fields."
**Effect:** 13A.3; the reach values wait for 13B.2.

### R41.1: new Item effect `upgrade_main_weapon`
**Current (R41.1, effect list):** "... an effect type (restore Health, add temporary weapon, add item ammo, raise maximum Health, grant Ability, or extra life) ..."
**Proposed:** "... an effect type (restore Health, add temporary weapon, add item ammo, raise maximum Health, grant Ability, extra life, or upgrade Main_Weapon) ..." and R41.2 treats an Item of effect upgrade Main_Weapon as a Protected_Item like grant Ability.

### R23.44 (new): the `upgrade_main_weapon` effect
"44. WHEN the Player collects an Item whose effect is `upgrade_main_weapon`, THE Engine SHALL replace the Main_Weapon definition by the Weapon the Item names (the whip by the lasso) and SHALL set the Item's Collected_Flag on the same frame; the replacement SHALL be permanent, SHALL be kept by a death, a Checkpoint respawn, a Continue and a save, and SHALL be removed only by New Game. IF the Weapon an Item names is not a melee Weapon, or the Item is collected twice, THEN the Build_Tool SHALL emit a Config_Error (first case) and the Engine SHALL leave the Main_Weapon unchanged (second case)."
**Effect:** 13A.3, 13A.4 (the Save_Record holds the upgrade as a bit of the Flag_Bitfield, so no new Save_Record field); R51.11 stays true as it is (it says nothing that removes the upgrade); the lasso Item and its tests.

### R23.45 (new): the `grapple` property
"45. THE Game_Config MAY give a melee Main_Weapon the property `grapple` (range 16 to 128 pixels, default 64; pull speed 1.0 to 8.0 pixels per frame, default 4.0). WHEN the attack button is pressed with a Main_Weapon that has the property `grapple` equipped and a Grapple_Point meets the conditions of criterion 39, THE Engine SHALL perform the grapple of criterion 39 and SHALL start no Swing; WHEN no Grapple_Point meets the conditions, THE Engine SHALL start a Swing of that Weapon as a melee attack."
**Effect:** 13A.3; the existing grapple tests (task 10.x grapple) move to the lasso. The old "miss sound with no swing" of R23.39 is dropped.

---
## 4. Grapple as a Main_Weapon property (R23.39)

### R23.39
**Current:** "39. THE Game_Config SHALL accept for a Special_Item the action utility with the built-in utility archetype grapple (range 16 to 128 pixels, default 64; pull speed 1.0 to 8.0 pixels per frame, default 4.0); a lasso is the same archetype with a different Sprite_Definition. WHEN the attack button is pressed with a grapple Special_Item selected and a Grapple_Point of the Room lies within 16 pixels (one Metatile) of the center of the Player_Hitbox horizontally and within the range, in the facing direction or above the Player, and the Grapple_Point is at least 8 pixels above the bottom of the Player_Hitbox, THE Engine SHALL move the Player in the grappling state toward the Grapple_Point's landing position at the pull speed, ignoring input and gravity, and then place the Player standing at the landing position, which is the standing Player_Hitbox centered on the Grapple_Point horizontally with its bottom on the Grapple_Point (the Player stands on the ledge with part of the hitbox over the drop; engine fix list item 7); WHEN no Grapple_Point is in range, THE Engine SHALL do nothing but play the miss sound."
**Proposed:** "39. THE Game_Config SHALL accept the property `grapple` (criterion 45) on a melee Main_Weapon (range 16 to 128 pixels, default 64; pull speed 1.0 to 8.0 pixels per frame, default 4.0). WHEN the attack button is pressed with a Main_Weapon that has the property `grapple` equipped and a Grapple_Point of the Room lies within 16 pixels (one Metatile) of the center of the Player_Hitbox horizontally and within the range, in the facing direction or above the Player, and the Grapple_Point is at least 8 pixels above the bottom of the Player_Hitbox, THE Engine SHALL start no Swing and SHALL move the Player in the grappling state toward the Grapple_Point's landing position at the pull speed, ignoring input and gravity, and then place the Player standing at the landing position, which is the standing Player_Hitbox centered on the Grapple_Point horizontally with its bottom on the Grapple_Point (the Player stands on the ledge with part of the hitbox over the drop; engine fix list item 7)."
Also: R23.1 ("the action ... or the utility of criterion 39") loses "or the utility of criterion 39": a Special_Item's action is a Weapon. R39.13 and R39.14 name the Special_Item that uses a Grapple_Point: see "Conflicts found".
**Effect:** 13A.3, 13A.7 (the Lasso Special_Item and its Ability go away).

---
## 5. Removals (13A.7)

### R48.6
**Current:** "6. THE Reference_Game SHALL define the Main_Weapon pistol (ranged), the passive Ability Double_Jump (one additional airborne jump), and the Special_Items Dynamite_Blast (thrown arc projectile, 2-second fuse, 2-Metatile area damage radius, own Item_Ammo, Armor_Piercing_Level 1), Pickaxe (melee Weapon, Armor_Piercing_Level 2), and Lasso (grapple, used at Grapple_Points)."
**Proposed:** "6. THE Reference_Game SHALL define the Main_Weapon whip (melee), the lasso as the upgrade of the whip (the Item effect `upgrade_main_weapon`, with the property `grapple`, used at Grapple_Points), the passive Ability Double_Jump (one additional airborne jump), the Ability Slide (R17.18), and the Special_Item Dynamite_Blast (thrown arc projectile, 2-second fuse, 2-Metatile area damage radius, own Item_Ammo, Armor_Piercing_Level 1)."
**Effect:** 13A.3, 13A.7. The Abilities with ids 4, 5 and 6 (Pickaxe_Skill 5, Torch 6) stay reserved and are never reused.

### R48.47
**Current:** "47. THE Reference_Game SHALL define at least three Temporary_Weapons (one timed, one with a use limit, and one with a shot pattern; for example rapid fire, rifle rounds with Armor_Piercing_Level 3, and buckshot), at least one Special_Item of each action (a thrown arc projectile, a melee Weapon, and a grapple with at least one Grapple_Point in a Room), and SHALL pass Requirement 23, criteria 24 to 39, with no Config_Errors."
**Proposed:** "47. THE Reference_Game SHALL define at least two Temporary_Weapons, both with a use limit counted in rounds (rapid fire, and armor-piercing ammo with Armor_Piercing_Level 2), the Special_Item Dynamite_Blast (a thrown arc projectile), and at least one Grapple_Point in a Room for the lasso, and SHALL pass Requirement 23, criteria 24 to 45, with no Config_Errors."
**Effect:** 13A.7, 13A.8; R23.1's "at most 6 Special_Items" stays. The melee Special_Item, the timed and the shot-pattern Temporary_Weapon are no longer required (the engine still supports them).

### R48.40
**Current:** "40. THE Reference_Game SHALL define at least one Enemy with an Armor_Level of 1, at least one with an Armor_Level of 2, and at least one with an Armor_Level of 3, each placed in at least one Room, so that the pistol, the Temporary_Weapons of criterion 47, and the Special_Items of criterion 6 form the Armor_Piercing_Level progression 0, 1, 2, 3 across the Areas, and SHALL pass the armor progression check of Requirement 39, criterion 11 with no warnings."
**Proposed:** "40. THE Reference_Game SHALL define at least one Enemy with an Armor_Level of 1 and at least one with an Armor_Level of 2, each placed in at least one Room, so that the whip, the Special_Item of criterion 6 and the Temporary_Weapons of criterion 47 form the Armor_Piercing_Level progression whip 0, dynamite 1, armor-piercing ammo 2 across the Areas, and SHALL pass the armor progression check of Requirement 39, criterion 11 with no warnings. Level 3 is reserved for a later ammo upgrade and no Enemy has an Armor_Level of 3 until it exists."
**Effect:** 13A.7, 13A.8; the armored cannon planned at Armor_Level 3 (catalog section 1) becomes Armor_Level 2 or waits (listed under "Values for 13B.2").

### Examples in R23 and the glossary
- Requirement 23 holds no example of buckshot, pickaxe, flare, torch, sword or spear. The only example is "a lasso is the same archetype" in R23.39 (removed above with the Special_Item).
- Glossary (00): Main_Weapon "(a sidearm in a western game)". **Proposed:** "- **Main_Weapon**: The one Weapon that the Player always has and that never runs out (the whip in a western game); it is melee." Temporary_Weapon: **Proposed:** "A ranged Weapon (a gun) that a pickup gives for a limited number of uses (rounds) and that replaces the Main_Weapon until the rounds run out; the Player holds at most one, and a death removes it." Special_Item: no example to remove.
- "buckshot", "pickaxe", "flare", "torch", "sword", "spear" occur in R48.6, R48.47 and in fixtures and tasks only (the removals above).

---
## 6. Ammo (13A.7, 13A.8)

### R23.1 (Temporary_Weapon limit)
**Current:** "A Temporary_Weapon SHALL also define its limit, either uses (1 to 255) or seconds (1 to 99), and a maximum that is at least every pickup amount."
**Proposed:** "A Temporary_Weapon SHALL be a ranged Weapon and SHALL also define its limit, either uses (rounds, 1 to 255) or seconds (1 to 99), and a maximum that is at least every pickup amount; the Reference_Game uses rounds only."
(The rest of R23.1 is unchanged except the utility clause of section 4.)

### R23.46 (new): rounds and caps
"46. WHEN a Temporary_Weapon with a use limit fires, THE Engine SHALL spend one round per shot (R23.15); WHEN the Player collects the Item of that Temporary_Weapon, THE Engine SHALL set the remaining rounds to the Item's amount (the default rounds of the weapon, `default_rounds`, 1 to the maximum) WHEN it is not the active type, and SHALL add the amount up to the maximum WHEN it is the active type (R23.28); WHEN the rounds reach zero, THE Engine SHALL remove the Temporary_Weapon (R23.29) until the Player collects it again."
**Effect:** 13A.7; the existing rules R23.28 and R23.29 already do this, so the new criterion is a restatement and 13B.2 sets `default_rounds` and the cap. Could be merged into R23.28 at 13B.5.

### R23.47 (new): guns only as Temporary_Weapons with maximum range
"47. THE Player's ranged Weapons (the guns) SHALL be Temporary_Weapons or the Weapon of a Special_Item; each projectile of a Temporary_Weapon SHALL have a range (lifetime times speed, R23.24) of at least the width of the Camera_View (256 pixels), so that a shot ends at a solid Metatile, an Enemy, a Boss or the Room edge and not by its lifetime; IF a Temporary_Weapon projectile has a shorter range, THEN THE Build_Tool SHALL emit a Config_Error naming `projectiles.yaml`, the projectile and the range."
**Effect:** 13A.8; the 48-pixel short-range rule of 13A.3 (slice-rework-13a.md section 3) is dropped.

### R23.31 and R51.11 (ammo upgrades lost on death, not saved)
**Current R23.31 (first part):** "31. WHEN the Player dies, THE Engine SHALL remove the Temporary_Weapon; the Special_Items and their Item_Ammo SHALL stay (Requirement 51, criterion 11); ..."
**Check:** it already removes the Temporary_Weapon, so ammo upgrades (rapid fire, armor-piercing ammo) are lost on death. **Proposed addition:** "...; the lasso upgrade of R23.44 SHALL stay." R51.11 ("SHALL remove the Temporary_Weapon, SHALL leave the Item_Ammo ..., the Ability_Mask, every maximum value, and the Flag_Bitfield ... unchanged") needs no change: the lasso upgrade lives in the Flag_Bitfield (R23.44). R23.15 and R23.29 need no change (rounds decrease per shot; zero removes the weapon). Saves: the Save_Record of 13A.4 criterion 3 holds the Item_Ammo and no Temporary_Weapon, so ammo upgrades are not saved and a Continue starts without one; add this sentence to the new Requirement 52: "A Continue SHALL start with no Temporary_Weapon."

### R39.11 and armor-piercing ammo
The first armor-piercing ammo is Armor_Piercing_Level 2 (R48.40 above). R39.11 (armor progression check) stays; its list of "available Weapons" is the whip, the Temporary_Weapons an Item can give, and the Special_Items.

---
## 7. Slide (13A.9)

### R18.12 (new): the Ability effect `slide`
"12. WHERE the Player holds an Ability whose Ability_Effect_Archetype is `slide`, THE Player SHALL slide WHEN the down button and a horizontal direction are held while the Player is grounded and running and the B button is newly pressed; the slide SHALL go in the held direction, SHALL last the slide duration (field `duration`, 8 to 32 frames, default 16, about 40 pixels), SHALL give no invincibility frames, and SHALL apply contact damage, hazards and knockback as normal. WHEN down is held with no horizontal direction (or down alone) and B is pressed, THE Engine SHALL start an attack (R23.2) and no slide."
Added to R6/R7: the list of Ability_Effect_Archetypes (R7.4, R6.? line 161) gets `slide` and `key` (below).

### R18.13 (new): slide hitbox
"13. WHILE the Player is sliding, THE Collision_System SHALL use a Player_Hitbox of 10 pixels wide and 12 pixels tall with its bottom edge at the bottom edge of the standing Player_Hitbox (standing: 10 by 24), so that a slide passes through a gap one Metatile high; the Camera (R10.13, R10.14) and the Doorway and Door tests that name the standing Player_Hitbox SHALL keep using the standing Player_Hitbox."

### R18.14 (new): standing up under a low ceiling
"14. WHEN the slide duration ends and the standing Player_Hitbox would overlap a solid Metatile, THE Engine SHALL continue the slide in the same direction until the standing Player_Hitbox overlaps no solid Metatile, and THEN SHALL return the Player to the grounded standing state. IF a solid Metatile stops the horizontal movement while the Player cannot stand, THEN THE Player SHALL stay low, and only a slide in the other direction (down, the other horizontal direction and B) SHALL be accepted."

### R18.15 (new): slide restrictions
"15. THE Player SHALL NOT start a slide while airborne, while climbing, while attacking (a Swing in progress), or while knocked back, dead, frozen or in a Room_Transition; WHILE sliding, THE Player SHALL NOT attack, use a Special_Item or climb; WHEN a slide moves the Player off a ledge, THE Engine SHALL switch the Player to the airborne state (a fall)."

### R18.16 (new): low passage check
"16. IF a Room contains a passage whose clear height is below the standing Player_Hitbox height and whose length is greater than the slide distance (the speed times the duration of the Ability `slide`), THEN THE Build_Tool SHALL emit a Config_Error naming the Room and the passage."

### R15.11 (Physics_Report line)
**Current:** "11. WHEN a build succeeds, THE Build_Tool SHALL print in the Physics_Report the maximum jump height of a Full_Jump in pixels and in Metatiles, the minimum jump height of a Tap_Jump in pixels, the horizontal distance of a Full_Jump at the walking speed in pixels, and, for each Ability whose Ability_Effect_Archetype grants extra airborne jumps, the extra height in pixels that each additional jump adds when performed at the apex of the previous jump, each computed by simulating the per-frame Physics_Step of Requirement 17, criteria 2 and 3."
**Proposed (addition at the end):** "... and, for each Ability whose Ability_Effect_Archetype is `slide`, the slide distance in pixels, each computed by ..."

### Related criteria of Requirement 17 and 22
- R17.11 (new wording): "THE Collision_System SHALL use the Player_Hitbox for every Player test ... (the sliding hitbox of R18.13 WHILE the Player slides)". R17.16 (no overlap after a Physics_Step) holds for the sliding hitbox.
- R22.2: the Player_State set gains `sliding`. R22.4: Blocked_Transitions gain "attack while sliding" and "slide while airborne, climbing or attacking".
- Glossary Player_Hitbox: "... that the Collision_System uses for the Player in the standing state" gains "(the sliding state uses the smaller hitbox of R18.13)".
- R11.16 and R20: unchanged (the standing hitbox at an Entry_Position; a slide cannot start on a ladder).
**Effect:** 13A.9: new Player state, second hitbox, animation, low-passage check; tests of doors, transitions, damage and the vertical Camera with a sliding Player.

---
## 8. Key items and environments (13A.10)

### R6.3 and the Ability_Mask limit
**Current R6.3:** "3. THE Engine SHALL size the Ability_Mask to hold at least 16 bits and SHALL document the maximum Ability count as the Ability_Mask bit width."
**Proposed (addition):** "The Ability_Mask has 16 bits (Ability_ID 0 to 15), shared by Abilities, key items and the Special_Item of Dynamite; the ids 4, 5 and 6 stay reserved (removals). IF 13B.1 needs more Ability_IDs than free bits, THE Ability_Mask MAY be widened to 24 or 32 bits (2 more bytes of RAM, the Save_Record and the HUD icons follow)."
**Effect:** 13B.1 decides the count of key items; the RAM budget and the Save_Record grow only if widened.

### R39.15 (new): the Ability effect `key`
"15. THE Game_Config MAY define an Ability with the Ability_Effect_Archetype `key` (no parameters), the permanent coloured key item (for example red key, canteen, lantern). THE Engine SHALL set its Ability_ID bit when the Player collects its Item (R39.4, with the full-screen acquisition message), SHALL NOT consume it, and the bit SHALL be kept by a death, a Checkpoint respawn, a Continue and a save. THE HUD SHALL draw its icon as an Ability icon (R45.22)."

### Ability_Gate requiring a key item (R39.3, R11.11, R11.23 to R11.25)
R39.3 already names "the Ability_ID the gate requires": a key item is an Ability_ID, so an Ability_Gate that guards a Door or a Doorway MAY require a key item and no text of R11.11, R11.23 or R11.24 changes. **Proposed note added to R39.3:** "The required Ability_ID MAY be the Ability_ID of a key item; every Ability_Gate that names it opens when the bit is set and stays open." R11.25 loses its HUD message line (13A.11): see "Conflicts found". The Build_Tool reachability fixpoint (R39.13) already treats key items as Abilities.

### R10.26 (new): Room and Area `environment`
"26. THE Game_Config SHALL accept for an Area (default, in `areas.yaml`) and for a Room (override, in the Tiled_Map) the property `environment`, with a kind and the Ability_ID of the key item that protects against it: kind `drain` (fields `amount`, Health lost each time, 1 to 255, and `interval`, frames between losses, 1 to 255 frames per step of the Game_Config unit; both set per environment definition, so a desert and a mine can differ) or kind `dark` (the Room uses the dimmed palette set named by the field `dark_palette` of the environment, one more entry of `areas.yaml`, R45 palettes). WHILE the Player is in a Room with a `drain` environment and the Ability_Mask lacks the key item, THE Engine SHALL reduce the Player's Health by `amount` every `interval` frames, SHALL flash the Player and play the damage sound on each loss, and SHALL apply no loss during a Message_Screen, a Room_Transition, the title screen or the frozen state; a loss that takes Health to zero SHALL be a normal death (R51.10, lives, respawn at the Checkpoint, full Health). WHILE the Player is in a Room with a `dark` environment and the Ability_Mask lacks the key item, THE Engine SHALL use the dimmed palette set; WHILE the key item is held, THE Engine SHALL use the normal palette set; the Fade_Transition and the Area_Intro use the palette of the Room as today. IF an environment names an unknown Ability_ID, an unknown palette or a value outside its range, THEN THE Build_Tool SHALL emit a Config_Error naming the Game_Config file and the field."
No environment warning message is shown (the user's decision); how to alert the Player stays open for a later task.
**Effect:** 13A.10; Health drain tests (death by drain, no drain under a Message_Screen), palette tests, `areas.yaml` schema.

---
## 9. Weak_Point reachability (R35)

### R35.16 (new)
"16. IF the Weak_Point_Box of a Weak_Point Boss, at its position in the exposed phase, cannot be reached by the Melee_Hitbox of a forward swing of the Main_Weapon from the ground of the Boss Room or from the top of a Full_Jump without Double_Jump (the jump height is the Full_Jump height of the Physics_Report, R15.11), THEN THE Build_Tool SHALL emit a warning naming the Boss file, the Boss Room, the Weak_Point_Box offset and the Full_Jump height."
The default offset y of R35.10 (-16) and the earlier rule "a Weak_Point box is at or above the Boss's level" (catalog section 2) are replaced by this check. The Player can swing in the air (R23.42).
**Effect:** 17.4 (Weak_Point), 13B.4 (Boss design); a Build_Tool test with a reachable and an unreachable box; the whip reach comes from 13B.2.

---
## Values for 13B.2
- Whip Melee_Hitbox: width (1 to 64), height, horizontal and vertical offset, startup, active and recovery frames (R23.10 ranges); damage (1 to 255).
- Lasso Melee_Hitbox (wider than the whip), damage, and the `grapple` range (16 to 128) and pull speed (1.0 to 8.0) of the lasso in the Reference_Game (defaults 64 and 4.0 apply).
- Rapid fire: `default_rounds`, maximum rounds, fire interval, maximum simultaneous projectiles, damage, projectile speed (the recommendation of catalog-13b.md, 30 default and 60 maximum, is not confirmed).
- Armor-piercing ammo: `default_rounds`, maximum rounds, fire interval, maximum simultaneous projectiles, damage (Armor_Piercing_Level 2 is decided).
- Minimum range of a Temporary_Weapon projectile (this draft uses the 256-pixel width of the Camera_View in R23.47; confirm).
- Dynamite_Blast: Item_Ammo maximum and starting value, damage (the fuse, radius and level 1 are in R48.6).
- Slide: `duration` (this draft: 8 to 32 frames, default 16, from the user's "about 16 frames, about 40 pixels") and slide speed (about 2.5 pixels per frame).
- Environment: `amount` and `interval` per environment (the desert and the mine), the dark palette set colours.
- Key items: the list (canteen, lantern, coloured keys), their Ability_IDs, and whether 13B.1 widens the Ability_Mask to 24 or 32 bits.
- Armor_Level of each armored Enemy now that level 3 is not used (the cannon was planned at level 3).
- Health, damage, speed and drop numbers of Enemies and the Player's Health (waiting since 13B.3).
- Whether the whip needs a swing projectile (R23.36; not proposed).

## Conflicts found
- R23.1 (action utility), R23.9, R23.13, R23.16 (SELECT cycle and the HUD highlight for a grapple Special_Item), R23.18 (Config_Error list: "melee field for a ranged Weapon" stays; add the `grapple` property check).
- R39.13 and R39.14: the Grapple_Point names "the Ability_ID of the Special_Item that uses it" and the fixpoint treats it as gated by a Special_Item; it must name the lasso upgrade Item (the flag) instead. Task 10.x grapple (line 449 to 453 of tasks.md), R23.39 tests.
- R11.25 and R45.27, the glossary entry HUD_Message_Line, R47 (message line text): the HUD message line is removed by 13A.11; R11.25 says the locked Door shows `locked_door` in it (the blocked sound only remains). Carried tasks at lines 589, 603 and 729 of tasks.md (the per-gate message override) fall away.
- R51.9 (`lives_counter` HUD element) is dropped by the HUD decision, not in this part.
- R45.22 (icons per Ability, highlighted graphic per Special_Item) with the lasso Special_Item removed and key items added.
- R6.3, R6.4 (Ability count limit) with the 16-bit mask and the new `slide` and `key` Abilities; R7.4 (line 161 of 01: "at least extra airborne jumps and weapon unlock") gains `slide` and `key`.
- R23.2 and R23.8 say "ranged Weapon" for the aim; they stay true for Temporary_Weapons only.
- R23.22 versus R23.20 and R23.33 ("the Main_Weapon is never blocked for lack of ammo"): consistent, no change.
- R10.13, R10.14 versus R14.17 (Camera initialisation) and tasks 13A.1 (the Camera of R2.x: "central third" in `design/03-player-and-world.md` line 90).
- `design/04-combat-enemies-bosses.md` (aim vectors, diagonals, melee/ranged Main_Weapon), `design/05-progression-saves-presentation.md` line 34 (HUD_Message_Line), `design/03-player-and-world.md` lines 90 and 93 (Camera, Door trigger), the Player_State set of R22.2.
- Task text: 13A.2, 13A.3 (rewrite already noted), 13A.7, 13A.8, 13A.9, 13A.10, 13A.11, 13A.12; tasks at lines 196, 345 to 349, 449 to 467, 778, 985 to 995 of tasks.md (R4.8, R11.23 to R11.25, R23.39, R39.13, R48.6, R48.47).
- Catalog section 1 (an Armor_Level 3 cannon, "The default offset y of the Weak_Point" and the rule "a Weak_Point box is at or above the Boss's level" in section 2): replaced by R48.40 and R35.16 above.
- slice-rework-13a.md section 3 (short-range gun, `range_upgrade`) is already marked SUPERSEDED; R23.22 above replaces it.

---
## Applied
Applied to `.kiro/specs/nes-adventure-engine/requirements/` (`requirements.md` is an index, unchanged). Answers used: ammo projectile range at least 256 pixels ending at the Room edge or a solid Metatile (R23.47 as drafted); armored cannon at Armor_Level 2, level 3 later TBD. Cross-references written "R23.x" in the draft are written "criterion x" / "Requirement N, criterion x" in the files, in the files' style.

| Entry | File and criterion |
|---|---|
| 1 Camera | 02: R10.13, R10.14 replaced |
| 2 Aim | 04: R23.8, R23.21 replaced; 00: Aim_Direction |
| 3 Whip | 04: R23.22, R23.17 replaced; R23.42 to R23.45 new; 07: R48.14 replaced; 06: R41.1 and R41.2 (new effect `upgrade_main_weapon`, Protected_Item) |
| 4 Grapple | 04: R23.39 replaced; R23.1 loses "or the utility of criterion 39"; 06: R39.13, R39.14 (see deviations) |
| 5 Removals | 07: R48.6, R48.40, R48.47 replaced; 00: Main_Weapon, Temporary_Weapon |
| 6 Ammo | 04: R23.1 (Temporary_Weapon is ranged, rounds), R23.46, R23.47 new, R23.31 (lasso upgrade stays) |
| 7 Slide | 03: R18.12 to R18.16 new; R15.11, R17.11, R22.2, R22.4 extended; 00: Player_Hitbox |
| 8 Key items, environments | 01: R6.3 extended, R7.4 gains `slide` and `key`; 06: R39.15 new, R39.3 note; 02: R10.26 new |
| 9 Weak_Point | 05: R35.16 new |

Numbers R10.26, R18.12 to R18.16, R23.42 to R23.47, R35.16 and R39.15 were free (the previous last criteria were 25, 11, 41, 15 and 14).

Deviations:
- R39.13 and R39.14: the draft gave no text (only "must name the lasso upgrade Item (the flag)"). R39.13 now reads "no Grapple_Point whose lasso upgrade (the Item effect `upgrade_main_weapon`) is not collected guards it"; R39.14 reads "the Collected_Flag of the lasso upgrade Item that uses it". Wording is the applier's; please review.
- R48.40: added "(the armored cannon has an Armor_Level of 2)" for the answer on the cannon; no other file names the cannon.
- R22.2, R22.4, R17.11, R15.11, R7.4: the draft gave fragments; they were merged into the existing sentences as drafted.
- R48.6 uses "Requirement 18, criterion 12" for the draft's "R17.18" (R17.18 does not exist; the Slide Ability effect is R18.12).
- Not applied (no proposed text in the draft, listed under "Conflicts found"): R23.9, R23.13, R23.16, R23.18 wording, R11.25, R45.22, R6.4. The R23.46 note "could be merged into R23.28" was not acted on.
