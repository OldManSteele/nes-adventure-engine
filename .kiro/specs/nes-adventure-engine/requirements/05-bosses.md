# Bosses and Minibosses

Part of the NES Adventure Engine requirements. Terms are defined in [00-introduction-and-glossary.md](00-introduction-and-glossary.md).

### Requirement 32: Boss Encounters

**User Story:** As a game designer, I want Bosses defined by data, so that I can build memorable encounters for my own game.

#### Acceptance Criteria

1. THE Game_Config SHALL define each Boss with a unique name, a Boss_Archetype, the parameters of that Boss_Archetype (a phase list WHERE the Boss_Archetype is Phase_Runner), Health, a sprite reference, a music reference, a title card string, an optional deflect sound reference, and a reward as specified in Requirement 43.
2. WHEN the Player enters a Boss Room while the Boss is not defeated, THE Engine SHALL seal the Room's exits and begin the Boss's configured music.
3. WHEN a Boss or Miniboss enters the dying Lifecycle_State, THE Engine SHALL set the Defeated_Flag of the Boss or Miniboss in the RAM Flag_Bitfield, play the configured victory sound (the Boss defeat sound effect for a Miniboss), unseal the Room's exits WHERE the exits were sealed, stop the Boss or Miniboss music, and create the configured reward Item as a Boss reward or Miniboss reward as specified in Requirement 43, without applying the reward automatically.
4. WHEN a Room loads, THE Engine SHALL create the Boss or Miniboss of the Room at its placement position with full Health regardless of prior visits to the Room WHILE its Defeated_Flag is clear, and SHALL create no Boss or Miniboss and SHALL leave the Room's exits unsealed WHILE its Defeated_Flag is set.
5. FOR ALL Bosses and Minibosses whose Defeated_Flag is set, loading the Room N times SHALL create zero Boss or Miniboss instances, so that a defeated Boss or Miniboss is never recreated until a new game begins or the Flag_Bitfield reverts as specified in Requirement 44, criterion 17 (invariant property).
6. WHEN the Player dies during a Boss or Miniboss encounter, THE Engine SHALL apply Requirement 51, criteria 10 and 11, and the Boss or Miniboss SHALL be created at full Health when its Room next loads WHILE its Defeated_Flag is clear (criterion 4).
7. WHEN the Player enters a Boss Room for the first time, THE Engine SHALL display the Boss's configured title card string for the configured duration before the encounter begins.
8. WHILE the Boss_Vulnerable_Flag of a Boss is clear, WHEN a Player projectile, a melee Swing, or area damage hits the Boss, THE Engine SHALL leave the Boss's Health unchanged, SHALL destroy a hitting projectile, SHALL apply no Hit_Reaction, and SHALL play the Boss's deflect sound when the Boss defines one (deflect feedback).
9. IF a Room with a Boss placement holds an Enemy_Placement, a Placed_Item, a Save_Point, or a Checkpoint, THEN THE Build_Tool SHALL emit a Config_Error naming the Tiled_Map file and the placement; Hazard_Markers and the Boss reward are allowed (assumption stated for review).

---

### Requirement 33: Boss Framework

**User Story:** As a game designer, I want every Boss and Miniboss to share one documented framework for parameters, runtime state, and reuse of Enemy behavior, so that Bosses can be built from configuration and existing Archetypes.

#### Acceptance Criteria

1. THE Game_Config SHALL define for every Boss and Miniboss that uses a Boss_Archetype the shared Boss parameters: Health (required, 1 to 255), contact damage (required, 0 to 255), sprite reference (required), an optional deflect sound reference, and the Hit_Reaction settings of Requirement 26, with the Hit_Reaction default none as specified in Requirement 26, criterion 14.
2. THE Engine SHALL give each Boss_Archetype ownership of the movement, the phases, and the Boss_State of each Boss that uses the Boss_Archetype, parameterized from Game_Config, as specified in Requirements 34 to 36 for Built_In_Boss_Archetypes and Requirement 37 for Custom_Boss_Archetypes.
3. THE Engine SHALL store the Boss or Miniboss that is active in the Boss_Slot, with the Boss_Vulnerable_Flag set when the Boss or Miniboss spawns.
4. WHEN a Boss or Miniboss spawns, THE Engine SHALL set the Boss_State bytes to 0 and SHALL then run the initialization of the Boss_Archetype.
5. WHEN a Boss definition or Miniboss definition references a Built_In_Boss_Archetype, THE Build_Tool SHALL verify that the definition supplies every required parameter, SHALL apply the documented default to each omitted optional parameter, and SHALL emit a Config_Error naming the file and the field path for each missing, undeclared, or out-of-range value, as specified in Requirement 7, criteria 7 and 8.
6. IF a Boss definition supplies a parameter that the selected Boss_Archetype does not declare, including a phase list for a Boss_Archetype other than Phase_Runner, THEN THE Build_Tool SHALL emit a Config_Error naming the Boss file, the field path, and the Boss_Archetype.
7. THE attack patterns of the Phase_Runner and Duelist Boss_Archetypes, and of a Custom_Boss_Archetype that declares attack patterns, SHALL be able to select a Built_In_Enemy_Archetype or a Custom_Enemy_Archetype as a building block, with the archetype parameters named in the Boss phase list entry, so that a phase attack uses, for example, Charger or Turret logic with its own parameter values.
8. WHEN a Boss phase selects an Enemy_Archetype as the attack pattern, THE Engine SHALL execute the Enemy_Archetype's behavior for the Boss with the phase's parameter values and the Boss's own sprite, Health, and Boss Sprite_Budget category.
9. THE Build_Tool SHALL validate the Enemy_Archetype parameters of each Boss phase entry as specified in Requirement 7, criteria 7 and 8, and SHALL emit a Config_Error naming the Boss file, the phase entry, and the field for each missing or out-of-range value.
10. THE Build_Tool SHALL include the Archetype_State size of every Enemy_Archetype used by a Boss phase in the per-Enemy entry size of Requirement 6, criterion 20.
11. FOR ALL Enemy_Archetypes used as a Boss attack building block, a Boss executing the Enemy_Archetype with parameter values P SHALL produce the same sequence of positions as an Enemy using the Enemy_Archetype with the same P, the same spawn position, the same Player positions, and the same Enemy_Random state (equivalence property).
12. THE Engine documentation SHALL state that Boss projectiles fired through reused Enemy_Archetypes draw from the enemy projectiles category of the Sprite_Budget (assumption stated for review).
13. THE Engine documentation SHALL list, for each Built_In_Boss_Archetype, the observable behavior of Requirements 34 to 36, the Boss_State size in bytes (0 to 32), and each parameter's type, range, and default.
14. IF the Sprite count of a Boss or Miniboss, including the parts of a Segmented Boss and a Boss or Miniboss that uses a Custom_Boss_Archetype, exceeds the Bosses category value of the Sprite_Budget, THEN THE Build_Tool SHALL emit a Config_Error naming the definition file, the sprite reference, and the Bosses Sprite_Budget field.
15. THE Game_Config SHALL accept for every Boss and Miniboss an optional Armor_Level (0 to 3, default 0), and WHEN a Player projectile, a melee Swing, or area damage from a Weapon with an Armor_Piercing_Level below the Armor_Level hits the Boss or Miniboss, THE Engine SHALL reject the hit with the deflect feedback of Requirement 32, criterion 8.
16. WHERE a Boss or Miniboss uses an Enemy_Archetype as a building block, THE Game_Config SHALL supply the Enemy_Weapon of that Enemy_Archetype together with the Enemy_Archetype's parameters, with the rules of Requirement 24, criteria 12 to 15, and with at most one Enemy_Weapon per building block.
17. THE Game_Config SHALL accept for every Boss and Miniboss the optional parameters gravity and terminal fall velocity with the ranges, units, defaults, and validation of Requirement 24, criterion 21 (defaults: the Gravity and the terminal fall velocity of the physics file), and THE Engine SHALL use them wherever the Engine applies gravity to the Boss or Miniboss, which is whenever the Boss or Miniboss moves as an Enemy_Archetype of the Movement_Class grounded (an Enemy_Archetype that a Miniboss references, an Enemy_Archetype used as a building block, or the head of a Segmented Boss), and SHALL pass them to a Custom_Boss_Archetype through the public C header; a Boss_Archetype that applies no gravity ignores them.

---

### Requirement 34: Phase_Runner and Duelist Boss_Archetypes

**User Story:** As a game designer, I want a phase-based Boss and a telegraphed duel Boss, so that I can build encounters that change over time or follow a readable rhythm.

In this requirement, speeds are stated in sixteenths of a pixel per frame ("1/16 px/frame") and times in frames. Frame counts start at 0 on the frame in which the Boss spawns.

#### Acceptance Criteria

1. THE Phase_Runner SHALL take the parameter phase list (required, 1 to 8 entries), in which each entry has a Health threshold (1 to the Boss's Health), an attack pattern selection (the name of an Enemy_Archetype together with that Enemy_Archetype's parameters, or none, default none), and a movement speed (0 to 64 in 1/16 px/frame, default 16).
2. IF the first entry of a Phase_Runner phase list has a Health threshold other than the Boss's Health, or the Health thresholds of the entries are not in strictly descending order, THEN THE Build_Tool SHALL emit a Config_Error naming the Boss file, the phase entry, and the Health threshold field.
3. WHILE a Phase_Runner Boss is in a phase, THE Phase_Runner SHALL execute the attack pattern of the phase as specified in Requirement 33, criteria 7 and 8, and SHALL move at the movement speed of the phase.
4. WHEN the Health of a Phase_Runner Boss falls to or below the Health threshold of the next phase, THE Phase_Runner SHALL change to that phase's configured attack pattern and movement speed on the same frame, and SHALL start no phase earlier in the list than the current phase.
5. THE Duelist SHALL take the parameters telegraph frames (10 to 120, default 40), recovery frames (10 to 120, default 30), and attack patterns (required, 1 to 8 entries), in which each entry has an attack selection (the name of an Enemy_Archetype together with its parameters, or the name of a projectile definition) and an attack duration (1 to 255, default 20).
6. WHILE a Duelist Boss is active, THE Duelist SHALL remain at its spawn position, SHALL face the Player, and SHALL repeat the sequence of telegraph, attack, and recovery on a fixed rhythm, using the entries of the attack patterns in declaration order and wrapping to the first entry after the last.
7. WHEN a telegraph starts, THE Duelist SHALL play the Animation named telegraph of the Boss's Sprite_Definition for exactly the telegraph frames, and SHALL then start the attack of the next entry.
8. WHEN an attack ends, THE Duelist SHALL remain stationary for exactly the recovery frames and SHALL then start the next telegraph.
9. THE Duelist SHALL draw no value from Enemy_Random to choose the timing or the selection of an attack.
10. WHILE a Duelist Boss is in its recovery frames, THE Duelist SHALL set the Boss_Vulnerable_Flag, and WHILE the Duelist Boss is in its telegraph or attack frames, THE Duelist SHALL clear the Boss_Vulnerable_Flag (assumption stated for review).
11. IF the Sprite_Definition of a Duelist Boss defines no Animation named telegraph, THEN THE Build_Tool SHALL emit a Config_Error naming the Boss file and the sprite reference.
12. FOR ALL Duelist Bosses, the number of frames between the start of a telegraph and the start of the following attack SHALL equal the telegraph frames, and the number of frames from the start of one telegraph to the start of the next SHALL equal the telegraph frames plus the attack duration of the attack plus the recovery frames (invariant property).

---

### Requirement 35: Arena_Hazard and Weak_Point Boss_Archetypes

**User Story:** As a game designer, I want a Boss whose Room attacks the Player and a Boss that can be hurt only at a weak point, so that I can build environmental and puzzle-style encounters.

In this requirement, speeds are stated in sixteenths of a pixel per frame ("1/16 px/frame"), distances in pixels, and times in frames. A "hit" is a Player projectile or an area-damage detonation that overlaps the bounding box of a Boss or a Weak_Point_Box. Frame counts start at 0 on the frame in which the Boss spawns.

#### Acceptance Criteria

1. THE Arena_Hazard SHALL take the parameters hazard type (required: falling_debris, rising_floor, or platform_removal), interval (30 to 255 frames, default 90), active duration (15 to 255 frames, default 60), and pattern (1 to 8 Hazard_Marker indices, default every Hazard_Marker of the Room in ascending index order).
2. WHILE an Arena_Hazard Boss is active, THE Arena_Hazard Boss SHALL remain at its spawn position and SHALL accept hits at all times (assumption stated for review).
3. WHEN the interval has elapsed since the spawn of an Arena_Hazard Boss or since the previous hazard activation, THE Arena_Hazard SHALL activate one hazard at the next Hazard_Marker of the pattern, cycling to the first entry after the last.
4. WHEN a falling_debris hazard activates, THE Arena_Hazard SHALL create a debris object at the Hazard_Marker that falls at the terminal fall velocity, deals the Boss's contact damage to the Player on contact, and is removed on reaching a solid Metatile, drawing its Sprites from the enemy projectiles category of the Sprite_Budget.
5. WHEN a rising_floor hazard activates, THE Arena_Hazard SHALL set the collision type of the Metatiles within the Hazard_Marker region to hazard for the active duration and SHALL then restore the original collision type and Metatile of each of those Metatiles.
6. WHEN a platform_removal hazard activates, THE Arena_Hazard SHALL set the collision type of the platform Metatiles within the Hazard_Marker region to empty for the active duration and SHALL then restore the original collision type and Metatile of each of those Metatiles.
7. WHEN a Room unloads, THE Engine SHALL discard every Arena_Hazard Metatile change, so that the Room loads with its original Metatile_Map.
8. IF the active duration of an Arena_Hazard Boss exceeds its interval, the pattern names a Hazard_Marker index that the Room's Tiled_Map does not define, or the Room's Tiled_Map defines no Hazard_Marker, THEN THE Build_Tool SHALL emit a Config_Error naming the Boss file, the field, and the Room.
9. FOR ALL frames of an Arena_Hazard encounter, THE Arena_Hazard SHALL have at most one active hazard (invariant property).
10. THE Weak_Point SHALL take the parameters weak point offset x (-64 to 64 pixels, default 0), weak point offset y (-64 to 64 pixels, default -16), weak point size (8 to 32 pixels, default 16), exposed duration (15 to 255 frames, default 60), cycle length (30 to 255 frames, default 180), and speed (0 to 64 in 1/16 px/frame, default 0), where speed 0 keeps the Boss at its spawn position and any other speed moves the Boss as a Patrol Enemy at that speed.
11. IF the cycle length of a Weak_Point Boss is not greater than its exposed duration, THEN THE Build_Tool SHALL emit a Config_Error naming the Boss file, the cycle length field, and the exposed duration field.
12. WHILE the Weak_Point Boss is active, THE Weak_Point SHALL place the Weak_Point_Box, a square of the weak point size, at the Boss's position plus the weak point offset, and SHALL expose the Weak_Point_Box on every frame f for which (f modulo cycle length) is at least the cycle length minus the exposed duration.
13. WHILE the Weak_Point_Box is exposed, THE Weak_Point SHALL set the Boss_Vulnerable_Flag and SHALL reduce the Boss's Health by the damage of each hit that overlaps the Weak_Point_Box; WHILE the Weak_Point_Box is not exposed, THE Weak_Point SHALL clear the Boss_Vulnerable_Flag.
14. WHEN a hit lands outside the exposed Weak_Point_Box, or lands while the Weak_Point_Box is not exposed, THE Weak_Point SHALL reject the hit with the deflect feedback of Requirement 32, criterion 8.
15. FOR ALL sequences of hits, the Health of a Weak_Point Boss SHALL decrease only on frames in which the Weak_Point_Box is exposed and the hit overlaps the Weak_Point_Box, and the Health after a sequence of hits that all land outside the exposed Weak_Point_Box SHALL equal the Health before the sequence (invariant property).

---

### Requirement 36: Segmented and Summoner Boss_Archetypes

**User Story:** As a game designer, I want a multi-part Boss and a Boss that summons Minions, so that I can build encounters with several targets or with waves of helpers.

In this requirement, speeds are stated in sixteenths of a pixel per frame ("1/16 px/frame"), distances in pixels, and times in frames. A "hit" is a Player projectile or an area-damage detonation that overlaps the bounding box of a Boss or a Boss_Part. Frame counts start at 0 on the frame in which the Boss spawns.

#### Acceptance Criteria

1. THE Segmented SHALL take the parameters part count (2 to 6, default 4), part spacing (8 to 32 pixels, default 16), follow lag (1 to 8 frames, default 4), and speed (0 to 64 in 1/16 px/frame, default 16), and SHALL use the Boss's sprite reference as the metasprite of one Boss_Part.
2. WHEN a Segmented Boss spawns, THE Segmented SHALL create the number of Boss_Parts given by the part count, each with the Boss's Health, with Boss_Part index 0 as the head at the spawn position and each following Boss_Part spaced by the part spacing behind the Boss_Part before it.
3. WHILE a Segmented Boss is active, THE Segmented SHALL move the head as a Patrol Enemy at the speed, and SHALL place Boss_Part i at the position that the head occupied i multiplied by the follow lag frames earlier.
4. WHEN a hit lands on a Boss_Part, THE Segmented SHALL reduce the Health of that Boss_Part only; WHEN the Health of a Boss_Part reaches zero, THE Segmented SHALL remove that Boss_Part with the defeat animation and SHALL keep the remaining Boss_Parts moving as specified in criterion 3.
5. WHEN the Player collides with a Boss_Part, THE Engine SHALL reduce the Player's Health by the Boss's contact damage.
6. WHEN the Health of every Boss_Part of a Segmented Boss is zero, THE Segmented SHALL defeat the Boss on the same frame, as specified in Requirement 32, criterion 3.
7. WHILE a Segmented Boss is active, THE HUD SHALL display the Boss Health bar as the sum of the Health of the remaining Boss_Parts relative to the part count multiplied by the Boss's Health.
8. IF the part count multiplied by the Sprite count of the Boss's sprite reference exceeds the Bosses category value of the Sprite_Budget, THEN THE Build_Tool SHALL emit a Config_Error naming the Boss file, the part count field, the sprite reference, and the Bosses Sprite_Budget field.
9. FOR ALL Segmented Bosses, the Boss SHALL be defeated if and only if the Health of every Boss_Part is zero (invariant property).
10. THE Summoner SHALL take the parameters minion Enemy (required, the name of an Enemy definition), count (1 to 8, default 3), and spawn interval (30 to 255 frames, default 120), and the Summoner Boss SHALL remain at its spawn position.
11. WHEN the spawn interval has elapsed since the spawn of a Summoner Boss, or since the removal of the last Minion of the previous wave, THE Summoner SHALL start a wave of the number of Minions given by the count, each created at the Boss's position as an Enemy of the minion Enemy definition.
12. WHILE a Minion of a Summoner Boss is active or pending creation, THE Summoner SHALL clear the Boss_Vulnerable_Flag, and WHILE no Minion is active or pending creation, THE Summoner SHALL set the Boss_Vulnerable_Flag.
13. WHEN a hit lands while the Boss_Vulnerable_Flag of a Summoner Boss is clear, THE Summoner SHALL reject the hit with the deflect feedback of Requirement 32, criterion 8.
14. THE Engine SHALL count each active Minion against Max_Active_Enemies and against the Enemies category of the Sprite_Budget, and SHALL give each Minion an Enemy_Pool entry.
15. WHEN a Minion is pending creation and the number of active Enemies equals Max_Active_Enemies, or the Enemies category of the Sprite_Budget has fewer free OAM entries than the Sprite count of the minion Enemy definition, THE Summoner SHALL defer the creation of that Minion and retry on each following frame, and the pending Minion SHALL count as a remaining Minion.
16. THE Engine SHALL exempt each Minion from despawn through the Despawn_Margin, SHALL treat each Minion as no Enemy_Placement (a defeated Minion does not respawn), and SHALL roll the drop settings of each defeated Minion as specified in Requirement 42, criterion 1.
17. WHEN a Summoner Boss is defeated, THE Engine SHALL remove every active and pending Minion without rolling their drop settings.
18. IF the count of a Summoner Boss exceeds Max_Active_Enemies, THEN THE Build_Tool SHALL emit a warning naming the Boss file, the count field, and Max_Active_Enemies, and IF the product of the Sprite count of the minion Enemy definition and Max_Active_Enemies exceeds the Enemies category value of the Sprite_Budget, THEN THE Build_Tool SHALL emit the Config_Error of Requirement 30, criterion 5.
19. FOR ALL frames of a Summoner encounter, the number of active Enemies, including Minions, SHALL be at most Max_Active_Enemies, and a Summoner Boss SHALL accept a hit if and only if no Minion is active or pending (invariant property).
20. IF the part count minus 1, multiplied by the follow lag of a Segmented Boss, exceeds 24 frames, THEN THE Build_Tool SHALL emit a Config_Error naming the Boss file, the part count field, and the follow lag field, so that the head position history of the Segmented Boss fits the Boss_State limit of Requirement 37, criterion 1.

---

### Requirement 37: Game-Defined Custom Boss_Archetypes

**User Story:** As a game developer, I want to add Boss_Archetypes of my own in C and use them from Boss and Miniboss definitions like built-ins, so that my game can have Boss behavior the Engine does not provide, without forking the Engine.

#### Acceptance Criteria

1. THE Engine SHALL define the Boss_Archetype_Interface in its public C header and document it, consisting of an init function called once when a Boss or Miniboss of the archetype spawns, an update function called once per gameplay frame while the Boss or Miniboss is not suspended by a Hit_Reaction, an on-hit function called once for each hit that damages the Boss or Miniboss and does not defeat it, and a Boss_State size declaration of 0 to 32 bytes.
2. THE Game_Project SHALL register each Custom_Boss_Archetype in the boss section of the Archetypes_File in the Game_Config directory, giving the archetype's unique name (1 to 32 characters of lowercase letters, digits, and underscores, beginning with a letter), its declared parameters, its Boss_State size, and the C function names of its init, update, and on-hit functions.
3. THE Archetypes_File SHALL declare each parameter of a Custom_Boss_Archetype as specified in Requirement 28, criterion 3, with at most 8 parameters per archetype, each stored in one byte.
4. THE Engine SHALL support the six Built_In_Boss_Archetypes and at least 8 Custom_Boss_Archetypes per Game_Project, with a documented maximum of 14 Boss_Archetypes in total (6 built-in and up to 8 custom), a separate documented maximum of 24 Enemy_Archetypes in total (8 built-in and up to 16 custom) as specified in Requirement 28, criterion 4, and therefore a documented combined maximum of 38 Archetypes of the two kinds, which raises the combined maximum from the 24 Enemy_Archetypes of Requirement 28.
5. IF a Game_Project registers more than 8 Custom_Boss_Archetypes, THEN THE Build_Tool SHALL emit a Config_Error naming the Archetypes_File, the count, and the maximum of 8.
6. IF the name of a Custom_Boss_Archetype equals the name of a Built_In_Boss_Archetype, a Built_In_Enemy_Archetype, or a Custom_Enemy_Archetype, THEN THE Build_Tool SHALL emit a Config_Error naming the Archetypes_File, the name, and the collision.
7. IF two Custom_Boss_Archetypes share one name, THEN THE Build_Tool SHALL emit a Config_Error as specified in Requirement 4, criterion 5.
8. IF the hook sources do not define a C function named in the boss section of the Archetypes_File, THEN THE Build_Tool SHALL emit a Config_Error naming the Archetypes_File, the archetype name, the function role (init, update, or on-hit), and the function name, consistent with Requirement 8, criterion 8.
9. IF a boss section entry has a state size outside 0 to 32, a parameter whose default lies outside its minimum and maximum, a minimum greater than its maximum, a required parameter that also declares a default, an unsupported type, or a duplicate parameter name, THEN THE Build_Tool SHALL emit a Config_Error naming the Archetypes_File, the archetype name, and the field.
10. THE Game_Config Boss definitions and Miniboss definitions SHALL reference a Custom_Boss_Archetype by its registered name exactly as they reference a Built_In_Boss_Archetype, with the shared Boss parameters of Requirement 33, criterion 1 and the declared parameters.
11. WHEN a Boss definition or Miniboss definition references a Custom_Boss_Archetype, THE Build_Tool SHALL validate required and optional parameters, apply defaults, and emit Config_Errors naming file and field as specified in Requirement 33, criterion 5.
12. THE Content_Pipeline SHALL assign each Boss_Archetype an index in a Boss_Archetype index space that is separate from the Enemy_Archetype index space, with the six built-in indices first and each Custom_Boss_Archetype after them in order of declaration in the boss section, and SHALL resolve each Boss definition's and Miniboss definition's Boss_Archetype name to that index as specified in Requirement 5, criterion 7.
13. THE Engine SHALL place the code of each Custom_Boss_Archetype in the Game_Project's hook code bank, SHALL select that bank before calling the archetype's functions, and SHALL restore the previous bank after each call returns, with the calling constraints of Requirement 28, criterion 15 and the bank capacity check of Requirement 28, criterion 16.
14. THE Engine SHALL give Custom_Boss_Archetype functions access to Engine state only through the public C header specified in Requirement 8, criterion 10, including access to Enemy_Random, projectile creation, the Collision_System, the Player position, and functions that set and clear the Boss_Vulnerable_Flag of the Boss_Slot.
15. WHILE a Boss or Miniboss uses a Custom_Boss_Archetype, THE Engine SHALL apply to the Boss or Miniboss the shared Boss parameters of Requirement 33, the Hit_Reaction rules of Requirement 26, the hit rejection rule of Requirement 32, criterion 8, the Bosses category of the Sprite_Budget, and the Boss rotation exemption setting of Requirement 30, exactly as for a Built_In_Boss_Archetype.
16. WHEN a Custom_Boss_Archetype fires a projectile through the public C header, THE Engine SHALL apply the enemy projectile rule of Requirement 27, criterion 2.
17. THE Build_Tool SHALL include the Boss_State size of each Custom_Boss_Archetype referenced by a Boss definition or Miniboss definition in the Boss_Slot RAM and RAM checks of Requirement 6, criteria 25 and 27.
18. THE Engine documentation SHALL include the Boss_Archetype_Interface, the boss section Schema of the Archetypes_File, the bank and callable constraints of criteria 13 and 14, and a worked example of a Custom_Boss_Archetype with its Archetypes_File entry and C source.
19. FOR ALL valid Archetypes_Files, including a boss section, parsing, then writing back to YAML, then parsing SHALL produce an equivalent data structure (round-trip property).
20. FOR ALL Boss_Slot states in which the Boss_Vulnerable_Flag is clear, a hit SHALL leave the Health of the Boss or Miniboss unchanged, and FOR ALL Boss_Slot states in which the Boss_Vulnerable_Flag is set, a hit SHALL reduce the Health by the hit damage (invariant property).

---

### Requirement 38: Minibosses

**User Story:** As a game designer, I want Minibosses that wait in Rooms, typically at the far end of a longer Room, so that I can place tough encounters between the Area Bosses without spending an Area progression point.

#### Acceptance Criteria

1. THE Game_Config SHALL define each Miniboss in a Minibosses file with a unique name, an archetype reference naming any Enemy_Archetype or Boss_Archetype (built-in or custom) together with the parameters of that archetype, Health (required, 1 to 255), contact damage (required, 0 to 255), a sprite reference (required), and the Hit_Reaction settings of Requirement 26 with the default none.
2. THE Game_Config SHALL define for each Miniboss a Health bar setting (none or small, default small), an optional title card string with a duration (1 to 255 frames, default 120), an optional music reference, a seal-exits flag (boolean, default TRUE), an optional reward Item, and an optional Reward_Position.
3. WHERE a Miniboss definition references an Enemy_Archetype, THE Game_Config SHALL define the Shared_Enemy_Parameters of Requirement 24 for the Miniboss, and THE Engine SHALL execute the Enemy_Archetype in the Boss_Slot as specified in Requirement 33, criterion 8, without an Enemy_Pool entry and without counting the Miniboss against Max_Active_Enemies.
4. THE Tiled_Map SHALL place a Miniboss with a Miniboss placement that names the Miniboss and gives its position, and each Room SHALL hold at most one placement of a Boss or Miniboss.
5. IF a Room's Tiled_Map holds more than one placement of Bosses and Minibosses combined, THEN THE Build_Tool SHALL emit a Config_Error naming the Room and the placement count.
6. WHERE the seal-exits flag of a Miniboss is TRUE, WHEN the Miniboss is not defeated and its hitbox first overlaps the Camera_View after the Room loads, THE Engine SHALL seal the Room's exits as specified in Requirement 32, criterion 2 and Requirement 11, criterion 10, and begin the Miniboss music WHERE one is defined, and WHEN the Miniboss is defeated, THE Engine SHALL unseal the Room's exits; WHILE the Miniboss has not appeared on screen, THE Engine SHALL hold it inactive, with no update and no contact damage.
7. WHERE the seal-exits flag of a Miniboss is FALSE, THE Engine SHALL leave the Room's exits unsealed during the encounter.
8. WHERE a Miniboss defines no title card string, THE Engine SHALL display no title card; WHERE a Miniboss defines a title card string, THE Engine SHALL display the string for the configured duration the first time the Player enters the Room, before the encounter begins.
9. WHERE a Miniboss defines a music reference, WHEN the Player enters the Room while the Miniboss is not defeated, THE Engine SHALL switch to that music track within one frame, and WHEN the Miniboss is defeated, THE Engine SHALL stop that music track and resume the Area's music track; WHERE a Miniboss defines no music reference, THE Engine SHALL continue the Area's music track.
10. WHERE the Health bar setting of a Miniboss is small and the HUD layout defines a Miniboss Health bar element, WHILE the Miniboss encounter is active, THE HUD SHALL display that element at the position defined in the HUD layout; WHERE the Health bar setting is none, THE HUD SHALL display no Miniboss Health bar.
11. IF the Health bar setting of a Miniboss is small and the HUD layout defines no Miniboss Health bar element, THEN THE Build_Tool SHALL emit a Config_Error naming the Minibosses file, the Health bar field, and the HUD file.
12. WHEN a Miniboss is defeated, THE Engine SHALL perform the defeat sequence of Requirement 32, criterion 3, with the Boss defeat sound effect, the unsealing of the Room's exits of criterion 6, and the music resumption of criterion 9, and, WHERE the Miniboss defines a reward Item, SHALL create the reward Item as a Miniboss reward at the Reward_Position as specified in Requirement 43.
13. THE Engine SHALL apply to each Miniboss every rule that Requirement 32 states for a Boss, except the title card, music, Health bar, and exit sealing rules that criteria 6 to 10 replace, and SHALL apply to each Miniboss the rules that Requirement 14, criterion 12 and Requirement 29, criterion 15 state for a Boss.
14. THE Build_Tool SHALL include the Miniboss count in the combined Boss and Miniboss count of Requirement 6, criteria 13 and 17, SHALL share the Defeated_Flag index assignment of Requirement 6, criterion 24, and SHALL share the Defeated_Flag limit of 32.
15. IF a Miniboss definition references an Enemy_Archetype or Boss_Archetype that no definition provides, THEN THE Build_Tool SHALL emit a Config_Error as specified in Requirement 4, criterion 4.
16. IF a Miniboss definition omits a required parameter of its archetype, supplies a parameter that the archetype does not declare, or supplies an out-of-range value, THEN THE Build_Tool SHALL emit a Config_Error naming the Minibosses file and the field path, as specified in Requirement 7, criteria 7 and 8.
17. IF a Miniboss shares a name with a Boss or with another Miniboss, THEN THE Build_Tool SHALL emit a Config_Error naming both files and the duplicated name.
18. FOR ALL Minibosses whose seal-exits flag is TRUE, the Room's exits SHALL be sealed if and only if the Miniboss has appeared on screen and is not defeated (invariant property).

