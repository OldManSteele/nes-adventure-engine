# Verification and Milestones

Part of the NES Adventure Engine requirements. Terms are defined in [00-introduction-and-glossary.md](00-introduction-and-glossary.md).

### Requirement 49: Emulator Test Harness and Real Hardware Testing

**User Story:** As an engine developer, I want automated emulator tests and mandatory real-hardware tests, so that regressions are caught on every build and every release works on a real NES.

#### Acceptance Criteria

1. THE Engine repository SHALL provide an Emulator_Test_Harness that runs a built ROM headlessly in the Mesen emulator through its Lua scripting interface, with no user interaction.
2. WHEN a developer runs the single documented test command, THE Emulator_Test_Harness SHALL build the template Game_Project and the Reference_Game, run every test, print the name and the failure reason of each failed test, and exit with a non-zero status code if any test fails.
3. THE Emulator_Test_Harness SHALL read an input recording, a text file that lists the controller state of each frame, and SHALL feed it to the ROM one frame at a time.
4. THE Emulator_Test_Harness SHALL read and write RAM values by symbol name, using the symbol file that the Build_Tool writes with the ROM.
5. THE Emulator_Test_Harness SHALL provide a test for every acceptance criterion that states a FOR ALL property and whose behavior is observable in a running ROM, including the determinism properties of Requirement 9, criteria 21 and 22, the flag properties of Requirements 43 and 44, and the OAM order property of Requirement 30.
6. THE Build_Tool SHALL provide host-side unit tests for every FOR ALL property that concerns only Build_Tool behavior, including the round-trip properties of Requirement 3 and Requirement 9, criterion 18.
7. (Removed: saves were dropped from the project.)
8. THE Emulator_Test_Harness SHALL measure the CPU cycles per frame during every recorded session and SHALL fail a test that exceeds the frame budget, as specified in Requirement 9, criterion 25.
9. THE Emulator_Test_Harness SHALL report the peak use of the hardware stack and the cc65 software stack during every recorded session, and SHALL fail a test in which either stack comes within 16 bytes of its allocated size.
10. THE Engine repository SHALL run the Emulator_Test_Harness on every commit to the main branch in a continuous integration job, and SHALL reject a commit that fails any test.
11. THE Engine repository SHALL contain a Hardware_Test_Checklist that lists every test a release candidate ROM must pass on real hardware, with the expected result of each test.
12. THE Hardware_Test_Checklist SHALL require a run on at least one NTSC NES or Famicom with a cartridge, flash cartridge, or reproduction board that implements the MMC3 mapper, and SHALL record the console model and the cartridge or board used, including the MMC3 chip revision where known.
13. THE Hardware_Test_Checklist SHALL include: boot and title screen; each Room_Type; a Transition_Scroll and a Fade_Transition; a stable Scroll_Split with no HUD_Band jitter or flicker in every Room_Type; maximum Sprite load with the Flicker_Policy; every music track and sound effect with channel priorities; and a 30-minute continuous play session without a crash or graphical corruption.
14. (Removed: saves were dropped from the project.)
15. THE Hardware_Test_Checklist SHALL include a full playthrough of the Reference_Game from "New Game" to the final Boss on real hardware.
16. WHEN a Hardware_Test_Checklist run completes, THE Engine repository SHALL store its result, containing the date, the ROM build identifier, the hardware used, the tester, and the pass or fail status of each item, in a results file in the repository.
17. THE Engine repository SHALL not mark any release as final unless the results file of the release's ROM build shows every Hardware_Test_Checklist item as pass.
18. THE Engine documentation SHALL state that NTSC is the supported video standard and that PAL timing and expansion audio chips are outside the scope of this version.
19. THE Engine repository SHALL provide an overscan test ROM, built by a documented Build_Tool command, that draws numbered frames at known insets from every screen edge; THE Hardware_Test_Checklist SHALL include an item in which the tester records the number of pixel rows hidden at the top and bottom and of columns hidden at the left and right on the display used.
20. THE results file of criterion 16 SHALL record those four numbers and the display model.
21. THE Hardware_Test_Checklist SHALL include a save item: play to a Checkpoint, wait for the save, switch the console off, switch it on, select CONTINUE on the title screen, and check that the Player returns to the saved Respawn_Location with the saved Abilities, Item_Ammo, and maximum values, with the starting lives, and that a Boss defeated before the save stays defeated; THE tester SHALL record the result in the results file of criterion 16.

---

### Requirement 50: Delivery Milestones and Vertical Slice

**User Story:** As an engine developer, I want to prove the Engine on a small slice of the Reference_Game first, so that technical risks (frame time, RAM, Scroll_Split, audio) surface before the full content is built.

#### Acceptance Criteria

1. THE repository SHALL contain a milestones document that orders the delivery of the Engine and the Reference_Game into milestones, each with entry conditions, scope, and exit tests.
2. THE first milestone SHALL be a technical spike that builds a ROM with the MMC3 Scroll_Split, a HUD_Band, Horizontal_Scrolling and Vertical_Scrolling Rooms, and the Sound_Engine, and that records the measured RAM use, fixed-bank size, and per-frame CPU cycles against the budgets of Requirement 9, criteria 24 and 26, proves the second Scroll_Split of Requirement 45, criterion 17 on real hardware, and selects the audio conversion method of Requirement 46, criterion 8.
3. THE second milestone SHALL be a vertical slice of the Reference_Game that contains at least 8 Rooms, 1 Area, 2 Abilities, 3 different Built_In_Enemy_Archetypes, 1 Boss, the HUD, and music and sound effects.
4. THE vertical slice SHALL pass every Emulator_Test_Harness test that applies to its content and every item of the Hardware_Test_Checklist before the Reference_Game content of Requirement 48 is extended beyond the slice.
5. WHEN the measured RAM use or per-frame CPU cycles of a milestone exceed the budgets of Requirement 9, criteria 24 and 26, THE milestones document SHALL record the finding and the change to the Engine_Limits or the requirements that resolves it before the next milestone begins.
6. THE final milestone SHALL deliver the complete Reference_Game of Requirement 48 with the Hardware_Test_Checklist results of Requirement 49, criterion 16.

---

### Requirement 51: Game Flow, Lives, and Respawn

**User Story:** As a player, I want a title screen, a clear start, lives, and a fair respawn, so that a defeat costs me progress in the right place and nothing else.

#### Acceptance Criteria

1. WHEN the NES is powered on or reset, or WHEN END is confirmed on the Game Over screen, THE Engine SHALL show the title screen with the title text, the menu of criterion 2, the Screen_Picture of the title screen WHERE one is configured (Requirement 55), and the title music of the audio file playing.
2. WHILE the title screen is shown, THE Engine SHALL offer the choices NEW GAME and CONTINUE; Up and Down SHALL move the selection, Start SHALL confirm it; CONTINUE SHALL be offered, and selected first, only WHERE the game has saves (Requirement 52, criterion 11) and WHEN a valid Save_Record exists (Requirement 52, criterion 2), and otherwise the title SHALL offer NEW GAME only, selected, with the text "PRESS START".
3. WHILE the title screen is shown and no button has been pressed for the title idle time (physics file, 300 to 3600 frames, default 900 frames, which is 15 seconds), THE Engine SHALL begin the story: its Screen_Pages are shown in order as Requirement 55, criterion 8 describes, with the title music playing on without a restart; nothing scrolls (decided in docs/spec-proposals/configured-game-flow.md).
4. WHEN any button is pressed during the story, or WHEN its last Screen_Page ends, THE Engine SHALL return to the title screen, SHALL treat the press as no start, and SHALL restart the idle time; WHERE the Game_Config defines no story, THE Engine SHALL never begin one. A story text of the text file without story pages is shown as one Screen_Page of that text on black.
5. WHEN NEW GAME is confirmed on the title screen (after the confirmation of Requirement 52, criterion 6, where a valid Save_Record exists), or WHEN CONTINUE is confirmed, THE Engine SHALL stop the title music, fade the screen to black over the fade duration of Requirement 13, criterion 1, show the Ready_Screen, load the respawn location of criterion 8 for NEW GAME or the saved Respawn_Location of Requirement 52, criterion 6 for CONTINUE (Direct_Load) while the playfield is black, and fade the Room in over the fade duration; the Area music SHALL start when the fade-in begins.
6. WHILE the Ready_Screen is shown, THE Engine SHALL display the ready text and the remaining lives at their configured positions, over the Screen_Picture of the Ready_Screen WHERE one is configured (Requirement 55), SHALL play the ready jingle of the audio file, SHALL ignore the controller, and SHALL end after the ready time (physics file, 60 to 600 frames, default 180 frames).
7. THE Game_Config Starting_State SHALL define the starting lives (1 to 9, default 3) and THE Engine SHALL hold lives as one byte capped at 9; New Game SHALL begin with the starting lives (assumption stated for review).
8. THE active Respawn_Location SHALL be the Starting_State Room and entry position after New Game, and afterwards the most recent Checkpoint (Requirement 44, criteria 6 and 30), or the Room entry position when there is none.
9. THE Game_Config SHALL accept the Item effect type extra life (adds one life, capped at the maximum, plays the extra life sound), and THE Engine SHALL show the lives only on the Ready_Screen (criterion 6); THE HUD SHALL have no lives counter.
10. IF the Player's Health reaches zero (damage, a hazard, or a Bottomless_Pit), THEN THE Engine SHALL play the death animation and the death sound, SHALL subtract one life, and SHALL then fade the playfield to black over the fade duration and, WHEN the lives are greater than zero, show the Ready_Screen, load the active Respawn_Location (Direct_Load) while the playfield is black, and fade the Room in over the fade duration with the Area music starting when the fade-in begins, and WHEN the lives are zero, show the Game Over screen (game over text and game over jingle, game over time 60 to 600 frames, default 240) and then the Continue choice of criterion 19.
11. WHEN the Player respawns after a death, THE Engine SHALL set Health to the maximum Health, SHALL remove the Temporary_Weapon, SHALL leave the Item_Ammo of every Special_Item, the Ability_Mask, every maximum value, and the Flag_Bitfield (every Collected_Flag and Defeated_Flag) unchanged, and SHALL load the Room by the Room load rules (Enemy_Placements armed, Boss created at full Health WHILE its Defeated_Flag is clear, Placed_Items created WHILE their Collected_Flag is clear).
12. (Removed: saves were dropped from the project.)
13. THE Build_Tool SHALL emit a Config_Error naming the Game_Config file, the field, and the permitted range WHEN the starting lives, the title idle time, the ready time, or the game over time lies outside its range, or WHEN the text file lacks the title, new game, ready, game over, continue, end, or erase confirmation text.
14. FOR ALL death sequences, the lives SHALL decrease by exactly one per death and SHALL never be below zero, Game Over SHALL occur if and only if the lives reach zero, and the Item_Ammo, the Ability_Mask, and the Flag_Bitfield SHALL equal their values before the death (invariant property).
15. (Removed: saves were dropped from the project.)
16. WHEN the Player respawns, continues, or selects New Game, THE Engine SHALL show no Area_Intro, even where the loaded Room lies in a different Area from the previous Room.
17. (Removed: naming the Player was dropped from the project.)
18. (Removed: naming the Player was dropped from the project.)
19. WHEN the game over time ends, THE Engine SHALL show the choices CONTINUE and END on the Game Over screen with CONTINUE selected; Up and Down SHALL move the selection, Start SHALL confirm it, and the Engine SHALL allow any number of Continues.
20. WHEN CONTINUE is confirmed, THE Engine SHALL set the lives to the starting lives of the Starting_State and Health to the maximum Health, SHALL remove the Temporary_Weapon, SHALL leave the Item_Ammo of every Special_Item, the Ability_Mask, every maximum value, and the Flag_Bitfield (every Collected_Flag and Defeated_Flag) unchanged, and SHALL then show the Ready_Screen, load the active Respawn_Location of criterion 8 (Direct_Load) while the playfield is black, and fade the Room in as criterion 10 does.
21. WHEN END is confirmed, THE Engine SHALL return to the title screen, and the next New Game SHALL restore the lives, Health, Ammo, Abilities, maximum values, and the Flag_Bitfield from the Starting_State. THE Game Over CONTINUE state SHALL be held in RAM only and SHALL be lost at power off or reset; the title CONTINUE of Requirement 52 reads the Save_Record.
22. FOR ALL Continues, the lives SHALL equal the starting lives, and the Item_Ammo, the Ability_Mask, every maximum value, the Flag_Bitfield, and the Respawn_Location SHALL equal their values at the death that caused Game Over (invariant property).
23. THE Game_Config SHALL accept in the game file an optional win condition `win` naming a Boss (`boss`), in the text file the optional texts `win` and `win_line` (defaults YOU WIN and THANKS FOR PLAYING, each within the Title_Safe_Area of Requirement 45, criterion 25, and drawn with the HUD font), and in the audio file an optional `win_jingle` track; IF the named Boss is placed in no Room, THEN THE Build_Tool SHALL emit a Config_Error naming the game file and the field. A game without a win condition has no end. (Approved by the user after task 14.2; docs/spec-proposals/win-condition.md.)
24. WHEN the Defeated_Flag of the win Boss becomes set during play, THE Engine SHALL hold the picture for 90 frames with no gameplay, SHALL fade the playfield to black, and SHALL show the ending's Screen_Pages and then the Credits_Pages as Requirement 55, criterion 5 describes, with the `win_jingle` (no music without one) and no HUD, and SHALL then show the title screen of criterion 1; WHERE no ending is configured, the ending is one Screen_Page with the `win` text and the `win_line` text (decided in docs/spec-proposals/configured-game-flow.md).
25. WHEN a game is continued (Requirement 52) from a Save_Record in which the win Boss is defeated, THE Engine SHALL NOT show the ending screen for that defeat.

---

### Requirement 52: Saves

**User Story:** As a player, I want the game to remember my progress when I switch the console off, so that I can continue from the last Checkpoint the next day.

#### Acceptance Criteria

1. WHERE the game has saves (criterion 11), THE iNES header SHALL set the battery bit and declare 8 KB of PRG-RAM at $6000 to $7FFF, and THE Engine SHALL store only the Save_Record in that PRG-RAM.
2. THE Engine SHALL keep one Save_Slot with two alternating Save_Records, each with a Sequence_Counter and a checksum; WHEN the Engine reads the Save_Slot, THE Engine SHALL use the valid Save_Record with the newer Sequence_Counter, SHALL ignore a Save_Record with a wrong checksum, and WHEN neither Save_Record is valid THE title screen SHALL offer NEW GAME only.
3. THE Save_Record SHALL hold the Flag_Bitfield, the Ability_Mask, the Item_Ammo of every Special_Item, every maximum value, and the active Respawn_Location (Room, x, y), and SHALL hold none of the lives, the Player's position inside a Room, the Enemies, the projectiles, the Temporary_Weapon, or the Health.
4. THE Save_Record SHALL hold the equipped Main_Weapon (one byte, the Weapon_Table row), so that a Main_Weapon upgrade (Requirement 23, criterion 44) is restored by CONTINUE and a load SHALL NOT replace it with the Starting_State Main_Weapon; a Temporary_Weapon (an ammo upgrade) SHALL not be saved.
5. WHEN the Player reaches a Save_Point (criterion 12), THE Engine SHALL write a Save_Record to the older Save_Record of the Save_Slot with the Sequence_Counter increased by one, SHALL never write during an NMI, and SHALL add at most one frame of time per write, measured in the Emulator_Test_Harness.
6. WHILE the title screen is shown, WHEN NEW GAME is selected and a valid Save_Record exists, THE Engine SHALL ask for a confirmation with NO selected by default before it erases the Save_Slot, and SHALL erase it only WHEN YES is confirmed; WHEN CONTINUE is confirmed, THE Engine SHALL restore the Flag_Bitfield, the Ability_Mask, the Item_Ammo, the maximum values, and the Respawn_Location from the Save_Record, SHALL set the lives to the starting lives of the Starting_State and Health to the maximum Health, SHALL leave no Temporary_Weapon, and SHALL perform the Direct_Load of the saved Respawn_Location with no Area_Intro, as Requirement 51, criteria 20 and 16 do.
7. THE Game Over CONTINUE of Requirement 51, criteria 19 to 22 SHALL stay as it is, reading RAM and writing no Save_Record.
8. IF power is lost during a write of a Save_Record, THEN THE Engine SHALL leave the older valid Save_Record usable; THE Emulator_Test_Harness SHALL verify this by cutting the write after every byte of the Save_Record.
9. FOR ALL Save_Records, WHEN the Engine writes a Save_Record and then reads it, THE restored Flag_Bitfield, Ability_Mask, Item_Ammo, maximum values, and Respawn_Location SHALL equal the values at the write (round-trip property).
10. THE Hardware_Test_Checklist SHALL include the save item of Requirement 49, criterion 21.
11. THE Game_Config SHALL accept in the game file an optional `saves` value (default false). WHILE `saves` is false, THE Build_Tool SHALL build a ROM without the battery bit, without PRG-RAM and without the save code, and THE Engine SHALL offer no title CONTINUE; criteria 1 to 10 apply only WHERE `saves` is true (decided in docs/spec-proposals/configured-game-flow.md).
12. THE Game_Config SHALL accept the Save_Point keys `save` on a Checkpoint placement, `save_on_defeat` on a Boss, `save_on_collect` on an Item and `save_on_enter` on an Area; THE Build_Tool SHALL emit a Config_Error naming the file and the key WHEN a Save_Point is set in a game whose `saves` is false, and a warning WHEN `saves` is true and no Save_Point is set.
---
### Requirement 55: Configured screens
**User Story:** As a game developer, I want to configure the title screen, the story, the Ready_Screen, the Game Over screen, the ending and the credits with pictures and text positions, so that my game's screens look the way I design them without an Engine change (decided in docs/spec-proposals/configured-game-flow.md).
#### Acceptance Criteria
1. THE Game_Config SHALL accept an optional screens file that names, for the title screen, the story, the Ready_Screen, the Game Over screen, the ending and the credits, an optional Screen_Picture, the position (Tile column and row) of each text, and the timing values of that screen; WHERE a screen or a value is not configured, THE Engine SHALL show that screen as it does without the screens file.
2. THE Build_Tool SHALL convert each Screen_Picture into a nametable, an Attribute_Table and CHR that share one background pattern table with the font of the game, and SHALL emit a Config_Error naming the file, the screen, and the number WHEN the Screen_Picture is not 256 x 240 pixels, needs more unique Tiles than fit beside the font, or needs more than 4 background palettes or more than 3 colours plus the backdrop in one 16 x 16 pixel area.
3. THE Build_Tool SHALL emit a Config_Error naming the screen and the text key WHEN a configured text position places any part of the text outside the Title_Safe_Area (Requirement 45, criterion 25).
4. WHEN a configured screen is shown, THE Engine SHALL draw its Screen_Picture and its texts while rendering is off, and SHALL show no HUD_Band on that screen.
5. WHEN the win condition is met, THE Engine SHALL show the ending's Screen_Pages and then the Credits_Pages in order, each for its configured seconds (1 to 60), with a fade through black over the fade duration between each two, SHALL ignore the controller during them so that every page is shown, and SHALL then show the title screen.
6. THE Build_Tool SHALL add a Credits_Page with the credit line of every CC-BY asset the game uses, and SHALL emit a Config_Error naming the asset WHEN the game uses a CC-BY asset and defines no credits.
7. THE Limit_Report SHALL list the ROM bytes and the CHR bytes of the Screen_Pictures.
8. WHILE the story is shown, THE Engine SHALL show its Screen_Pages in order, each for its configured seconds, with a fade through black between each two, and SHALL return to the title screen after the last one or WHEN any button is pressed; THE Engine SHALL NOT scroll any story, ending or credits text.
9. THE Build_Tool SHALL emit a Config_Error naming the screen, the page, and the permitted range WHEN a page's seconds are outside 1 to 60, or WHEN a page has neither a Screen_Picture nor a text.
10. THE Game Over screen SHALL accept the same Screen_Picture and text position values as the other screens.
11. THE Game_Config SHALL accept in the screens file an optional default Area_Intro Screen_Picture with the position of the Area name, and in the areas file an optional `intro_picture` per Area that replaces the default for that Area; WHEN an Area_Intro with a Screen_Picture is shown, THE Engine SHALL draw the picture and the Area name while rendering is off, SHALL show no HUD_Band during it, and SHALL write the destination Room's screen after the Area_Intro, during the black frames before the fade-in; WHERE no picture is configured, the Area_Intro stays the Area name on black (Requirement 13) (decided in docs/spec-proposals/configured-game-flow.md).
