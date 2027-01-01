# Engine, Game_Project, Build, and Platform Constraints

Part of the NES Adventure Engine requirements. Terms are defined in [00-introduction-and-glossary.md](00-introduction-and-glossary.md).

### Requirement 1: Engine and Game_Project Separation

**User Story:** As an engine developer, I want the Engine to contain no game-specific content, so that I can build many different Metroidvania games from the same Engine.

#### Acceptance Criteria

1. THE Engine SHALL contain no theme, Ability name, Enemy name, Boss name, Area name, Room layout, Item value, music assignment, sound-effect assignment, HUD layout, text string, or Starting_State value specific to a single game.
2. THE Engine SHALL obtain every game-specific value from ROM_Data_Tables generated from a Game_Project.
3. WHEN a Game_Project is replaced by a different Game_Project, THE Build_Tool SHALL produce a ROM for the different game without any modification to Engine source files.
4. THE repository SHALL store Engine source files, Build_Tool source files, and Game_Projects in separate top-level directories.
5. WHEN the Build_Tool builds a Game_Project, THE Build_Tool SHALL leave the Engine directory and all other Game_Project directories unmodified.
6. THE Engine SHALL document, in a developer guide stored in the repository, every Game_Config file, field, and Archetype that the Engine consumes.

---

### Requirement 2: Game_Project Layout and Build

**User Story:** As a game developer, I want a defined project layout and a single build command, so that I can create and build a new game on the Engine without learning Engine internals.

#### Acceptance Criteria

1. THE Game_Project SHALL use a defined directory layout containing a Game_Config directory, a maps directory, a graphics directory, an audio directory, and a hooks directory.
2. THE Engine SHALL provide a template Game_Project containing the minimum Game_Config files and assets needed to build a ROM that boots to a playable Room.
3. WHEN a developer runs the single documented build command with a Game_Project path, THE Build_Tool SHALL validate the Game_Project, run the Content_Pipeline, compile the Engine and Game_Hooks with cc65, and write one iNES-format .nes ROM file.
4. WHEN the build command is run twice on unchanged inputs, THE Build_Tool SHALL produce byte-identical .nes ROM files.
5. WHEN the build command is run with the path of a second Game_Project, THE Build_Tool SHALL build that Game_Project against the same Engine source files.
6. WHEN a build stage fails, THE Build_Tool SHALL stop, print the stage name and the failure reason, and exit with a non-zero status code.
7. THE Build_Tool SHALL write all generated files to a per-Game_Project build output directory outside the Engine and Game_Config directories.
8. WHEN a build succeeds, THE Build_Tool SHALL print the Limit_Report.
9. THE Build_Tool SHALL be implemented in Python 3.11 or later and SHALL pin the versions of cc65 and FamiStudio that it uses, and SHALL print these versions in the Limit_Report.
10. THE Engine SHALL make every Engine feature available to every Game_Project: THE single build command (`nesbuild build <project>`, with no option) SHALL build the game ROM and SHALL include a feature in it WHEN the Game_Config or the content of the Game_Project uses it (a key, a Room placement, a song that needs it), and SHALL NOT require a build option or a ROM-specific build symbol to turn a feature on.
11. THE Build_Tool SHALL offer build options for harness and test ROMs only (for example `--viewer`, `--tour`, `--arena`, the probes), and no build option SHALL be needed to build a game. WHEN a task adds a feature to a test ROM, THE task SHALL also make it available in the game build, enabled by configuration or content, before the task group is done, or SHALL name the later task that does so in tasks.md.

---

### Requirement 3: Game_Config File Formats

**User Story:** As a game designer, I want to define my game in human-editable text files and standard map-editor files, so that I can change content without writing C code.

#### Acceptance Criteria

1. THE Game_Config SHALL be written in YAML files encoded as UTF-8 text.
2. THE Game_Config SHALL define, in separate files, the game metadata, Starting_State, physics parameters, Abilities, weapons, projectiles, sprites, Enemies, Bosses, Items, Areas, Room connections, HUD layout, audio assignments, and text strings.
3. THE Game_Project SHALL provide each Room's layout as a Tiled_Map in Tiled JSON format.
4. THE Build_Tool SHALL read the Room_Type, dimensions, Metatile layer, entity placements (Enemies, Bosses, Items, Checkpoints, Ability_Gates, Hazard_Markers, Grapple_Points), doorways, and entry positions of each Room from the Tiled_Map.
5. THE Game_Project SHALL provide Tile graphics as indexed-color PNG files and music and sound effects as FamiStudio text exports (Requirement 46, criterion 8).
6. THE Engine's documentation SHALL include one Schema file for each Game_Config file type.
7. FOR ALL valid Game_Config files, parsing, then writing back to YAML, then parsing SHALL produce an equivalent data structure (round-trip property).
8. FOR ALL valid Tiled_Maps, the Build_Tool's reading of the Room_Header and Metatile_Map, then writing back to Tiled JSON, then reading again SHALL produce an equivalent Room_Header and Metatile_Map (round-trip property).
9. THE Game_Config SHALL define every drawable object of the game (the Player, Enemies, Bosses, Items, projectiles, and effects) as a Sprite_Definition in the file `sprites.yaml`, with a unique name, the path of a sprite sheet PNG, the frame width and frame height in Tiles (each 1 to 8), the frame count (1 to 64), the origin offset in pixels from the top-left corner of a frame to the object's position, one Sprite_Palette index (0 to 3), a CHR placement of shared or area, a hitbox (width and height 1 to 64 pixels, horizontal and vertical offset of -64 to 64 pixels from the origin; the hitbox of the Sprite_Definition that `player_sprite` names is the Player_Hitbox and has a width of 4 to 16 pixels, a height of 8 to 32 pixels, a horizontal offset of 0 to 16 pixels, and a vertical offset of 0 to 32 pixels), and one or more Animations.
10. THE Game_Config SHALL define each Animation of a Sprite_Definition with a name that is unique within the Sprite_Definition, 1 to 32 steps in which each step has a frame index and a duration of 1 to 255 frames, and a loop flag (default true), WHERE a looping Animation SHALL restart at its first step after its last step and a non-looping Animation SHALL hold its last step; THE Build_Tool SHALL emit a Config_Error naming `sprites.yaml`, the Sprite_Definition, and the field IF a Sprite_Definition has no Animation named idle or a step names a frame index that the Sprite_Definition does not have.
11. THE Game_Config SHALL name the Sprite_Reference of the Player in the field `player_sprite` of `game.yaml`, and THE Engine SHALL play the Player Animation named idle, walk, jump, fall, land, climb, hurt, death, or swing for the matching Player_State and Player_State_Flags (land as specified in Requirement 16, criterion 9), and SHALL play the Animation idle WHERE the Player's Sprite_Definition does not define the Animation that the Player_State calls for; THE Engine documentation SHALL list the Animation name that each Player_State selects.
12. THE Game_Config SHALL hold in every sprite reference field (of Enemy, Boss, Item, Weapon, and projectile definitions and of `game.yaml`) the name of a Sprite_Definition, and THE Engine SHALL play the Animations idle, walk, attack, hurt, and death of an Enemy or Boss for its Lifecycle_State and Behavior_State, playing idle WHERE the Sprite_Definition does not define one; IF a sprite reference names no Sprite_Definition, THEN THE Build_Tool SHALL emit a Config_Error naming the Game_Config file, the field, and the name.
13. THE Game_Project SHALL provide each sprite sheet as an indexed-color PNG that holds the frames of its Sprite_Definition in one row from left to right, with a width of the frame width multiplied by 8 multiplied by the frame count and a height of the frame height multiplied by 8, in which every pixel uses color index 0 to 3; IF a PNG breaks this rule, THEN THE Build_Tool SHALL emit a Config_Error naming the PNG, the Sprite_Definition, and the frame, Tile column, and Tile row of the first offending Tile.
14. THE Game_Config SHALL define, in `areas.yaml`, for each Area one backdrop color, three background palettes (indices 0 to 2, because background palette 3 is reserved for the HUD_Band by Requirement 45, criterion 12), and four Sprite_Palettes, each palette holding three NES color values of 0 to 63; IF a color value lies outside 0 to 63, THEN THE Build_Tool SHALL emit a Config_Error naming `areas.yaml`, the Area, the palette, and the value.
15. THE Engine SHALL use the hitbox of an object's Sprite_Definition as the bounding box of that Enemy, Boss, Item, or projectile in every rule that names its bounding box or its overlap with another box, SHALL mirror the hitbox about the object's position with the sprite WHEN the object faces left, and SHALL use the Player_Hitbox for the Player; IF a hitbox is missing or lies outside the ranges of criterion 9, THEN THE Build_Tool SHALL emit a Config_Error naming `sprites.yaml`, the Sprite_Definition, and the field.

---

### Requirement 4: Validation and Error Reporting

**User Story:** As a game designer, I want clear errors when my configuration is wrong, so that I can fix mistakes quickly.

#### Acceptance Criteria

1. WHEN the Build_Tool starts a build, THE Build_Tool SHALL validate every Game_Config file against its Schema before running the Content_Pipeline.
2. IF a Game_Config file violates its Schema, THEN THE Build_Tool SHALL emit a Config_Error naming the file path, the field path, the expected type or range, and the value found.
3. IF a Game_Config or Tiled_Map file is not syntactically valid, THEN THE Build_Tool SHALL emit a Config_Error naming the file path and the line number of the syntax error.
4. IF a Game_Config record references an identifier (Ability_ID, Enemy, Boss, Item, Area, Room, Doorway destination, weapon, Archetype, sound, or music name) that no definition provides, THEN THE Build_Tool SHALL emit a Config_Error naming the referencing file, the referencing field, and the missing identifier.
5. IF two definitions of the same kind share one identifier, THEN THE Build_Tool SHALL emit a Config_Error naming both files and the duplicated identifier.
6. IF a Metatile_Map contains an index outside the Metatile_Table range, THEN THE Build_Tool SHALL emit a Config_Error identifying the Room and map offset.
7. IF a Room's dimensions fall outside the range defined for its Room_Type, THEN THE Build_Tool SHALL emit a Config_Error naming the Room, the Room_Type, and the permitted range.
8. IF a Room is not reachable from the Starting_State Room when all Abilities are held, THEN THE Build_Tool SHALL emit a Config_Error naming the unreachable Room.
9. IF an Ability_Gate in any Room within the region that Requirement 39, criterion 13 finds reachable from the Starting_State Room requires an Ability that no reachable Item grants, THEN THE Build_Tool SHALL emit a Config_Error naming the Ability_Gate and the Ability_ID.
10. WHEN the Build_Tool finds multiple Config_Errors, THE Build_Tool SHALL report all Config_Errors found in the validation stage before exiting with a non-zero status code.
11. WHEN validation completes with no Config_Errors, THE Build_Tool SHALL proceed to the Content_Pipeline.
12. IF a Config_Error exists, THEN THE Build_Tool SHALL write no .nes ROM file.

---

### Requirement 5: Deterministic Conversion to ROM Data

**User Story:** As an engine developer, I want configs converted to ROM tables at build time, so that the NES spends no CPU or RAM parsing text.

#### Acceptance Criteria

1. THE Content_Pipeline SHALL convert every validated Game_Config record into a ROM_Data_Table.
2. THE Engine SHALL read game content only from ROM_Data_Tables and contain no text parser for Game_Config, YAML, JSON, or Tiled files.
3. WHEN the Content_Pipeline runs twice on identical Game_Project inputs, THE Content_Pipeline SHALL produce byte-identical ROM_Data_Tables independent of file-system ordering, host operating system, and build time.
4. THE Content_Pipeline SHALL convert each Tiled_Map into a Room_Header and a Metatile_Map stored in ROM.
5. THE Content_Pipeline SHALL convert Tile graphics PNG files into CHR data and assign each Area its CHR bank and palette set.
6. THE Content_Pipeline SHALL convert audio files into the Engine's sound-engine data format.
7. THE Content_Pipeline SHALL convert the Abilities, Enemies, Bosses, Items, weapons, HUD layout, text strings, and Starting_State into ROM_Data_Tables, with Archetype names resolved to Archetype indices.
8. THE Content_Pipeline SHALL assign each Ability, Enemy, Boss, Item, Area, and Room a numeric index in order of its declaration in Game_Config.
9. THE Content_Pipeline SHALL emit a human-readable map file listing each ROM_Data_Table name, its PRG bank, its address, and its size in bytes.
10. FOR ALL valid Game_Projects, decoding each generated ROM_Data_Table SHALL return the values of the originating Game_Config record (round-trip property).
11. THE Content_Pipeline SHALL convert every pixel of a Tile graphics PNG and of a sprite sheet PNG to a 2-bit Tile pixel by its PNG color index (0 is the transparent or backdrop color, 1 to 3 select the three colors of the palette that the Tile uses), and SHALL derive no NES color from the RGB values of a PNG; the NES colors come only from the palettes of Requirement 3, criterion 14.
12. THE Content_Pipeline SHALL convert each Sprite_Definition into CHR Tiles and one `sprite_table` entry that holds the Sprite count, for each frame the Tile index and the x and y offset from the origin of each Sprite, the Sprite_Palette index, and the steps and loop flag of each Animation.
13. THE Build_Tool SHALL place the Tiles of each Sprite_Definition with the CHR placement shared in the Shared_Sprite_Bank, and the Tiles of each Sprite_Definition with the CHR placement area in the Area windows of every Area whose Rooms can display it (determined from the Rooms' placements, the Boss of each Room, and the Items, Minions, and projectiles that those definitions reference), storing identical Tiles once per bank; THE Build_Tool SHALL require the CHR placement shared for every Sprite_Definition that the Player, a Weapon, or an effect references; IF the Shared_Sprite_Bank holds more than 64 Tiles or the Area windows of an Area hold more than 192 Tiles, or a Sprite_Definition breaks the placement rule, THEN THE Build_Tool SHALL emit a Config_Error naming the Area or the Shared_Sprite_Bank, the Tile count, the limit, and the three Sprite_Definitions that use the most Tiles.
14. FOR ALL valid Sprite_Definitions, decoding the generated CHR Tiles and the `sprite_table` entry SHALL return the pixels, the Sprite offsets, and the Animation steps of the originating sprite sheet and `sprites.yaml` entry (round-trip property).

---

### Requirement 6: Build-Time Limit Checks

**User Story:** As a game developer, I want the build to tell me when my game exceeds NES limits, so that I find out at build time and not as crashes on hardware.

#### Acceptance Criteria

1. THE Engine documentation SHALL list every Engine_Limit and its value.
2. THE Engine SHALL support at least 256 Rooms, at least 16 Areas, at least 16 Abilities, at least 32 Enemy definitions, at least 16 Boss definitions, and at most 256 Metatile_Table entries per game.
3. THE Engine SHALL size the Ability_Mask to hold at least 16 bits and SHALL document the maximum Ability count as the Ability_Mask bit width. The Ability_Mask has 16 bits (Ability_ID 0 to 15), shared by Abilities, key items and the Abilities of Special_Items. The Reference_Game keeps some ids reserved (its removals); the Engine reserves none. IF 13B.1 needs more Ability_IDs than free bits, THE Ability_Mask MAY be widened to 24 or 32 bits (2 more bytes of RAM, the Save_Record and the HUD icons follow).
4. THE Build_Tool SHALL check each of the following against its Engine_Limit: total ROM size, PRG bank count, CHR bank count, Room count, Area count, Ability count, Enemy definition count, Boss definition count, Metatile_Table entry count, HUD element count, text string length, Placed_Item plus Boss reward count, and the Engine's statically allocated RAM total.
5. IF a Game_Project exceeds an Engine_Limit, THEN THE Build_Tool SHALL emit a Config_Error naming the limit, the maximum value, and the value used.
6. IF the Engine's statically allocated RAM plus the RAM sized by Game_Config values exceeds 2048 bytes, THEN THE Build_Tool SHALL emit a Config_Error naming the RAM total and the 2048-byte budget.
7. IF the linked PRG or CHR data exceeds the capacity of the selected MMC3 ROM size, THEN THE Build_Tool SHALL emit an error naming the bank that overflowed and the number of bytes over capacity.
8. IF the worst-case Sprite count per scanline of a Room, as defined in Requirement 30, criterion 18, exceeds 8 at any scanline, THEN THE Build_Tool SHALL emit a warning naming the Room, the scanline, the Camera position, and the Sprite count.
9. WHEN a build succeeds, THE Build_Tool SHALL include in the Limit_Report the used amount, the maximum amount, and the percentage used for each checked Engine_Limit.
10. THE Build_Tool SHALL compute the RAM used by the Enemy_Pool (Max_Active_Enemies multiplied by the per-Enemy entry size), the Spawn_Queue, the per-Enemy_Placement spawn-state flags, and the OAM_Shadow_Buffer, and SHALL include each of these amounts in the RAM total of criterion 6 and in the Limit_Report.
11. WHEN a build succeeds, THE Build_Tool SHALL include in the Limit_Report, for each Room, the worst-case Sprite count per scanline and the scanline and Camera position at which it occurs.
12. THE Build_Tool SHALL include 8 bytes for the Spawn_Queue and the RAM of the Drop lifetime and spawn-order state in the RAM total of criterion 6 and in the Limit_Report.
13. THE Engine SHALL support a documented maximum of 256 Placed_Items plus Boss rewards (Max_Flagged_Items) and a documented maximum of 32 Bosses (Max_Defeated_Flags), using one bit per Placed_Item or Boss reward in the Collected_Flags and one bit per Boss in the Defeated_Flags.
14. THE Build_Tool SHALL assign each Placed_Item, and each Boss reward a unique Flag_Index from 0 upward, in ascending order of Room index, then of placement order in the Room's Tiled_Map, with the Boss reward following the Placed_Items of the same Room, so that the same Game_Project inputs always yield the same Flag_Index values.
15. THE Build_Tool SHALL include the Flag_Bitfield (32 bytes for Collected_Flags and 4 bytes for Defeated_Flags, 36 bytes in total) in the RAM total of criterion 6, and SHALL report the Flag_Bitfield RAM, the Placed_Item plus Boss reward count, Max_Flagged_Items, the Boss count, and Max_Defeated_Flags in the Limit_Report.
16. IF a Game_Config defines more than 256 Placed_Items plus Boss rewards, THEN THE Build_Tool SHALL emit a Config_Error naming the count and the maximum of 256.
17. IF a Game_Config defines more than 32 Bosses, THEN THE Build_Tool SHALL emit a Config_Error naming the Boss count and the maximum of 32, consistent with criterion 2.
18. THE Build_Tool SHALL emit the Flag_Index of each Placed_Item and Boss reward in the map file of Requirement 5, criterion 9.
19. (Removed: saves were dropped from the project.)
20. THE Build_Tool SHALL compute the per-Enemy entry size of the Enemy_Pool in criterion 10 as the documented shared Enemy runtime field bytes plus the largest Archetype_State size among the Enemy_Archetypes that the Game_Project's Enemy definitions and Boss attack patterns reference, so that every Enemy_Pool entry has the same size.
21. THE Build_Tool SHALL include the 2 bytes of Enemy_Random state in the RAM total of criterion 6 and SHALL report the per-Enemy entry size, the Enemy_Pool RAM, and the Enemy_Random RAM in the Limit_Report.
22. IF the RAM total of criterion 6, computed with the Enemy_Pool RAM of criterion 20, exceeds 2048 bytes, THEN THE Build_Tool SHALL emit a Config_Error naming the Enemy_Pool RAM, the Enemy_Archetype whose Archetype_State size sets the per-Enemy entry size, the RAM total, and the 2048-byte budget.
23. THE Build_Tool SHALL check the Enemy_Archetype count (built-in plus custom) against the Engine_Limit of Requirement 28, criterion 4, and SHALL include the count in the Limit_Report.
24. THE Build_Tool SHALL assign each Boss a unique Defeated_Flag index from 0 upward, in ascending order of the index of the Room that holds the Boss placement, so that the same Game_Project inputs always yield the same Defeated_Flag index values, and SHALL emit each Defeated_Flag index in the map file of Requirement 5, criterion 9.
25. THE Build_Tool SHALL compute the Boss_Slot RAM as the documented shared Boss runtime field bytes plus the largest Boss_State size among the Boss_Archetypes that Boss definitions reference plus the largest Archetype_State size among the Enemy_Archetypes that Boss definitions use as building blocks, SHALL include the Boss_Slot RAM in the RAM total of criterion 6, and SHALL report the Boss_Slot RAM in the Limit_Report.
26. THE Build_Tool SHALL check the Boss_Archetype count (built-in plus custom) against the Engine_Limit of Requirement 37, criterion 4, and SHALL include the count in the Limit_Report.
27. IF the RAM total of criterion 6, computed with the Boss_Slot RAM of criterion 25, exceeds 2048 bytes, THEN THE Build_Tool SHALL emit a Config_Error naming the Boss_Slot RAM, the Boss_Archetype whose Boss_State size sets the Boss_Slot size, the RAM total, and the 2048-byte budget.
28. THE Build_Tool SHALL include the documented Player physics runtime RAM (Player_Position, velocity, Coyote_Time, Jump_Buffer, Drop_Through, Player_Knockback timer, and the State_Byte and Player_State_Flags) in the RAM total of criterion 6, and SHALL report the Player physics RAM in the Limit_Report.
29. THE Build_Tool SHALL check each Game_Config physics value against the supported ranges of Requirement 15, criterion 5, and SHALL check the derived full jump height against the limits of Requirement 15, criterion 10.
30. WHEN a build succeeds, THE Build_Tool SHALL print the Physics_Report of Requirement 15, criterion 11, together with the Limit_Report.
31. (Removed: saves were dropped from the project.)
32. THE Build_Tool SHALL include in the Limit_Report the unallocated RAM reserve in bytes and as a percentage of 2048 bytes, and IF the reserve is below 205 bytes, THEN THE Build_Tool SHALL emit a warning naming the reserve and the 205-byte target of Requirement 9, criterion 26.

33. THE Engine SHALL support at most 4 dynamic override regions per Room (Max_Overrides_Per_Room), covering Ability_Gates and Arena_Hazard regions, and THE Build_Tool SHALL emit a Config_Error naming the Room and the count WHEN a Room defines more than 4 override regions.
34. THE Build_Tool SHALL give each Metatile that lies in an override region a dedicated Metatile_Table entry that carries a dynamic flag, SHALL count these entries against the Metatile_Table limit of 256, and SHALL report their number in the Limit_Report.
35. (Removed: saves were dropped from the project.)
36. THE Build_Tool SHALL size the Enemy_Placement spawn-state flag array from the largest Enemy_Placement count of any Room in the Game_Project, SHALL include it in the RAM total of criterion 6, and SHALL report it in the Limit_Report.

---

### Requirement 7: Engine Behavior Archetypes

**User Story:** As a game designer, I want a documented library of behaviors that I can select and tune in config, so that I can design Enemies, projectiles, and Abilities without writing code.

#### Acceptance Criteria

1. THE Engine SHALL provide the Enemy_Archetypes patrol (walks a platform and reverses at edges and walls), shooter (fires a projectile at the Player within a configured range), and sine-wave flyer (flies in a sine-wave pattern across the Room and turns around at its ends), named Patrol, Shooter, and Sine_Flyer in Game_Config.
2. THE Engine SHALL provide exactly seven Built_In_Enemy_Archetypes, namely Patrol, Shooter, Sine_Flyer, Hopper, Dropper, and Turret, each defined in Requirement 25, and Fireball, defined in Requirement 61, and SHALL support Custom_Enemy_Archetypes in addition as specified in Requirement 28.
3. THE Engine SHALL provide Projectile_Archetypes whose motions include at least straight and arc, with an optional timed detonation, and SHALL provide no stun-on-contact Projectile_Archetype in this version; the motion `burst` and the stun Weapon of Requirement 64 are the one exception (approved by the user 2026-12).
4. THE Engine SHALL provide Ability_Effect_Archetypes that include at least extra airborne jumps, slide, key, and weapon unlock (the Ability that a ranged or melee Weapon names as its requirement).
5. THE Engine SHALL provide exactly six Built_In_Boss_Archetypes, namely Phase_Runner, Arena_Hazard, Weak_Point, Segmented, Summoner, and Duelist, each defined in Requirements 34 to 36, and SHALL support Custom_Boss_Archetypes in addition as specified in Requirement 37; the Phase_Runner executes a Game_Config phase list in which each phase defines a Health threshold, an attack pattern selection, and a movement speed.
6. THE Engine documentation SHALL list, for each Archetype, its name, its configurable parameters, each parameter's type and valid range, and its default values.
7. WHEN a Game_Config record references an Archetype, THE Build_Tool SHALL verify that the record supplies every parameter the Archetype requires and that each value lies within the documented range.
8. WHERE a Game_Config record omits an optional Archetype parameter, THE Build_Tool SHALL apply the documented default value.
9. WHEN two Game_Config records reference the same Archetype with different parameters, THE Engine SHALL execute each record with its own parameter values.
10. WHERE a Boss_Archetype reuses a Built_In_Enemy_Archetype or a Custom_Enemy_Archetype as a building block, THE Engine SHALL execute the Enemy_Archetype as specified in Requirement 33, criteria 7 to 12.
11. WHERE a Game_Project needs an Ability_Effect_Archetype other than the built-in ones, THE Game_Project SHALL supply the Ability_Effect_Archetype as a custom Archetype registered through a Game_Hook as specified in Requirement 8, criterion 7.

---

### Requirement 8: Game_Hooks for Custom C Code

**User Story:** As a game developer, I want to add game-specific C code at defined points, so that I can implement behavior that the Archetypes do not cover without forking the Engine.

#### Acceptance Criteria

1. THE Engine SHALL define a documented set of hook events that includes at least game start, Room enter, Room exit, per-frame update, Enemy defeated, Item collected, Ability acquired, Player damaged, and Player death.
2. THE Engine SHALL document the C function signature, the argument values, the allowed return values, and the calling bank for each hook event.
3. THE Game_Project SHALL register Game_Hooks by listing each hook event and C function name in a Game_Config hooks file.
4. WHEN the Build_Tool builds a Game_Project that registers Game_Hooks, THE Build_Tool SHALL compile the Game_Project's hook source files with cc65, link them into the ROM, and generate the Hook_Table.
5. WHEN a registered hook event occurs, THE Engine SHALL call the registered Game_Hook with the documented arguments.
6. WHILE a hook event has no registered Game_Hook, THE Engine SHALL continue the event's default behavior without calling any hook.
7. WHERE a Game_Project registers a custom Archetype, THE Build_Tool SHALL register the Game_Hook as an Enemy_Archetype, Projectile_Archetype, or Ability_Effect_Archetype that Game_Config records can reference by name. For a Custom_Enemy_Archetype, the registration file, the C interface, the validation, the limits, and the bank placement are specified in Requirement 28, which supersedes the generic registration for Enemy_Archetypes. For a Custom_Boss_Archetype, the registration file, the C interface, the validation, the limits, and the bank placement are specified in Requirement 37, which likewise supersedes the generic registration for Boss_Archetypes. A Boss MAY also reuse Enemy_Archetypes as building blocks, as specified in Requirement 33.
8. IF a Game_Config hooks file names a C function that the hook sources do not define, THEN THE Build_Tool SHALL emit a Config_Error naming the hooks file, the hook event, and the function name.
9. IF the per-frame update hook execution increases the frame's CPU time beyond one NMI interval in an emulator timing test, THEN THE Engine's test suite SHALL report the frame overrun with the hook name.
10. THE Engine SHALL give each Game_Hook access to Engine state only through a documented public C header.

---

### Requirement 9: Technical Constraints, Metatiles, and Determinism

**User Story:** As an engine developer, I want the Engine to run correctly and deterministically within NES hardware limits, so that every game built on the Engine is playable on real hardware and accurate emulators.

#### Acceptance Criteria

1. THE Engine SHALL be written in C and compiled using the cc65 toolchain targeting the NES/Famicom platform.
2. THE Engine SHALL keep total CPU RAM usage (zero page + stack + RAM) at or below 2KB during runtime.
3. THE Engine SHALL complete all per-frame logic within one NMI interval (approximately 16.67ms at 60Hz) to prevent frame drops.
4. THE Engine SHALL manage the hardware limit of 8 Sprites per scanline with the Sprite_Budget, the Sprite priority order, and the Flicker_Policy of Requirement 30, and SHALL write the Player Sprite rows to OAM before all other Sprites.
5. THE Engine SHALL organize ROM into an MMC3 (iNES mapper 4) bank structure with 8 KB PRG banks, supporting up to 256 KB of PRG-ROM (32 banks) and up to 128 KB of CHR-ROM, with the battery bit set and 8 KB of PRG-RAM at $6000 to $7FFF that holds only the Save_Record of Requirement 52; THE Engine SHALL place the reset code, the NMI and IRQ handlers, the bank-switch routines, the Sound_Engine, and the Collision_System in the two fixed PRG banks, and SHALL place Room data, Archetype code, Game_Hook code, and text in switchable PRG banks.
6. THE Engine SHALL use a fixed memory map with statically allocated buffers, perform all memory allocation at compile time, and use no heap allocation.
7. WHEN the NES PPU enters vertical blank, THE Engine SHALL complete all PPU register writes and OAM DMA within the vertical blank period.
8. THE Engine SHALL pass the Emulator_Test_Harness tests on the Mesen emulator and the manual checks on the FCEUX emulator without graphical or audio glitches, for the Reference_Game, and SHALL pass the Hardware_Test_Checklist of Requirement 49 on real hardware before any release.
9. THE Engine SHALL compose every Room's layout from Metatiles, each measuring 16×16 pixels and made of 2×2 Tiles of 8×8 pixels.
10. THE Engine SHALL store each Room's Metatile_Map as one-byte Metatile indices in ROM, in row-major order using the dimensions in the Room_Header.
11. THE Engine SHALL store a Metatile_Table in ROM in which each entry defines four Tile indices (top-left, top-right, bottom-left, bottom-right), one 2-bit palette attribute, and one collision type.
12. THE Metatile_Table SHALL support exactly the Collision_Types empty, solid, platform (solid from above only, as specified in Requirement 17, criterion 12), hazard, and ladder (as specified in Requirement 20). The Collision_Type value for water is reserved.
13. THE Engine SHALL support a Metatile_Table of up to 256 entries addressable by a one-byte index.
14. WHEN the Collision_System tests an entity against the world, THE Collision_System SHALL convert the entity's pixel position to a Metatile coordinate by dividing by 16 and look up the collision type from the Metatile_Table.
15. WHEN a Metatile is rendered, THE Engine SHALL write its four Tile indices to a 2×2 Tile block aligned to even Tile coordinates in the nametable.
16. WHEN a Metatile is rendered, THE Engine SHALL set the 2-bit Attribute_Table palette value for the 16×16 pixel region covered by that Metatile to the Metatile_Table palette attribute.
17. THE Engine SHALL align each Metatile's 16×16 pixel footprint to the NES 16×16 pixel Attribute_Table granularity so that every Metatile has exactly one palette attribute value.
18. FOR ALL Rooms, converting a Metatile_Map to nametable and Attribute_Table data and decoding the Metatile index at each position SHALL return the original Metatile_Map entry (round-trip property).
19. IF a Metatile_Table entry defines a Collision_Type other than empty, solid, platform, hazard, or ladder, THEN THE Build_Tool SHALL emit a Config_Error naming the Metatile_Table entry, the field, and the permitted Collision_Types.
20. THE Engine SHALL provide Collision_Types without sloped collision or elevators, and the Engine documentation SHALL state that these features are outside the scope of this version. Moving platforms are Enemies of the Platform Archetype drawn by Sprites, not a Collision_Type (Requirement 65; amended 2026-12 at the user's order).
21. WHEN the Engine receives the same input sequence from the same initial state, THE Engine SHALL produce the same Player_Position, Player velocity, Player_State, and the same Lifecycle_State and Behavior_State of every Enemy and Boss after each frame.
22. FOR ALL input sequences, replaying the sequence from the same initial state SHALL produce the same Player_Position, Player_State, Lifecycle_State, and Behavior_State after every frame (confluence property).
23. THE Engine MAY implement per-frame hot paths (Metatile collision lookup, OAM writes, PPU update buffer writes, Streaming) in 6502 assembly where cc65-generated C does not meet the frame budget of criterion 3, and SHALL document each such routine and its C-callable interface.
24. THE Engine SHALL document a per-frame CPU cycle budget that assigns cycles to input, Player physics, Enemy_Pool update, Boss update, spawn processing, Sprite and OAM writes, Streaming, the HUD, the Sound_Engine, and Game_Hooks, with a reserve of at least 10 percent of one frame.
25. THE Emulator_Test_Harness SHALL measure the CPU cycles used per frame and SHALL report a failure naming the frame, the measured cycles, and the budget WHEN a frame exceeds one NMI interval.
26. THE Engine SHALL document a RAM budget, stored in the repository beside the Engine_Limits, that assigns zero page, the hardware stack, the cc65 software stack, the OAM_Shadow_Buffer, and every statically allocated Engine structure a size in bytes, and SHALL keep at least 10 percent of the 2048 bytes (205 bytes) unallocated as a reserve in the Reference_Game build, counted over zero page and general RAM and excluding the unused part of the hardware stack page.
27. THE Engine SHALL use 8×8 Sprites, with the background pattern table at $0000 and the sprite pattern table at $1000, so that the MMC3 scanline counter receives one A12 rising edge per scanline.
