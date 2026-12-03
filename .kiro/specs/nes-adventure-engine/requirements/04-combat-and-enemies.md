# Combat, Enemies, Spawning, and Sprite Budget

Part of the NES Adventure Engine requirements. Terms are defined in [00-introduction-and-glossary.md](00-introduction-and-glossary.md).

### Requirement 23: Combat System

**User Story:** As a game designer, I want to define ranged and melee weapons, their damage, Ammo cost, and armor piercing in config, so that combat and weapon progression can be tuned per game.

#### Acceptance Criteria

1. THE Game_Config SHALL define each Weapon with a Weapon_Kind (ranged or melee), a damage value (required, 1 to 255), an Ammo cost (0 to 255, default 0), an Armor_Piercing_Level (0 to 3, default 0), and an optional Ability_ID requirement; a ranged Weapon SHALL also define a projectile reference (the name of a projectile definition of criterion 24), a maximum number of simultaneous projectiles, and a fire interval (1 to 255 frames, default 15), and a melee Weapon SHALL also define the Melee_Hitbox parameters of criterion 10.
2. WHEN the attack button is pressed and the Ammo check of criterion 13 passes, THE Player SHALL use the equipped Weapon: a ranged Weapon fires its projectile in the Aim_Direction of criterion 8, and a melee Weapon starts a Swing in the direction the Player is facing.
3. WHILE the number of active projectiles of a ranged Weapon equals that Weapon's configured maximum simultaneous projectiles, WHILE fewer frames than the fire interval have elapsed since the previous shot of that ranged Weapon, or WHILE a Swing of a melee Weapon is in progress, THE Engine SHALL ignore attack button presses for that Weapon and SHALL spend no Ammo.
4. WHEN a Player projectile collides with an Enemy, THE Engine SHALL apply the Weapon's damage value to the Enemy as specified in Requirement 26 (armor rules) and SHALL destroy the projectile.
5. WHEN a projectile collides with a solid Metatile, THE Engine SHALL destroy the projectile.
6. WHERE a weapon uses a timed-detonation Projectile_Archetype, THE Engine SHALL detonate the projectile after the configured fuse time and apply area damage within the configured radius in Metatiles.
7. THE Engine SHALL provide no Weapon, Projectile_Archetype, or Ability_Effect_Archetype whose effect is to stun an Enemy; stun weapons are outside the scope of this version, and Stun remains only a Hit_Reaction of Requirement 26.
8. WHEN the attack button is pressed with a ranged Weapon equipped, THE Engine SHALL choose the Aim_Direction from the directional input held on that frame: up and left or right held, up-forward toward the held horizontal side; up alone held, up; down and left or right held, down-forward toward the held horizontal side; left or right alone, or no direction, or down alone, forward in the facing direction (the facing direction first updated to the held horizontal side). THE Engine SHALL provide no Aim_Direction straight down.
9. WHEN a Weapon defines an Ability_ID requirement and the Ability_Mask lacks that Ability_ID, THE Engine SHALL prevent the Player from equipping the weapon.
10. THE Game_Config SHALL define for each melee Weapon a Melee_Hitbox width (1 to 64 pixels), height (1 to 64 pixels), horizontal offset and vertical offset from the Player's position in the facing direction, startup frames (0 to 60, default 2), active frames (1 to 60, default 6), recovery frames (0 to 60, default 8), and an optional swing sprite reference.
11. WHEN a Swing starts, THE Engine SHALL apply no damage during the startup frames, SHALL activate the Melee_Hitbox on the Player's current position and facing direction on each of the active frames, and SHALL permit no new Swing and no new projectile until the recovery frames end; THE Engine SHALL hold the Swing in progress as the attacking qualifier of the Player_State_Flags.
12. WHEN the Melee_Hitbox overlaps an Enemy or a Boss during the active frames and the Enemy or Boss has not been hit by the current Swing, THE Engine SHALL apply the Weapon's damage value as specified in Requirement 26 (armor rules) and Requirement 32, criterion 8, with the center of the Melee_Hitbox as the Hit_Source, and SHALL hit each Enemy or Boss at most once per Swing; the Melee_Hitbox SHALL not be destroyed by a hit, SHALL not damage solid Metatiles, and SHALL not destroy projectiles.
13. WHEN the attack button is pressed and the Player's Ammo is below the equipped Weapon's Ammo cost, THE Engine SHALL fire no projectile and start no Swing, SHALL leave the Player's Ammo unchanged, SHALL give the Ammo_Warning, and SHALL give the Ammo_Warning again on each further press.
14. WHEN the Engine gives the Ammo_Warning, THE Engine SHALL play the sound effect that the Game_Config audio file assigns to the insufficient-Ammo event, and WHERE the HUD defines an Ammo counter element, THE HUD SHALL flash the Ammo counter as specified in Requirement 45, criterion 15.
15. WHEN a ranged Weapon fires or a melee Weapon starts a Swing, THE Engine SHALL reduce the Player's Ammo by the Weapon's Ammo cost on the frame the projectile is created or the Swing starts, and SHALL reduce the Ammo by 0 WHEN the Ammo cost is 0.
16. WHEN the Select button is pressed, THE Engine SHALL equip the next Weapon, in the order of the Game_Config weapon file, whose Ability_ID requirement the Ability_Mask satisfies, SHALL wrap from the last Weapon to the first, and SHALL ignore the button WHILE a Swing is in progress (assumption stated for review).
17. WHILE the Player is in the Crawl_State, THE Engine SHALL fire a ranged Weapon only in the forward Aim_Direction and SHALL ignore attack presses WHEN a melee Weapon is equipped; WHILE the Player is climbing, THE Engine SHALL ignore attack presses (assumption stated for review).
18. IF a Weapon omits a required field, supplies a melee field for a ranged Weapon or a projectile field for a melee Weapon, lies outside a range of criteria 1 and 10, names an unknown Ability_ID or projectile reference, or IF the Starting_State equips a Weapon that does not exist or whose Ability_ID requirement the Starting_State Abilities do not satisfy, THEN THE Build_Tool SHALL emit a Config_Error naming the Game_Config file and the field path.
19. FOR ALL Swings, each Enemy or Boss SHALL lose Health at most once (invariant property).
20. FOR ALL attack presses with Ammo below the Weapon's Ammo cost, the Player's Ammo, the projectile count, and the Swing state SHALL equal their values before the press (invariant property).
21. FOR ALL Aim_Directions and all ranged Weapons, the initial projectile velocity SHALL never have a downward vertical component together with a zero horizontal component (invariant property).
22. THE Player SHALL start with a pistol equipped, as set by the Starting_State, and the pistol SHALL require no Ability, SHALL have an Ammo cost of 0 so that it never consumes Ammo, and SHALL have a slow fire interval compared with the Game_Project's other ranged Weapons.
23. FOR ALL ranged Weapons, the number of frames between two consecutive shots SHALL be at least the Weapon's fire interval (invariant property).
24. THE Game_Config SHALL define every projectile in the file `projectiles.yaml` as a projectile definition with a unique name, a Projectile_Archetype (straight, timed_detonation, or the name of a Custom Projectile_Archetype registered through a hook), a speed (1 to 127 in 1/16 px/frame, default 32), a sprite reference (required), and a lifetime in frames (1 to 255, default 120); a timed_detonation projectile SHALL also define a fuse time (1 to 255 frames, default 60) and a radius (1 to 4 Metatiles, default 2) and SHALL arc under its own gravity (0 to 16 in 1/16 px/frame squared, default 4, which is 0.25) with the downward velocity limited to 7.9375 pixels per frame, independent of the Gravity of the physics file; THE Build_Tool SHALL precompute the horizontal and vertical velocity of each Aim_Direction so that the speed along the direction equals the configured speed within 1/16 pixel per frame, and SHALL emit a Config_Error naming `projectiles.yaml`, the projectile definition, and the field IF a value lies outside its range or a sprite reference or Projectile_Archetype is unknown (assumption stated for review).
25. THE Engine SHALL use the hitbox of a projectile's Sprite_Definition (Requirement 3, criterion 15) for every projectile collision: with an Enemy or a Boss (criterion 4), with a solid Metatile (criterion 5, when any part of the hitbox overlaps a solid Metatile), and with the Player (Requirement 19, criterion 1, and Requirement 24, criterion 13), SHALL destroy a projectile whose lifetime in frames has elapsed, and SHALL take the center of the hitbox as the center of the projectile for every Hit_Source.
26. WHEN a timed_detonation projectile detonates, THE Engine SHALL apply the Weapon's area damage to every Enemy, Miniboss, and Boss whose hitbox overlaps the square, centered on the center of the projectile, whose side is twice the radius in Metatiles, each with its own armor test as specified in Requirement 26, criterion 23.

---

### Requirement 24: Shared Enemy Parameters

**User Story:** As a game designer, I want every Enemy to carry the same documented base parameters, so that I can create varied Enemies for any game from configuration alone.

Speeds in this requirement are stated in sixteenths of a pixel per frame (written "1/16 px/frame").

#### Acceptance Criteria

1. THE Game_Config SHALL define each Enemy with a unique name, an Enemy_Archetype, the Shared_Enemy_Parameters of this requirement, and the archetype parameters of the selected Enemy_Archetype (such as detection range and range of attack).
2. THE Game_Config SHALL define for every Enemy the Shared_Enemy_Parameters: Health (required, 1 to 255), contact damage (required, 0 to 255), speed (optional, 0 to 64 in 1/16 px/frame, default 16), sprite reference (required), drop settings (an optional Item reference and a drop probability of 0 to 100 percent, default 0), Movement_Class (optional, grounded or flying, default per Enemy_Archetype), Solid_Collision_Flag (optional, default true for grounded and false for flying), and the Hit_Reaction settings of Requirement 26.
3. WHERE an Enemy_Archetype lists speed among its parameters, THE Enemy_Archetype SHALL use the Shared_Enemy_Parameters speed field as that parameter, so that the Enemy definition holds one speed value.
4. WHEN the Game_Config expresses an Enemy speed in units of 1/16 pixel per frame, THE Build_Tool SHALL convert the speed into the exactly equal Fixed_Point_8_8 value, which is the speed multiplied by 16 in units of 1/256 pixel per frame.
5. WHILE an Enemy has the Movement_Class grounded, THE Engine SHALL apply the Enemy's gravity to the Enemy and limit the Enemy's fall velocity to the Enemy's terminal fall velocity, which are the Gravity and the terminal fall velocity of the Game_Config physics file unless the Enemy overrides them as specified in criterion 21.
6. WHILE an Enemy has the Movement_Class flying, THE Engine SHALL apply no gravity to the Enemy.
7. WHILE an Enemy's Solid_Collision_Flag is true, THE Collision_System SHALL stop the Enemy at solid Metatiles and SHALL leave the Enemy's bounding box outside every solid Metatile.
8. IF an Enemy definition selects the Movement_Class flying for the Patrol, Hopper, or Charger archetype, or the Movement_Class grounded for the Sine_Flyer or Chaser archetype, THEN THE Build_Tool SHALL emit a Config_Error naming the Enemy file, the Movement_Class field, and the permitted value.
9. WHEN an Enemy definition references an Enemy_Archetype, THE Build_Tool SHALL verify that the definition supplies every required Shared_Enemy_Parameter and every required archetype parameter, SHALL apply the documented default to each omitted optional parameter, and SHALL emit a Config_Error naming the Enemy file and the field path for each missing or out-of-range value, as specified in Requirement 7, criteria 7 and 8.
10. IF an Enemy definition supplies a parameter that the selected Enemy_Archetype does not declare, THEN THE Build_Tool SHALL emit a Config_Error naming the Enemy file, the field path, and the Enemy_Archetype.
11. THE Game_Config SHALL define for every Enemy the optional Shared_Enemy_Parameters armor level (Armor_Level, 0 to 3, default 0) and weapon (the Enemy_Weapon, default none).
12. THE Game_Config SHALL accept for each Enemy exactly zero or one Enemy_Weapon, written as a single mapping with a Weapon_Kind of melee or ranged, and IF an Enemy definition lists more than one Enemy_Weapon, THEN THE Build_Tool SHALL emit a Config_Error naming the Enemy file and the field path.
13. THE Game_Config SHALL define a ranged Enemy_Weapon with a projectile reference (required, naming a projectile definition of Requirement 23, criterion 24) and a damage value (required, 1 to 255) that the Engine applies to the Player WHEN the projectile hits the Player.
14. THE Game_Config SHALL define a melee Enemy_Weapon with a damage value (required, 1 to 255), a Melee_Hitbox width (1 to 64 pixels), height (1 to 64 pixels), horizontal offset and vertical offset from the Enemy's position in the Enemy's facing direction, a reach (0 to 32 pixels, default 8), startup frames (5 to 60, default 20), active frames (1 to 30, default 6), and recovery frames (5 to 120, default 30).
15. THE Shooter and Turret archetypes SHALL require an Enemy_Weapon of Weapon_Kind ranged, the other Built_In_Enemy_Archetypes SHALL accept no Enemy_Weapon or a melee Enemy_Weapon, and Custom_Enemy_Archetypes SHALL accept no Enemy_Weapon, a melee Enemy_Weapon, or a ranged Enemy_Weapon; IF an Enemy definition violates this rule, THEN THE Build_Tool SHALL emit a Config_Error naming the Enemy file, the Enemy_Archetype, and the weapon field.
16. WHILE an Enemy with a melee Enemy_Weapon has the Lifecycle_State active, is not in an attack, and its previous attack has ended, WHEN the Player_Hitbox overlaps the area that extends from the Enemy's bounding box in the Enemy's facing direction by the reach and that has the vertical extent of the Enemy's bounding box, THE Engine SHALL start a melee attack of startup, active, and recovery phases.
17. WHILE a melee attack of an Enemy is in progress, THE Engine SHALL call no Archetype update function, SHALL keep the Behavior_State unchanged, SHALL keep the Enemy's facing direction fixed, SHALL stop its horizontal motion, and SHALL continue to apply gravity, Collision_System resolution, contact damage, and sprite drawing as specified in Requirement 26, criterion 6.
18. WHEN the Melee_Hitbox of an Enemy overlaps the Player_Hitbox during the active frames and the Player's invincibility frames are not active, THE Engine SHALL reduce the Player's Health by the Enemy_Weapon's damage value once per attack, with the center of the Melee_Hitbox as the damage source of Requirement 19, criterion 1.
19. WHEN an Enemy in the startup or active phase of a melee attack takes damage that leaves its Health above zero and its Hit_Reaction is other than none, THE Engine SHALL end the attack, SHALL apply the Hit_Reaction, and SHALL start the recovery frames of the Enemy_Weapon after the Hit_Reaction ends.
20. FOR ALL melee attacks of Enemies, the Player SHALL lose Health through the Melee_Hitbox at most once per attack, and no damage SHALL occur before the startup frames end (invariant property).
21. THE Game_Config SHALL accept for every Enemy of the Movement_Class grounded the optional parameters gravity (0.0625 to 1.0 pixel per frame squared, default the Gravity of the physics file) and terminal fall velocity (1.0 to 16.0 pixels per frame, default the terminal fall velocity of the physics file), each a decimal that is an exact multiple of 1/256, and THE Build_Tool SHALL convert each to Fixed_Point_8_8; IF a value lies outside its range, is not an exact multiple of 1/256, or is supplied for an Enemy of the Movement_Class flying, THEN THE Build_Tool SHALL emit a Config_Error naming the Enemy file, the field, and the supported range, the two nearest representable values, or the Movement_Class.
22. THE Engine SHALL apply no water physics, no breath, and no ladder behavior to an Enemy, so that water and ladder Metatiles are passable to an Enemy that has the Solid_Collision_Flag true and have no effect on it (assumption stated for review).

---

### Requirement 25: Built-In Enemy_Archetypes

**User Story:** As a game designer, I want eight built-in Enemy_Archetypes with documented parameters and testable behavior, so that I can build varied Enemies from configuration alone.

In this requirement, speeds are stated in sixteenths of a pixel per frame ("1/16 px/frame"), distances in pixels unless stated as Tiles (8 pixels) or Metatiles (16 pixels), and times in frames. "Same vertical level" means that the vertical extent of the Player's bounding box overlaps the vertical extent of the Enemy's bounding box.

#### Acceptance Criteria

1. THE Patrol archetype SHALL have the default Movement_Class grounded and the parameter speed.
2. WHILE a Patrol Enemy is active and not suspended by a Hit_Reaction, THE Patrol Enemy SHALL walk horizontally at its speed, starting toward the left on spawn.
3. WHEN a Patrol Enemy's next horizontal step would place its leading edge over a Metatile that provides no support (neither solid nor platform) or into a solid Metatile, THE Patrol Enemy SHALL reverse its direction without moving into that step.
4. FOR ALL Patrol Enemies and all frames of normal Patrol movement, THE Patrol Enemy's bounding box SHALL rest on a supporting Metatile and SHALL not overlap a solid Metatile (invariant property).
5. THE Shooter archetype SHALL have the default Movement_Class grounded and the parameters range (1 to 32 Tiles, default 8), fire interval (15 to 255 frames, default 60), an Enemy_Weapon of Weapon_Kind ranged (required, Requirement 24, criterion 13), and patrol (optional boolean, default false).
6. WHILE a Shooter Enemy has the parameter patrol set to false, THE Shooter Enemy SHALL stand in place and face the Player.
7. WHILE a Shooter Enemy has the parameter patrol set to true, THE Shooter Enemy SHALL move as a Patrol Enemy at its speed.
8. WHEN the Player lies horizontally within the Shooter Enemy's range and at the same vertical level and at least fire interval frames have elapsed since the Shooter Enemy's previous shot or spawn, THE Shooter Enemy SHALL fire the projectile of its ranged Enemy_Weapon toward the Player's horizontal side as specified in Requirement 27, criterion 1.
9. FOR ALL Shooter Enemies, the number of frames between two consecutive shots SHALL be at least the fire interval (invariant property).
10. THE Sine_Flyer archetype SHALL have the default Movement_Class flying and the parameters amplitude (1 to 64 pixels, default 16), period (16 to 255 frames, default 64), and speed.
11. WHILE a Sine_Flyer Enemy is active and not suspended by a Hit_Reaction, THE Sine_Flyer Enemy SHALL move horizontally at its speed toward the Player's horizontal position as recorded on the previous frame (the last known horizontal position), hold its horizontal position upon reaching that position, and vary its vertical offset from its spawn height as the amplitude multiplied by the sine of 2π times the frames since spawn divided by the period, within a tolerance of 1 pixel.
12. FOR ALL Sine_Flyer Enemies, the absolute vertical offset from the spawn height SHALL be at most the amplitude plus 1 pixel, and the vertical offset SHALL repeat after each period frames of uninterrupted movement (invariant property).
13. THE Hopper archetype SHALL have the default Movement_Class grounded and the parameters jump height (8 to 96 pixels, default 32), interval (15 to 255 frames, default 60), horizontal speed (0 to 64 in 1/16 px/frame, default 16), and toward-player flag (boolean, default false).
14. WHILE a Hopper Enemy stands on a supporting Metatile, THE Hopper Enemy SHALL wait for the interval plus a jitter of 0 to one quarter of the interval (rounded down) in frames, with the jitter drawn from Enemy_Random, and SHALL then jump.
15. WHEN a Hopper Enemy jumps, THE Hopper Enemy SHALL rise to an apex of the jump height, within a tolerance of 1 pixel when no solid Metatile obstructs the jump, and SHALL move horizontally at its horizontal speed in an arc until the Hopper Enemy lands on a supporting Metatile.
16. WHERE a Hopper Enemy has the toward-player flag set to true, THE Hopper Enemy SHALL jump toward the Player's horizontal side at jump start; WHERE the flag is false, THE Hopper Enemy SHALL choose the horizontal direction of each jump from Enemy_Random.
17. WHEN a solid Metatile blocks the horizontal motion of a jumping Hopper Enemy, THE Hopper Enemy SHALL set its horizontal motion to zero for the remainder of the jump.
18. THE Charger archetype SHALL have the default Movement_Class grounded and the parameters detection range (1 to 32 Tiles, default 8), charge speed (16 to 96 in 1/16 px/frame, default 48), and recovery frames (1 to 255, default 45).
19. WHILE a Charger Enemy is in its idle state, THE Charger Enemy SHALL remain stationary and face the Player.
20. WHEN the Player lies horizontally within the Charger Enemy's detection range and at the same vertical level while the Charger Enemy is idle, THE Charger Enemy SHALL start a charge in the direction of the Player's horizontal side at that frame.
21. WHILE a Charger Enemy charges, THE Charger Enemy SHALL move in a straight horizontal line at its charge speed in the direction fixed at the charge start.
22. WHEN a charging Charger Enemy reaches a solid Metatile, a platform edge with no supporting Metatile ahead, or the Room bound, THE Charger Enemy SHALL end the charge and remain stationary for the recovery frames.
23. WHEN the recovery frames of a Charger Enemy elapse, THE Charger Enemy SHALL return to its idle state.
24. FOR ALL Charger Enemies, the horizontal direction of motion SHALL remain unchanged from the first frame to the last frame of each charge, regardless of the Player's position (invariant property).
25. THE Dropper archetype SHALL have the default Movement_Class flying and the parameters trigger width (8 to 128 pixels, default 32) and fall speed (8 to 96 in 1/16 px/frame, default 32).
26. WHILE a Dropper Enemy is hanging, THE Dropper Enemy SHALL remain at its spawn position.
27. WHEN the horizontal extent of the Player's bounding box overlaps the trigger width centered on the Dropper Enemy and the Player lies below the Dropper Enemy, THE Dropper Enemy SHALL fall vertically at its fall speed.
28. WHEN a falling Dropper Enemy reaches a solid Metatile, THE Dropper Enemy SHALL stop falling, rise at half of its fall speed (minimum 1/16 px/frame) to its spawn position, and return to the hanging state (assumption stated for review).
29. THE Turret archetype SHALL have the default Movement_Class grounded, the default Hit_Reaction none, and the parameters interval (15 to 255 frames, default 90), aim mode (aimed or fixed, default aimed), fixed direction (one of left, right, up, down, up-left, up-right, down-left, down-right, default left, used only when the aim mode is fixed), and an Enemy_Weapon of Weapon_Kind ranged (required, Requirement 24, criterion 13).
30. WHILE a Turret Enemy is active, THE Turret Enemy SHALL remain at its spawn position.
31. WHEN interval frames have elapsed since the Turret Enemy's spawn or previous shot, THE Turret Enemy SHALL fire the projectile of its ranged Enemy_Weapon as specified in Requirement 27, criterion 1, in the fixed direction when the aim mode is fixed, and in the direction nearest to the line toward the Player's center among the eight directions when the aim mode is aimed.
32. THE Chaser archetype SHALL have the default Movement_Class flying and the parameters speed and turn rate (1 to 16 steps per frame of a 64-step full circle, default 2).
33. WHILE a Chaser Enemy is active and not suspended by a Hit_Reaction, THE Chaser Enemy SHALL, on every frame, rotate its heading toward the bearing to the Player's center by the shorter rotation direction and by at most the turn rate, and SHALL then move along its heading at its speed with no sinusoidal offset.
34. FOR ALL Chaser Enemies and all frames, the heading change from one frame to the next SHALL be at most the turn rate (invariant property).
35. THE Engine documentation SHALL list, for each Built_In_Enemy_Archetype, the observable behavior of criteria 1 to 34, the default Movement_Class, the default Hit_Reaction, and each parameter's type, range, and default.
36. THE Build_Tool SHALL compute the initial jump velocity of each Hopper Enemy from its jump height and the Enemy's gravity by simulating the Enemy's per-frame vertical step (add gravity, then move), SHALL choose the smallest Fixed_Point_8_8 velocity whose simulated apex is at least the jump height, and IF that velocity exceeds 16 pixels per frame or the simulated apex exceeds the jump height by more than 1 pixel, THEN THE Build_Tool SHALL emit a Config_Error naming the Enemy file, the jump height field, the Enemy's gravity, and the simulated apex.

---

### Requirement 26: Enemy Hit Reactions

**User Story:** As a game designer, I want each Enemy to react to hits with knockback, stun, both, or neither, and to optionally ignore damage, so that I can tune combat feel and create armored Enemies.

#### Acceptance Criteria

1. THE Game_Config SHALL define for every Enemy a Hit_Reaction of none, knockback, stun, or both (knockback and stun), with the default knockback, except that the default for the Turret archetype SHALL be none.
2. THE Game_Config SHALL define for every Enemy a knockback distance (0 to 64 pixels, default 8), a knockback speed (1 to 64 in 1/16 px/frame, default 32), a stun duration (1 to 255 frames, default 30), an Invulnerable_Flag (boolean, default false), and an optional deflect sound reference.
3. WHEN an Enemy with a Hit_Reaction of knockback or both takes damage and survives, THE Engine SHALL move the Enemy horizontally away from the center of the Hit_Source by the knockback distance at the knockback speed, and SHALL move the Enemy to the right when the centers have equal horizontal positions and the Enemy faces left, and to the left otherwise.
4. WHILE an Enemy is in knockback and its Solid_Collision_Flag is true, THE Collision_System SHALL stop the knockback motion at the boundary of a solid Metatile, so that the Enemy's bounding box never overlaps the solid Metatile.
5. WHEN an Enemy with a Hit_Reaction of stun or both takes damage and survives, THE Engine SHALL suspend the Enemy's Enemy_Archetype update for exactly the stun duration in frames, counted from the frame after the hit.
6. WHILE an Enemy's Enemy_Archetype update is suspended by Stun or Knockback, THE Engine SHALL continue to apply gravity, Collision_System resolution, contact damage to the Player, and sprite drawing to the Enemy.
7. WHEN an Enemy with a Hit_Reaction of knockback takes damage and survives, THE Engine SHALL suspend the Enemy's Enemy_Archetype update from the hit frame until the knockback motion ends.
8. WHEN an Enemy with a Hit_Reaction of both takes damage and survives, THE Engine SHALL apply the Knockback and the Stun from the same hit frame, and the suspension SHALL last for exactly the stun duration.
9. WHILE an Enemy is in Stun or Knockback, THE Engine SHALL apply the damage of every further hit to the Enemy's Health and SHALL neither restart nor extend the running Stun or Knockback.
10. WHEN an Enemy takes damage that reduces its Health to zero, THE Engine SHALL skip the Hit_Reaction and proceed with the defeat sequence of Requirement 31, criterion 11.
11. WHERE an Enemy has the Invulnerable_Flag set to true, WHEN a Player projectile, a melee Swing, or area damage hits the Enemy, THE Engine SHALL leave the Enemy's Health unchanged, SHALL destroy a hitting projectile as specified in Requirement 23, criterion 4, SHALL apply no Hit_Reaction, and SHALL play the deflect sound when the Enemy defines one.
12. WHERE an Enemy has an Armor_Level above 0, WHEN a Player projectile, a melee Swing, or area damage from a Weapon with an Armor_Piercing_Level below the Enemy's Armor_Level hits the Enemy, THE Engine SHALL leave the Enemy's Health unchanged, SHALL destroy a hitting projectile, SHALL apply no Hit_Reaction, and SHALL play the deflect sound when the Enemy defines one.
13. WHEN a Player projectile, a melee Swing, or area damage from a Weapon with an Armor_Piercing_Level at or above the Enemy's Armor_Level hits an Enemy that is not invulnerable, THE Engine SHALL reduce the Enemy's Health by the Weapon's full damage value, so that armor either blocks a hit completely or does not reduce it, and SHALL apply the Hit_Reaction of this requirement.
14. THE Boss definition SHALL default the Hit_Reaction to none, and THE Engine SHALL apply Knockback and Stun to a Boss only WHERE the Boss definition selects a Hit_Reaction other than none.
15. IF a Hit_Reaction value is not one of none, knockback, stun, or both, or a knockback distance, knockback speed, or stun duration lies outside the range of criterion 2, THEN THE Build_Tool SHALL emit a Config_Error naming the Game_Config file, the field path, and the permitted range or values.
16. IF a Hit_Reaction of both is selected and the knockback duration (the knockback distance divided by the knockback speed, rounded up, in frames) exceeds the stun duration, THEN THE Build_Tool SHALL emit a Config_Error naming the Enemy file, the knockback fields, and the stun duration field.
17. IF an Enemy definition sets the Invulnerable_Flag to true and defines a Hit_Reaction other than none, THEN THE Build_Tool SHALL emit a warning naming the Enemy file and the Hit_Reaction field.
18. IF an Enemy definition names a deflect sound that no audio assignment provides, THEN THE Build_Tool SHALL emit a Config_Error as specified in Requirement 4, criterion 4.
19. FOR ALL Enemies with a Hit_Reaction of stun and Health above the hit damage, the number of frames in which the Enemy_Archetype update is suspended by one hit SHALL equal the configured stun duration (property).
20. FOR ALL Enemies in knockback with the Solid_Collision_Flag true, the Enemy's bounding box SHALL not overlap a solid Metatile on any frame (invariant property).
21. FOR ALL Enemies with the Invulnerable_Flag set to true, the Enemy's Health after any sequence of Player hits SHALL equal the Enemy's Health before the sequence (invariant property).
22. IF an Armor_Level or an Armor_Piercing_Level lies outside 0 to 3, THEN THE Build_Tool SHALL emit a Config_Error naming the Game_Config file, the field path, and the permitted range.
23. WHERE a detonation damages several Enemies, THE Engine SHALL apply the armor rules of criteria 12 and 13 to each Enemy separately with the Armor_Piercing_Level of the detonating Weapon.
24. FOR ALL Enemies with an Armor_Level above 0 and all hits from Weapons with an Armor_Piercing_Level below that Armor_Level, the Enemy's Health after any sequence of such hits SHALL equal the Enemy's Health before the sequence (invariant property).
25. FOR ALL Enemies with an Armor_Level at or below the Armor_Piercing_Level of the hitting Weapon, the Health after a hit SHALL equal the Health before the hit minus the damage value, with a minimum of 0 (property).

---

### Requirement 27: Enemy Runtime State, Enemy Projectiles, and Randomness

**User Story:** As an engine developer, I want per-Enemy state, projectile limits, and deterministic randomness specified, so that Enemy behavior is bounded in RAM and sprites, testable, and replayable.

#### Acceptance Criteria

1. WHEN a Shooter or Turret Enemy fires, THE Engine SHALL create the projectile of the Enemy's ranged Enemy_Weapon at the Enemy's position with the Projectile_Archetype's motion, drawing the projectile's Sprites from the enemy projectiles category of the Sprite_Budget.
2. IF the enemy projectiles category of the Sprite_Budget has fewer free OAM entries than the projectile's Sprite count when a Shooter or Turret Enemy fires, THEN THE Engine SHALL skip that shot on that frame, SHALL create no projectile, and SHALL keep no queue of skipped shots, so that the Enemy_Archetype attempts the shot again on the following frame while its fire interval remains elapsed (assumption stated for review).
3. THE Engine SHALL store for each active Enemy in its Enemy_Pool entry a state byte, a timer byte, the Hit_Reaction timer bytes, an attack phase byte and an attack timer byte for the melee Enemy_Weapon, and the Archetype_State bytes of the Enemy's Enemy_Archetype.
4. WHEN an Enemy spawns, THE Engine SHALL set the Enemy's state byte, timer byte, Hit_Reaction timers, attack phase byte, attack timer byte, and Archetype_State bytes to 0 and SHALL then call the Enemy_Archetype's initialization.
5. THE Engine documentation SHALL list the Archetype_State size, in bytes (0 to 8), of each Built_In_Enemy_Archetype.
6. THE Engine SHALL provide Enemy_Random as a 16-bit pseudo-random generator that produces the same output sequence for the same seed.
7. THE Game_Config physics file SHALL define the Random_Seed, with a default of 44257 and a permitted range of 1 to 65535.
8. WHEN the Player selects "New Game" or "Continue", THE Engine SHALL set the Enemy_Random state to the Random_Seed.
9. WHEN a Room is loaded, by Room_Transition or Direct_Load, THE Engine SHALL set the Enemy_Random state to ((Random_Seed plus the Room index multiplied by 257) modulo 65535) plus 1, so that the state is nonzero and depends only on the Game_Config and the Room.
10. THE Engine SHALL advance Enemy_Random only when an Enemy_Archetype or a drop roll requests a value, and SHALL serve the requests within one frame in ascending order of Enemy_Pool index.
11. THE Engine's public C header SHALL provide a function that sets the Enemy_Random state to a given value, so that tests can fix the seed.
12. IF the Random_Seed lies outside 1 to 65535, THEN THE Build_Tool SHALL emit a Config_Error naming the Game_Config file, the field, and the permitted range.
13. FOR ALL seeds, setting the Enemy_Random state to the seed and requesting N values SHALL produce the same N values on every run (determinism property).
14. FOR ALL Rooms and Game_Configs, loading the same Room twice with the same sequence of requests SHALL produce the same sequence of Enemy_Random values (replay property).

---

### Requirement 28: Game-Defined Custom Enemy_Archetypes

**User Story:** As a game developer, I want to add Enemy_Archetypes of my own in C and use them from Enemy definitions like built-ins, so that my game can have Enemy behavior the Engine does not provide, without forking the Engine.

#### Acceptance Criteria

1. THE Engine SHALL define the Archetype_Interface in its public C header and document it, consisting of an init function called once when an Enemy of the archetype spawns, an update function called once per gameplay frame while the Enemy is not suspended by a Hit_Reaction, an on-hit function called once for each hit that damages the Enemy and does not defeat it, and a state size declaration of 0 to 8 bytes.
2. THE Game_Project SHALL register each Custom_Enemy_Archetype in an Archetypes_File in the Game_Config directory, giving the archetype's unique name (1 to 32 characters of lowercase letters, digits, and underscores, beginning with a letter), its declared parameters, its state size, and the C function names of its init, update, and on-hit functions.
3. THE Archetypes_File SHALL declare each parameter with a name, a type (unsigned 8-bit integer, signed 8-bit integer, boolean, or enumeration), a minimum and a maximum value, a default value, and a required flag, with at most 8 parameters per archetype, each stored in one byte.
4. THE Engine SHALL support at least 8 built-in Enemy_Archetypes and at least 8 Custom_Enemy_Archetypes per Game_Project, with a documented maximum of 24 Enemy_Archetypes in total (8 built-in and up to 16 custom). Requirement 37 adds a separate limit for Boss_Archetypes and leaves the Enemy_Archetype limits unchanged.
5. IF a Game_Project registers more than 16 Custom_Enemy_Archetypes, THEN THE Build_Tool SHALL emit a Config_Error naming the Archetypes_File, the count, and the maximum of 16.
6. IF the name of a Custom_Enemy_Archetype equals the name of a Built_In_Enemy_Archetype or a Built_In_Boss_Archetype, THEN THE Build_Tool SHALL emit a Config_Error naming the Archetypes_File, the name, and the built-in collision.
7. IF two Custom_Enemy_Archetypes share one name, THEN THE Build_Tool SHALL emit a Config_Error as specified in Requirement 4, criterion 5.
8. IF the hook sources do not define a C function named in the Archetypes_File, THEN THE Build_Tool SHALL emit a Config_Error naming the Archetypes_File, the archetype name, the function role (init, update, or on-hit), and the function name, consistent with Requirement 8, criterion 8.
9. IF an Archetypes_File entry has a state size outside 0 to 8, a parameter whose default lies outside its minimum and maximum, a minimum greater than its maximum, a required parameter that also declares a default, an unsupported type, or a duplicate parameter name, THEN THE Build_Tool SHALL emit a Config_Error naming the Archetypes_File, the archetype name, and the field.
10. THE Game_Config Enemy definitions SHALL reference a Custom_Enemy_Archetype by its registered name exactly as they reference a Built_In_Enemy_Archetype, with the Shared_Enemy_Parameters and the declared parameters.
11. WHEN an Enemy definition references a Custom_Enemy_Archetype, THE Build_Tool SHALL validate required and optional parameters, apply defaults, and emit Config_Errors naming file and field as specified in Requirement 24, criterion 9.
12. THE Archetypes_File MAY declare a default Movement_Class and a default Hit_Reaction for a Custom_Enemy_Archetype, and WHERE the Archetypes_File omits them, THE Build_Tool SHALL apply the grounded Movement_Class and the knockback Hit_Reaction defaults of Requirement 24, criterion 2 and Requirement 26, criterion 1.
13. THE Build_Tool SHALL include the state size of each Custom_Enemy_Archetype referenced by an Enemy definition or Boss phase in the per-Enemy entry size and RAM checks of Requirement 6, criteria 20 to 22.
14. THE Engine SHALL place the code of each Custom_Enemy_Archetype in the Game_Project's hook code bank, a switchable PRG bank, and SHALL select that bank before calling the archetype's functions and restore the previous bank after each call returns.
15. THE Engine documentation SHALL state that the functions of a Custom_Enemy_Archetype may call the Engine's public C header functions that reside in the fixed bank and functions in the same bank, and that calls to functions in other switchable banks are not supported.
16. IF the hook code bank exceeds its capacity, THEN THE Build_Tool SHALL emit an error naming the bank and the bytes over capacity, as specified in Requirement 6, criterion 7.
17. THE Engine SHALL give Custom_Enemy_Archetype functions access to Engine state only through the public C header specified in Requirement 8, criterion 10, including access to Enemy_Random, projectile creation, the Collision_System, and the Player position.
18. WHILE an Enemy uses a Custom_Enemy_Archetype, THE Engine SHALL apply to the Enemy the Shared_Enemy_Parameters, the Hit_Reaction rules of Requirement 26, the spawn and despawn rules of Requirement 29, the Enemies category of the Sprite_Budget, and the Flicker_Policy of Requirement 30, exactly as for a Built_In_Enemy_Archetype.
19. WHEN a Custom_Enemy_Archetype fires a projectile through the public C header, THE Engine SHALL apply the enemy projectile rule of Requirement 27, criterion 2.
20. WHERE a Game_Project registers a custom Projectile_Archetype or Ability_Effect_Archetype, THE Build_Tool SHALL register it through the hooks mechanism of Requirement 8, criterion 7, and THE Build_Tool SHALL apply the Enemy_Archetype section of the Archetypes_File of this requirement to Enemy_Archetypes only, and SHALL apply the boss section of the Archetypes_File as specified in Requirement 37 (assumption stated for review).
21. THE Content_Pipeline SHALL assign each Custom_Enemy_Archetype an Archetype index after the eight built-in indices, in order of declaration in the Archetypes_File, and SHALL resolve each Enemy definition's Archetype name to that index as specified in Requirement 5, criterion 7.
22. THE Engine documentation SHALL include the Archetype_Interface, the Archetypes_File Schema, the bank and callable constraints of criteria 14 and 15, and a worked example of a Custom_Enemy_Archetype with its Archetypes_File entry and C source.
23. FOR ALL valid Archetypes_Files, parsing, then writing back to YAML, then parsing SHALL produce an equivalent data structure (round-trip property).
24. FOR ALL Game_Projects, the Enemy_Pool RAM reported in the Limit_Report SHALL equal Max_Active_Enemies multiplied by the sum of the documented shared Enemy runtime field bytes and the largest Archetype_State size among the referenced Enemy_Archetypes (invariant property).

---

### Requirement 29: Enemy Spawning and Despawning

**User Story:** As a game designer, I want Enemies to spawn and despawn near the screen edge, so that Rooms stay populated and respawn farming works within a fixed Enemy budget.

#### Acceptance Criteria

1. THE Game_Config physics file SHALL define the Spawn_Margin and the Despawn_Margin in Metatiles, with defaults of 2 Metatiles and 4 Metatiles, and SHALL define Max_Active_Enemies with a default of 5 and Max_Spawns_Per_Frame with a default of 1.
2. IF the Despawn_Margin is less than the Spawn_Margin plus 2 Metatiles, THEN THE Build_Tool SHALL emit a Config_Error naming the Game_Config file, both fields, and the minimum Despawn_Margin.
3. IF the Spawn_Margin lies outside 0 to 8 Metatiles, the Despawn_Margin lies outside 2 to 16 Metatiles, Max_Active_Enemies lies outside 1 to 16, or Max_Spawns_Per_Frame lies outside 1 to 4, THEN THE Build_Tool SHALL emit a Config_Error naming the Game_Config file, the field, and the permitted range.
4. WHILE a Horizontal_Scrolling Room is active, THE Engine SHALL measure the Spawn_Margin and the Despawn_Margin horizontally from the left and right edges of the Camera_View.
5. WHILE a Vertical_Scrolling Room is active, THE Engine SHALL measure the Spawn_Margin and the Despawn_Margin vertically from the top and bottom edges of the Camera_View.
6. WHILE a Non_Scrolling Room is active, THE Engine SHALL measure the Spawn_Margin and the Despawn_Margin on both axes from the edges of the Camera_View, which shows the entire Room.
7. WHILE a scrolling Room is active, THE Engine SHALL apply no Spawn_Margin or Despawn_Margin test on the axis perpendicular to the Scroll_Axis, so that every Enemy_Placement is evaluated only along the Scroll_Axis.
8. WHEN an Enemy_Placement that is armed lies within the Camera_View expanded by the Spawn_Margin, THE Engine SHALL mark the Enemy_Placement as eligible to spawn and add the Enemy_Placement to the Spawn_Queue.
9. WHEN an active Enemy's position lies outside the Camera_View expanded by the Despawn_Margin, THE Engine SHALL despawn the Enemy and free its Enemy_Pool entry and its Sprite_Budget entries.
10. WHILE an Enemy_Placement lies between the Spawn_Margin boundary and the Despawn_Margin boundary, THE Engine SHALL keep the state of the Enemy_Placement unchanged, so that an Enemy near the boundary neither spawns nor despawns repeatedly.
11. WHEN an Enemy_Placement's Enemy is defeated or despawned, THE Engine SHALL mark the Enemy_Placement as disarmed.
12. WHEN a disarmed Enemy_Placement lies outside the Camera_View expanded by the Despawn_Margin, THE Engine SHALL mark the Enemy_Placement as armed.
13. WHEN the Player enters a Room, THE Engine SHALL mark every Enemy_Placement of that Room as armed, so that every Enemy_Placement is eligible to spawn at its original position, including Enemy_Placements whose Enemies were defeated or despawned during an earlier visit.
14. THE Engine SHALL respawn a defeated Enemy at its original Enemy_Placement position the next time the Enemy_Placement is armed and lies within the Camera_View expanded by the Spawn_Margin, so that respawn farming of Enemies and their drops is supported.
15. THE Engine SHALL apply the defeated-Enemy respawn rules of this requirement to regular Enemies only, and SHALL keep each defeated Boss and each defeated Miniboss defeated as specified in Requirement 32, criterion 4.
16. THE Engine SHALL limit active Enemies to Max_Active_Enemies.
17. WHEN a spawn is pending and the number of active Enemies equals Max_Active_Enemies, THE Engine SHALL keep the Enemy_Placement in the Spawn_Queue and retry the spawn on each later frame.
18. WHEN a spawn is pending and the Enemies category of the Sprite_Budget has fewer free OAM entries than the Enemy definition's Sprite count, THE Engine SHALL keep the Enemy_Placement in the Spawn_Queue and retry the spawn on each later frame.
19. WHILE an Enemy_Placement waits in the Spawn_Queue, WHEN the Enemy_Placement leaves the Camera_View expanded by the Despawn_Margin, THE Engine SHALL remove the Enemy_Placement from the Spawn_Queue and mark the Enemy_Placement as armed.
20. THE Engine SHALL spawn at most Max_Spawns_Per_Frame Enemies in one frame.
21. WHEN more than one Enemy_Placement is pending, THE Engine SHALL process the Spawn_Queue in ascending order of distance from the Enemy_Placement to the nearest Camera_View edge, and in ascending order of Enemy_Placement index when distances are equal.
22. IF the Spawn_Queue is full, THEN THE Engine SHALL leave each additional eligible Enemy_Placement armed and re-check the Enemy_Placement on each following frame, so that no eligible Enemy_Placement loses its spawn, and SHALL keep the processing order of criterion 21.
23. WHEN Streaming is pending for a frame, THE Engine SHALL complete the Streaming and the per-frame NMI-bound logic before processing any spawn in that frame.
24. WHILE a Room_Transition is in progress, THE Engine SHALL spawn no Enemy.
25. THE Engine SHALL hold the Enemy_Pool as a statically allocated array of Max_Active_Enemies entries.
26. THE Engine SHALL hold the Spawn_Queue as a statically allocated queue of 8 entries, each entry a single byte holding an Enemy_Placement index, using 8 bytes of RAM.
27. IF a Room contains more than 256 Enemy_Placements, THEN THE Build_Tool SHALL emit a Config_Error naming the Room, the Tiled_Map file, the Enemy_Placement count, and the maximum of 256.
28. IF the number of Enemy_Placements of a Room that lie within the Camera_View expanded by the Spawn_Margin exceeds Max_Active_Enemies at any Camera position, THEN THE Build_Tool SHALL emit a warning naming the Room, the Camera position, and the placement count.
29. THE Engine SHALL hold the armed state of the Enemy_Placements of the current Room as a statically allocated bit array that the Build_Tool sizes from the largest Enemy_Placement count of any Room (Requirement 6, criterion 36).
30. FOR ALL Enemy_Placements, defeating the Enemy, moving the Enemy_Placement outside the Camera_View expanded by the Despawn_Margin, and moving the Enemy_Placement back inside the Camera_View expanded by the Spawn_Margin SHALL produce one active Enemy at the original position of the Enemy_Placement (respawn property).

---

### Requirement 30: Sprite Budget and Sprite Flicker

**User Story:** As a game designer, I want a fixed Sprite budget and a flicker policy, so that the NES hardware sprite limits degrade as flicker and never as a missing Player.

#### Acceptance Criteria

1. THE Game_Config physics file SHALL define the Sprite_Budget as a number of OAM entries for each of the categories Player, Player projectiles and weapons, Bosses, Enemies, Enemy projectiles, drops and Items, and effects, with defaults of 8, 8, 12, 20, 8, 4, and 4 entries respectively.
2. IF the sum of the Sprite_Budget category values exceeds 64, THEN THE Build_Tool SHALL emit a Config_Error naming the Game_Config file, the Sprite_Budget fields, and the sum.
3. THE Engine SHALL verify at compile time that the sum of the Sprite_Budget category values does not exceed 64.
4. IF the Player category value of the Sprite_Budget is less than the Sprite count of the Player metasprite, THEN THE Build_Tool SHALL emit a Config_Error naming the Sprite_Budget field and the Player metasprite.
5. IF the product of an Enemy definition's Sprite count and Max_Active_Enemies exceeds the Enemies category value of the Sprite_Budget, THEN THE Build_Tool SHALL emit a Config_Error naming the Enemy definition's sprite reference, the max_active_enemies field, and the Enemies Sprite_Budget field.
6. THE Engine SHALL write Sprites to OAM in descending category priority: Player, Player projectiles and weapons, Bosses, Enemies, Enemy projectiles, drops and Items, and effects.
7. THE Engine SHALL write the Player Sprite rows at the lowest OAM indices, so that the Player has the highest scanline priority and the hardware drops a Player Sprite only when the Player's own Sprites alone exceed 8 on one scanline.
8. THE Engine SHALL write no more OAM entries for a category than that category's Sprite_Budget value.
9. THE Engine SHALL set every OAM entry that the frame leaves unused to a Y position outside the visible area.
10. WHEN the frame's OAM_Shadow_Buffer is complete, THE Engine SHALL transfer it to OAM by DMA during vertical blank as specified in Requirement 9, criterion 7.
11. WHILE the Flicker_Policy is active, THE Engine SHALL rotate, once per frame, the order in which the Sprites of each non-exempt category are written to OAM, by advancing the start index by one entity for each frame, modulo the number of active entities in that category.
12. THE Engine SHALL derive the rotation start index only from the frame counter and the Enemy_Pool order, so that the same frame counter and the same active entities always produce the same OAM order.
13. THE Engine SHALL reset the frame counter used for rotation to 0 when a Room is loaded.
14. THE Engine SHALL exempt the Player category from rotation and write it first each frame.
15. WHERE the Game_Config physics file sets the Boss rotation exemption to true, THE Engine SHALL exempt the Bosses category from rotation and write it directly after the Player and Player projectiles and weapons categories; the approved default value of the Boss rotation exemption is true.
16. WHERE the Game_Config physics file sets the Boss rotation exemption to false, THE Engine SHALL apply the Flicker_Policy rotation to the Bosses category.
17. WHEN a scanline holds more than 8 Sprites of non-exempt categories, THE Engine SHALL let the Flicker_Policy vary which of those Sprites the hardware drops from frame to frame within the same category.
18. THE Build_Tool SHALL compute, for each Room, the worst-case Sprite count per scanline across all Camera positions along the Scroll_Axis (a single Camera position for a Non_Scrolling Room), using the Player Sprite rows at the Player's worst-case position, every Enemy_Placement within the Camera_View expanded by the Spawn_Margin up to Max_Active_Enemies Enemies, and Boss and projectile Sprites at their Sprite_Budget category maxima.
19. IF the worst-case Sprite count per scanline of a Room exceeds 8, THEN THE Build_Tool SHALL emit a warning naming the Room, the scanline, the Camera position, and the Sprite count, and SHALL leave the build successful.
20. THE Engine SHALL draw the Sprites of every Boss and every Miniboss, including every Boss_Part of a Segmented Boss, from the Bosses category of the Sprite_Budget, for Bosses and Minibosses of every Boss_Archetype, and SHALL apply the Boss rotation exemption of criteria 15 and 16 to the Bosses category.
21. FOR ALL frame counters and active Enemy sets, the OAM order produced by the Flicker_Policy SHALL contain every active Sprite exactly once, within its category's Sprite_Budget, with Player Sprites first (invariant property).
22. THE Engine SHALL draw Playfield Sprites at a screen Y position offset by the 32-pixel HUD_Band height, and SHALL not write to OAM, or SHALL move off-screen, every Playfield Sprite row whose screen Y position lies above the top edge of the Playfield, so that no Playfield Sprite appears over the HUD_Band.
23. THE Engine SHALL draw every HUD element, including the weapon icon and the Minimap cursor, as background Tiles inside the HUD_Band, so that the HUD uses no OAM entries and leaves the 64-entry Sprite_Budget to the Playfield.
24. THE Build_Tool SHALL take the Sprite count of a Sprite_Definition as its frame width multiplied by its frame height in Tiles, and SHALL use that Sprite count in every Sprite_Budget check of this requirement and of the Enemy, Boss, Miniboss, and Item requirements.
25. THE Engine SHALL set the palette bits of every OAM entry of an object from the Sprite_Palette index of the object's Sprite_Definition.
26. THE Engine SHALL treat every sprite sheet as drawn facing right, and WHEN an object faces left THE Engine SHALL draw each frame mirrored by setting the horizontal flip bit of every OAM entry and reversing the column order of the frame, and SHALL place the frame at the object's position minus the origin offset of the Sprite_Definition, measured in the drawn (mirrored) frame.

---

### Requirement 31: Enemy, Miniboss, and Boss Lifecycle State Machine

**User Story:** As an engine developer, I want Enemies, Minibosses, and Bosses to run as documented two-layer state machines driven by a shared state byte and switch statements, so that behavior is explicit, testable, bounded in RAM, and cheap on the cc65 toolchain.

#### Acceptance Criteria

1. THE Engine SHALL give each Enemy, each Miniboss, and each Boss a two-layer state machine in which the Engine owns the Lifecycle_State and the Archetype owns the Behavior_State.
2. THE Engine SHALL store the Lifecycle_State in the upper 3 bits and the Behavior_State in the lower 5 bits of the shared state byte of the Enemy_Pool entry (Requirement 27, criterion 3) or of the shared Boss runtime fields of the Boss_Slot (Requirement 33, criterion 3), so that the two layers add no RAM beyond the Archetype_State and Boss_State bytes.
3. THE Engine documentation SHALL list in the developer guide the Lifecycle_State values and the State_Transition_Table of the Lifecycle_State, including each Blocked_Transition and its blocking condition.
4. WHEN an Enemy, Miniboss, or Boss spawns, THE Engine SHALL set the Lifecycle_State to spawning, SHALL run the Archetype's init function as specified in Requirement 27, criterion 4 or Requirement 33, criterion 4, and SHALL then set the Lifecycle_State to active with the Behavior_State 0.
5. WHILE the Lifecycle_State of a Boss or Miniboss is spawning and the Boss or Miniboss defines a title card (Requirement 32, criterion 7 and Requirement 38, criterion 8), THE Engine SHALL display the title card and SHALL keep the Lifecycle_State spawning until the title card duration ends.
6. WHILE the Lifecycle_State is active, THE Engine SHALL call the Archetype's update function once per gameplay frame, and THE Archetype SHALL change only the Behavior_State.
7. WHILE the Lifecycle_State is stunned or knocked_back, THE Engine SHALL call no Archetype update function and SHALL apply the gravity, Collision_System resolution, contact damage, and sprite drawing of Requirement 26, criterion 6, and SHALL keep the Behavior_State unchanged.
8. WHEN a hit damages an Enemy, Miniboss, or Boss and leaves its Health above zero, THE Engine SHALL apply the Hit_Reaction of Requirement 26 by setting the Lifecycle_State to stunned, knocked_back, or both as the Hit_Reaction defines, and SHALL then call the Archetype's on-hit function once.
9. WHEN the stun duration or the knockback motion of Requirement 26 ends, THE Engine SHALL set the Lifecycle_State to active and SHALL resume the Archetype's update on the following frame at the unchanged Behavior_State.
10. WHILE the Lifecycle_State is stunned or knocked_back, THE Engine SHALL apply further hits as specified in Requirement 26, criterion 9, and SHALL NOT restart or extend the running Hit_Reaction.
11. WHEN the Health of an Enemy, Miniboss, or Boss reaches zero, THE Engine SHALL set the Lifecycle_State to dying without calling the Archetype's on-hit function and SHALL play the defeat animation (the death animation, for an Enemy); for an Enemy, THE Engine SHALL then apply the drop settings as specified in Requirement 42, criterion 1, and for a Boss or Miniboss, THE Engine SHALL perform the defeat sequence of Requirement 32, criterion 3.
12. WHILE the Lifecycle_State is spawning or dying, THE Engine SHALL apply no damage to the Enemy, Miniboss, or Boss and SHALL call no Archetype update function.
13. WHEN the defeat animation of an Enemy ends, or WHEN an Enemy leaves the Camera_View expanded by the Despawn_Margin (Requirement 29, criterion 9), THE Engine SHALL set the Lifecycle_State to despawned, remove the Enemy from the Room, and free the Enemy_Pool entry and the Sprite_Budget entries.
14. WHEN the defeat animation of a Boss or Miniboss ends, THE Engine SHALL set the Lifecycle_State to despawned.
15. THE Engine SHALL treat the Boss_Vulnerable_Flag as a flag of the Boss_Slot that is independent of the Lifecycle_State and the Behavior_State, and SHALL apply hit rejection as specified in Requirement 32, criterion 8 only while the Lifecycle_State is active, stunned, or knocked_back.
16. THE Archetype SHALL own every Behavior_State transition of its phases (including the phase changes of the Phase_Runner of Requirement 34, criterion 4 and the Duelist rhythm of Requirement 34, criteria 6 to 10), and SHALL store the phase index and the timers it needs in its Archetype_State or Boss_State.
17. THE Engine SHALL execute each Miniboss with the same Boss_Slot machinery, Lifecycle_State machine, and defeat sequence as each Boss, so that a Miniboss differs from a Boss only by the Miniboss parameters of Requirement 38.
18. THE Engine SHALL dispatch the Player_State, the Lifecycle_State, and the Behavior_State by a C switch statement on the State_Byte (or on the extracted bit field of the State_Byte) and SHALL use no function pointer to dispatch a state.
19. THE Archetype_Interface of Requirement 28 and the Boss_Archetype_Interface of Requirement 37 SHALL remain one init function, one update function, and one on-hit function per Archetype, and THE update function of an Archetype SHALL dispatch its Behavior_State by a C switch statement.
20. THE Build_Tool SHALL generate the dispatch from an Archetype index to the init, update, and on-hit functions of that Archetype as a C switch statement and SHALL generate no function-pointer table for Archetype dispatch.
21. THE Archetypes_File SHALL accept for each Custom_Enemy_Archetype and each Custom_Boss_Archetype an optional Behavior_State_Count, with a default of 32.
22. IF a Behavior_State_Count lies outside 1 to 32, THEN THE Build_Tool SHALL emit a Config_Error naming the Archetypes_File, the archetype name, and the permitted range.
23. THE Engine documentation SHALL state the Behavior_State count of each Built_In_Enemy_Archetype and each Built_In_Boss_Archetype, and the Archetype_State and Boss_State size SHALL NOT include the Behavior_State, which the shared state byte holds.
24. THE Build_Tool SHALL include the shared state byte of the Enemy_Pool entry and the Boss_Slot in the per-Enemy entry size and the Boss_Slot RAM of Requirement 6, criteria 20 and 25, and SHALL report each in the Limit_Report.
25. THE Build_Tool SHALL emit no additional RAM for the Lifecycle_State or the Behavior_State beyond the bytes of criterion 24, so that the Enemy_Pool RAM equation of Requirement 28, criterion 24 remains unchanged.
26. FOR ALL Enemies, Minibosses, and Bosses and all frames, each change of the Lifecycle_State between consecutive frames SHALL be a transition that the Lifecycle_State State_Transition_Table permits, and the Behavior_State SHALL change only while the Lifecycle_State is active (invariant property).
27. WHILE an Enemy melee attack of Requirement 24, criteria 16 to 18 is in progress, THE Engine SHALL keep the Lifecycle_State active, SHALL call no Archetype update function, and SHALL keep the Behavior_State unchanged, so that the Archetype resumes at the unchanged Behavior_State on the frame after the recovery frames end.
28. WHEN an Enemy's Hit_Reaction ends an attack, THE Engine SHALL apply the Lifecycle_State rules of criteria 8 to 10 and SHALL resume the Archetype update only after the recovery frames of the Enemy_Weapon have ended.

