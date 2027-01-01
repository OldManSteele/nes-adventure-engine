# Mage Game Engine Features
Part of the NES Adventure Engine requirements. Terms are defined in [00-introduction-and-glossary.md](00-introduction-and-glossary.md). Decided with the user in docs/spec-proposals/mage-game-engine-features.md (2026-12).

---

### Requirement 56: Mana and spells

**User Story:** As a game designer, I want spells that spend a shared mana pool, so that a game can have a free basic attack and limited stronger ones.

#### Acceptance Criteria

1. THE Game_Config SHALL accept an optional `mana` entry in the game file with `max` (1 to 255), `start` (0 to `max`, default `max`) and `regen_frames` (0 to 255, default 0, meaning none); WHILE no `mana` entry exists, THE Build_Tool SHALL build no mana code.
2. THE Engine SHALL keep one Mana value that is stored as one Item_Ammo entry with its maximum, SHALL restore both at CONTINUE with the other Item_Ammo values, and SHALL never write the Mana outside the range 0 to its maximum.
3. THE Game_Config SHALL accept on a Special_Item row `pool: mana` and `cost` (1 to 255); THE Build_Tool SHALL emit a Config_Error WHEN `cost` is above the highest Mana a Player can reach; WHEN that Special_Item fires, THE Engine SHALL reduce the Mana by `cost`; the Main_Weapon SHALL spend none.
4. WHEN a spell is fired with a Mana value below its `cost`, THE Engine SHALL fire no projectile, SHALL give the Ammo_Warning, and SHALL equip the Main_Weapon (as Requirement 23, criterion 13).
5. WHERE `regen_frames` is above 0, THE Engine SHALL add 1 Mana every `regen_frames` frames WHILE the Mana is below its maximum and the Player is in gameplay (not in a Room_Transition, a Message_Screen, a pause or a menu).
6. THE Engine SHALL raise the Mana maximum with a raise-maximum Item of the effect `raise_max_mana` (Requirement 39, criterion 9) and SHALL refill Mana with an Item effect `mana` (an amount, capped at the maximum).
7. THE HUD SHALL draw the Mana as a bar of the HUD element `mana_bar` (position, width, segment size, Tile; with `partial_fill: true` the fill rule of Requirement 45, criterion 3), redrawn only when the value changes, within the same HUD row budget as the Health bar.
8. AFTER CONTINUE, THE Engine SHALL equip the Main_Weapon; THE Save_Record SHALL hold no selected spell.
9. FOR ALL sequences of fires, pickups and refills, THE Mana value SHALL stay between 0 and its maximum (invariant property).

---

### Requirement 57: Levitate

**User Story:** As a game designer, I want a hover ability with a time limit, so that a player can cross gaps and still feel gravity.

#### Acceptance Criteria

1. THE Game_Config SHALL accept an Ability effect `levitate` with an optional `frames` (1 to 255, default 120), the size of the Levitate_Charge; an Ability of that effect SHALL be held in the Ability_Mask like any other.
2. WHILE the Player is airborne, holds the Ability, has spent every extra jump (Requirement 18, criterion 1), has a Levitate_Charge above 0, and makes a new jump press that stays held, THE Engine SHALL start the hover.
3. WHILE the hover runs, THE Engine SHALL hold the vertical speed at 0, SHALL apply the normal horizontal control, and SHALL drain the Levitate_Charge by 1 per frame.
4. WHEN the jump button is released, or the Levitate_Charge reaches 0, or the Player lands, is hit or enters a Room_Transition, THE Engine SHALL end the hover and resume gravity and SHALL keep the Levitate_Charge; THE hover MAY start again in the same airtime WHILE the Levitate_Charge is above 0.
5. THE hover SHALL spend no Mana.
6. WHILE no Ability has the effect `levitate`, THE Build_Tool SHALL build no hover code, and the Physics_Report SHALL print the hover duration WHEN one exists.
7. FOR ALL input sequences, THE frames of hover since the last frame on ground SHALL NOT exceed `frames`, and THE Levitate_Charge SHALL stay between 0 and `frames` (invariant properties).
8. WHILE the Player stands on ground, THE Engine SHALL refill the Levitate_Charge by 1 per frame up to `frames`; THE Engine SHALL NOT refill it in the air, on a ladder or while the hover runs.
9. A new game, a Continue and a respawn SHALL start with a full Levitate_Charge.
10. WHEN the HUD has the element `levitate_bar`, THE HUD SHALL draw the Levitate_Charge as a bar with the fill rule of Requirement 45, criterion 3 (`partial_fill`), redrawn only when the value changes.

---

### Requirement 58: Unlit rooms

**User Story:** As a game designer, I want dark rooms, so that interior and underground places look different from the rest of the world.

#### Acceptance Criteria

1. THE Game_Config SHALL accept the Environment kind `unlit` in the areas file or a Room's map property.
2. WHILE a Room is unlit, THE Engine SHALL draw every cell with the Dim_Palette (background palette 2); THE Build_Tool SHALL emit a Config_Error naming the Room WHEN the map of an unlit Room uses palette 2 or 3.
3. (Removed: Lights were dropped from the project.)
4. (Removed: Lights were dropped from the project.)
5. (Removed: Lights were dropped from the project.)
6. (Removed: Lights were dropped from the project.)
7. WHILE no Room is unlit, THE Build_Tool SHALL add no dim twin and every other ROM SHALL keep its bytes.
8. (Removed: Lights were dropped from the project.)

---

### Requirement 59: Study rooms and teleport

**User Story:** As a player, I want to save at a study and teleport to the studies I have visited, so that I can travel a large world.

#### Acceptance Criteria

1. THE Game_Config SHALL accept a placement `desk` in a Room and a list `studies` in the game file of at most 16 Rooms with a name each; THE Build_Tool SHALL emit a Config_Error naming the Room WHEN a study Room has no desk or a desk is not in a listed study, and WHEN `saves` is false while a desk exists.
2. WHEN the Player stands at a Desk and presses Up, THE Engine SHALL open the Teleport_Menu with SAVE and TELEPORT; THE Player and the Enemies SHALL wait while it shows.
3. WHEN SAVE is chosen, THE Engine SHALL set the Saved flag of that Study, refill Health and Mana, set the Respawn_Location to the Desk, and write a Save_Record (Requirement 52, criterion 5).
4. THE Teleport_Menu SHALL list under TELEPORT the Studies whose Saved flag is set, in the order of `studies`; WHEN one is chosen, THE Engine SHALL move the Player to that Study's Desk by a Fade_Transition that shows the Area_Intro of the destination Area when the Area changes, and no Area_Intro otherwise. (Amended by the user in task 29.3, 2026-12: was "with no Area_Intro".)
5. A Desk SHALL be the only place that writes a Save_Record in a game that sets its Save_Points through Desks alone (a game may still set the other Save_Points of Requirement 52, criterion 12).
6. FOR ALL sequences of Desk uses, a Study SHALL appear in the TELEPORT list exactly when its Saved flag is set, and the Saved flags SHALL equal their values after a Save_Record is written and read (round trip, as Requirement 52, criterion 9).

### Requirement 60: Freezing
**User Story:** As a game designer, I want a spell that freezes some Enemies into still blocks the Player can stand on, so that freezing opens new paths.
Approved by the user until play-testing (2026-12; docs/spec-proposals/mage-spell-2-freeze.md).
#### Acceptance Criteria
1. THE Game_Config SHALL accept on a ranged Weapon the optional boolean `freezes` (default false), and on an Enemy definition the optional entry `freeze` with `seconds` (1 to 60, default 10); an Enemy without a `freeze` entry SHALL not be freezable.
2. WHEN a projectile of a Weapon whose `freezes` is true hits a freezable Enemy that is active or frozen, THE Engine SHALL deal it no damage, SHALL destroy the projectile, and SHALL set the Enemy frozen for `seconds` times 60 frames (restarting the time of an Enemy already frozen).
3. WHILE an Enemy is frozen, THE Engine SHALL run no Archetype update, no gravity and no movement for it, SHALL apply no contact damage, and SHALL draw it with the sprite palette `frozen_palette` of the Enemy's `freeze` entry (0 to 3, default the Enemy's own).
4. WHILE an Enemy is frozen, THE Engine SHALL treat its hitbox as solid on every side for the Player's collision, in the same way as a solid Metatile (Requirement 17), so that the Player stands on it, is stopped by its sides and bumps his head under it; the Player's walk off its edge SHALL start a fall as from a Metatile edge.
5. WHEN the frozen time of an Enemy ends, THE Engine SHALL set the Enemy active again with its Behavior_State unchanged.
6. A projectile of a Weapon whose `freezes` is true SHALL deal its damage as usual to an Enemy without a `freeze` entry.
7. IF `freezes` is set on a melee Weapon, or `seconds` or `frozen_palette` lies outside its range, THEN THE Build_Tool SHALL emit a Config_Error naming the Game_Config file, the field path and the permitted range.
8. WHERE no Weapon has `freezes` true and no Enemy has a `freeze` entry, THE Build_Tool SHALL build the ROM without the freeze code (`-D FREEZE` off), so that every other ROM keeps its bytes.
### Requirement 61: The Fireball Archetype
**User Story:** As a game designer, I want fireballs that shoot up out of lava and drop back, so that lava pits are a hazard that a freezing spell can turn into a path.
Approved by the user until play-testing (2026-12; docs/spec-proposals/mage-spell-2-freeze.md).
#### Acceptance Criteria
1. THE Fireball archetype SHALL have the Movement_Class flying (it ignores every Metatile) and the parameters rise height (8 to 240 pixels, default 64), wait (1 to 30 seconds, default 3) and its own gravity (1 to 16 in 1/16 px/frame squared, default 4), since a flying Enemy has no gravity of the physics file (Requirement 24, criterion 6).
2. A Fireball Enemy SHALL start hidden at its Enemy_Placement (the lava surface) and SHALL wait the wait time; it SHALL then rise from an initial velocity that the Build_Tool computes from the rise height and that gravity (as for the Hopper, Requirement 25, criterion 36), slow to an apex of the rise height within 1 pixel, fall back to its Enemy_Placement y, and wait again.
3. WHILE a Fireball Enemy waits, THE Engine SHALL not draw it and SHALL apply no contact damage and no hit to it.
4. A Fireball Enemy SHALL take no damage from any Weapon (it can be frozen, not destroyed).

### Requirement 62: Splash damage and the Player
**User Story:** As a game designer, I want an explosion that hurts the player's own character and does less damage than a direct hit, so that a spell like the fireball has a risk at close range.
Approved by the user 2026-12 (docs/spec-proposals/mage-spell-3-fireball.md).

#### Acceptance Criteria
1. THE Game_Config SHALL accept on a projectile `detonation` the optional integer `splash_damage` (1 to 255; default the Weapon's damage) and the optional boolean `hurts_player` (default false).
2. WHEN a detonating projectile of a Weapon with `splash_damage` explodes, THE Engine SHALL deal the Weapon's damage to the Enemy or Boss it hit, if any, and `splash_damage` to every other target in the radius.
3. WHERE `hurts_player` is true and the Player_Hitbox overlaps the radius, THE Engine SHALL deal `splash_damage` to the Player through the same path as contact damage.
4. WHERE neither entry is set, THE Engine SHALL behave as Requirement 23, criterion 6; a `-D SPLASH` switch SHALL guard the code so that every ROM without them keeps its bytes.

### Requirement 63: Weak walls
**User Story:** As a game designer, I want cracked walls that one spell destroys, so that the player finds new areas by trying that spell on suspicious walls.
Approved by the user 2026-12 (docs/spec-proposals/mage-spell-3-fireball.md).

#### Acceptance Criteria
1. THE Game_Config SHALL accept on a Metatile the optional `weak` entry with `broken_to` (a Metatile name) and `by` (the name of a Weapon whose explosion breaks it).
2. WHEN a detonation of the Weapon named in `by` has a radius that overlaps a weak Metatile of the current Room, THE Engine SHALL replace it with `broken_to`, update the Nametable, and set its Saved_Flag.
3. WHILE a weak wall's Saved_Flag is set, THE Engine SHALL load the Room with `broken_to` in its place.
4. THE Save_Record SHALL hold the Saved_Flag of every weak wall, and a Continue SHALL restore them, if the Save_Record size makes it cost effective (part C measures it first and reports to the user).
5. IF `broken_to` or `by` names something that does not exist, or a Room has more weak walls than the flag bits allow, THEN THE Build_Tool SHALL emit a Config_Error naming the file, the field path and the limit.
6. WHERE no Metatile has `weak`, THE Build_Tool SHALL build the ROM without the weak wall code (`-D WEAK` off).

### Requirement 64: Stun spells
**User Story:** As a game designer, I want a spell that stuns every enemy around the mage, so that the player can use it to cross a room or to fight with a safe moment.
Approved by the user 2026-12 (docs/spec-proposals/mage-spell-4-lightning.md; the user's order: "I asked for stun and stun is what I will get"). As built, the spell is a ranged Weapon with a `burst` projectile and the field `stuns`, not a new Weapon kind (the proposal's `area` kind); the behavior is the proposal's.
#### Acceptance Criteria
1. THE Game_Config SHALL accept on a ranged Weapon the optional integer `stuns` (1 to 255 frames) and the optional boolean `stuns_bosses` (default false; only with `stuns`), and SHALL accept a damage of 0 for a Weapon with `stuns` (every other Weapon: 1 to 255).
2. THE Game_Config SHALL accept the projectile motion `burst`, which requires a `detonation`; WHEN a Weapon whose projectile has the motion `burst` is fired, THE Engine SHALL create the projectile at the center of the Player_Hitbox (not at its front edge) whichever way the Player faces, and the projectile SHALL not move. With `fuse: 1` it detonates in the frame it is created, in the square of the detonation radius (Requirement 23, criterion 26), so the Player is at the center of the area.
3. WHEN a projectile of a Weapon with `stuns` hits an Enemy, or detonates on it, and the Enemy is active or stunned, is not frozen, is not invulnerable and has a Hit_Reaction other than none, THE Engine SHALL set the Enemy stunned for exactly `stuns` frames, counted as for a Hit_Reaction (Requirement 26, criterion 5), restarting the time of an Enemy that is stunned already. WHILE an Enemy is stunned by such a Weapon, THE Engine SHALL hold it in place: no Archetype update and no Knockback motion, whatever its Hit_Reaction (gravity, collision, contact damage and drawing go on, Requirement 26, criterion 6). A knocked_back Enemy, a spawning or dying Enemy, a frozen Enemy and an invulnerable Enemy (the Invulnerable_Flag, such as the Fireball of Requirement 61) SHALL not be stunned. (Amended 2026-12 at the user's report from play-testing: "stun means they freeze in place", and the strike must not affect the lava fireball.)
4. WHEN such a projectile hits or detonates on a Boss, THE Engine SHALL stun the active Boss for `stuns` frames only when `stuns_bosses` is true; otherwise the Boss SHALL be neither stunned nor damaged by a Weapon whose damage is 0.
5. WHERE the damage of the Weapon is above 0, THE Engine SHALL also deal it by the armor rules of Requirement 26; WHERE it is 0, THE Engine SHALL deal none and SHALL play no deflect sound. The stun SHALL not depend on the armor test.
6. THE Engine SHALL not damage or stun the Player with a Weapon with `stuns` (the detonation of Requirement 62 applies only when the projectile sets `hurts_player`).
7. WHERE no Weapon has `stuns`, THE Build_Tool SHALL build the ROM without the stun code (`-D STUN` off), so that every other ROM keeps its bytes.

### Requirement 65: Moving platforms
**User Story:** As a game designer, I want platforms that float up and down or left and right, stop for a moment at each end and come back, with a speed and a stop time I choose, so that the player can ride them over pits and up to ledges.
Approved by the user 2026-12 ("any questions, go with your recommendations"; docs/spec-proposals/moving-platforms.md).
#### Acceptance Criteria
1. THE Game_Config SHALL accept an Enemy of the Enemy_Archetype Platform (Movement_Class flying only, no Enemy_Weapon) with the parameters `direction` (right, left, down or up; default right), `distance` (8 to 240 pixels; default 64) and `pause` (0 to 255 frames; default 30), and SHALL use the Enemy's `speed` (1/16 pixel per frame) as the speed of the Platform.
2. A Platform SHALL start at its Enemy_Placement, move `distance` pixels in `direction` at its speed, ending exactly at the distance (the last step is cut short), stop for `pause` frames, move back the same distance to its placement, stop for `pause` frames again, and repeat; a `pause` of 0 SHALL skip the stops.
3. FOR ALL Platforms, the position SHALL stay between the placement and the placement plus the distance, and SHALL change by at most the speed rounded up to a whole pixel in one frame (invariant property).
4. WHILE the Player is GROUNDED with the pixel row under the Player_Hitbox on the top row of a Platform's hitbox and the two overlap on x, THE Engine SHALL move the Player by the same whole pixels as the Platform in that frame: on y always, on x unless the column the Player_Hitbox would move into is a solid Metatile at its top, middle or bottom row.
5. THE Engine SHALL treat a Platform as solid from above only, as a `platform` Metatile (Requirement 17, criterion 12): a falling Player lands on its top, including a top that rose by up to 5 pixels since the last Physics_Step, and a Player moving up or sideways passes through it.
6. A Platform SHALL take no damage and no Hit_Reaction (the Invulnerable_Flag is set and a hitting projectile is destroyed), SHALL not be frozen or stunned, and SHALL deal no contact damage; THE Build_Tool SHALL emit a Config_Error naming the file and the field WHEN a Platform sets a contact damage above 0 or a speed of 0.
7. THE Build_Tool SHALL emit a Config_Error naming the Tiled_Map file and the placement WHEN the rectangle that a Platform's hitbox sweeps over its path leaves the Room or covers a solid Metatile.
8. WHERE no Enemy uses the Platform Archetype, THE Build_Tool SHALL build the ROM without the Platform code (`-D PLATFORM` off), so that every other ROM keeps its bytes.

