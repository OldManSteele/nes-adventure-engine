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
7. THE Emulator_Test_Harness SHALL provide a power-loss test that interrupts a Save_Point write and an Auto_Save write after each byte of the Save_Record and verifies the atomicity property of Requirement 44, criterion 29.
8. THE Emulator_Test_Harness SHALL measure the CPU cycles per frame during every recorded session and SHALL fail a test that exceeds the frame budget, as specified in Requirement 9, criterion 25.
9. THE Emulator_Test_Harness SHALL report the peak use of the hardware stack and the cc65 software stack during every recorded session, and SHALL fail a test in which either stack comes within 16 bytes of its allocated size.
10. THE Engine repository SHALL run the Emulator_Test_Harness on every commit to the main branch in a continuous integration job, and SHALL reject a commit that fails any test.
11. THE Engine repository SHALL contain a Hardware_Test_Checklist that lists every test a release candidate ROM must pass on real hardware, with the expected result of each test.
12. THE Hardware_Test_Checklist SHALL require a run on at least one NTSC NES or Famicom with a cartridge, flash cartridge, or reproduction board that implements the MMC3 mapper with battery-backed PRG-RAM, and SHALL record the console model and the cartridge or board used, including the MMC3 chip revision where known.
13. THE Hardware_Test_Checklist SHALL include: boot and title screen; each Room_Type; a Transition_Scroll and a Fade_Transition; a stable Scroll_Split with no HUD_Band jitter or flicker in every Room_Type; maximum Sprite load with the Flicker_Policy; every music track and sound effect with channel priorities; Save_Point and Auto_Save followed by a power cycle and Continue; and a 30-minute continuous play session without a crash or graphical corruption.
14. THE Hardware_Test_Checklist SHALL include a power-off-during-save test that switches the console off while the Engine writes a Save_Record, repeated at least 20 times with the Engine writing to alternating Save_Slots, after each of which "Continue" SHALL restore either the previous or the new Save_Record.
15. THE Hardware_Test_Checklist SHALL include a full playthrough of the Reference_Game from "New Game" to the final Boss on real hardware.
16. WHEN a Hardware_Test_Checklist run completes, THE Engine repository SHALL store its result, containing the date, the ROM build identifier, the hardware used, the tester, and the pass or fail status of each item, in a results file in the repository.
17. THE Engine repository SHALL not mark any release as final unless the results file of the release's ROM build shows every Hardware_Test_Checklist item as pass.
18. THE Engine documentation SHALL state that NTSC is the supported video standard and that PAL timing and expansion audio chips are outside the scope of this version.
19. THE Engine repository SHALL provide an overscan test ROM, built by a documented Build_Tool command, that draws numbered frames at known insets from every screen edge; THE Hardware_Test_Checklist SHALL include an item in which the tester records the number of pixel rows hidden at the top and bottom and of columns hidden at the left and right on the television used.
20. THE results file of criterion 16 SHALL record those four numbers and the television model.

---

### Requirement 50: Delivery Milestones and Vertical Slice

**User Story:** As an engine developer, I want to prove the Engine on a small slice of the Reference_Game first, so that technical risks (frame time, RAM, Scroll_Split, audio, saves) surface before the full content is built.

#### Acceptance Criteria

1. THE repository SHALL contain a milestones document that orders the delivery of the Engine and the Reference_Game into milestones, each with entry conditions, scope, and exit tests.
2. THE first milestone SHALL be a technical spike that builds a ROM with the MMC3 Scroll_Split, a HUD_Band, Horizontal_Scrolling and Vertical_Scrolling Rooms, and the Sound_Engine, and that records the measured RAM use, fixed-bank size, and per-frame CPU cycles against the budgets of Requirement 9, criteria 24 and 26, proves the second Scroll_Split of Requirement 45, criterion 17 on real hardware, and selects the audio conversion method of Requirement 46, criterion 8.
3. THE second milestone SHALL be a vertical slice of the Reference_Game that contains at least 8 Rooms, 1 Area, 2 Abilities, 3 different Built_In_Enemy_Archetypes, 1 Boss, 1 Save_Point, the HUD, music and sound effects, and an Auto_Save on an Ability acquisition.
4. THE vertical slice SHALL pass every Emulator_Test_Harness test that applies to its content and every item of the Hardware_Test_Checklist before the Reference_Game content of Requirement 48 is extended beyond the slice.
5. WHEN the measured RAM use or per-frame CPU cycles of a milestone exceed the budgets of Requirement 9, criteria 24 and 26, THE milestones document SHALL record the finding and the change to the Engine_Limits or the requirements that resolves it before the next milestone begins.
6. THE final milestone SHALL deliver the complete Reference_Game of Requirement 48 with the Hardware_Test_Checklist results of Requirement 49, criterion 16.

---

### Requirement 51: Game Flow, Lives, and Respawn

**User Story:** As a player, I want a title screen, a clear start, lives, and a fair respawn, so that a defeat costs me progress in the right place and nothing else.

#### Acceptance Criteria

1. WHEN the NES is powered on, or WHEN Game Over ends, THE Engine SHALL show the title screen with the title text, the menu entries New Game and Continue (Continue only WHERE a Valid_Save_Record exists, Requirement 44, criterion 2), and the title music of the audio file playing; the cursor SHALL start on Continue WHERE it is shown and on New Game otherwise (assumption stated for review).
2. WHILE the title screen is shown, THE Engine SHALL move the cursor with up and down and SHALL select the entry with A or Start.
3. WHILE the title screen is shown and no button has been pressed for the title idle time (physics file, 300 to 3600 frames, default 900 frames, which is 15 seconds), THE Engine SHALL begin the Story_Scroll: the story text of the text file scrolls upward over the title background, one pixel every N frames (physics file, N 1 to 8, default 2), with the title music playing on without a restart.
4. WHEN any button is pressed during the Story_Scroll, or WHEN the story text ends, THE Engine SHALL return to the title screen with the cursor where it was, SHALL treat the press as no menu selection, and SHALL restart the idle time; WHERE the text file defines no story text, THE Engine SHALL never begin a Story_Scroll.
5. WHEN New Game is selected (with the erase confirmation of criterion 15 where a save exists) and the Player accepts a name (criterion 17), or WHEN Continue is selected (Requirement 44, criterion 3), THE Engine SHALL stop the title music, fade the screen to black over the fade duration of Requirement 13, criterion 1, show the Ready_Screen, load the respawn location of criterion 8 (Direct_Load) while the playfield is black, and fade the Room in over the fade duration; the Area music SHALL start when the fade-in begins.
6. WHILE the Ready_Screen is shown, THE Engine SHALL display the ready text and the remaining lives, SHALL play the ready jingle of the audio file, SHALL ignore the controller, and SHALL end after the ready time (physics file, 60 to 600 frames, default 180 frames).
7. THE Game_Config Starting_State SHALL define the starting lives (1 to 9, default 3) and THE Engine SHALL hold lives as one byte capped at 9; the lives SHALL not be stored in a Save_Record, and New Game and Continue SHALL each begin with the starting lives (assumption stated for review).
8. THE active Respawn_Location SHALL be the Starting_State Room and entry position after New Game, the saved Room and position after Continue, and afterwards the position of the most recent Save_Point interaction, Auto_Save, or Checkpoint (Requirement 44, criteria 6 and 30).
9. THE Game_Config SHALL accept the Item effect type extra life (adds one life, capped at the maximum, plays the extra life sound), and THE HUD SHALL display a lives counter WHERE the HUD file defines the element.
10. IF the Player's Health reaches zero (damage, a hazard, a Bottomless_Pit, or drowning), THEN THE Engine SHALL play the death animation and the death sound, SHALL subtract one life, and SHALL then fade the playfield to black over the fade duration and, WHEN the lives are greater than zero, show the Ready_Screen, load the active Respawn_Location (Direct_Load) while the playfield is black, and fade the Room in over the fade duration with the Area music starting when the fade-in begins, and WHEN the lives are zero, show the Game Over screen (game over text and game over jingle, game over time 60 to 600 frames, default 240) and return to the title screen.
11. WHEN the Player respawns after a death, THE Engine SHALL set Health to the maximum Health, SHALL remove the Temporary_Weapon, SHALL leave the Item_Ammo of every Special_Item, Maximum_Breath, the Ability_Mask, every maximum value, the Flag_Bitfield (every Collected_Flag and Defeated_Flag), and the explored-Room bitmask unchanged, SHALL refill the Breath_Timer, and SHALL load the Room by the Room load rules (Enemy_Placements armed, Boss or Miniboss created at full Health WHILE its Defeated_Flag is clear, Placed_Items created WHILE their Collected_Flag is clear).
12. WHEN the Player selects Continue, including after Game Over, THE Engine SHALL restore the state of the newest Valid_Save_Record (Requirement 44, criterion 3), so that every flag collected or defeated since that save is lost.
13. THE Build_Tool SHALL emit a Config_Error naming the Game_Config file, the field, and the permitted range WHEN the starting lives, the title idle time, the scroll step, the ready time, or the game over time lies outside its range, or WHEN the text file lacks the title, ready, or game over text.
14. FOR ALL death sequences, the lives SHALL decrease by exactly one per death and SHALL never be below zero, Game Over SHALL occur if and only if the lives reach zero, and the Item_Ammo, the Ability_Mask, and the Flag_Bitfield SHALL equal their values before the death (invariant property).
15. WHEN New Game is selected while a Valid_Save_Record exists, THE Engine SHALL first show the confirmation text "Erase saved game?" with the answers No and Yes, SHALL place the cursor on No, SHALL go to the name entry on Yes (the Save_Slots are erased when the name is accepted), and SHALL return to the title screen on No.
16. WHEN the Player respawns, selects New Game, or selects Continue, THE Engine SHALL show no Area_Intro, even where the loaded Room lies in a different Area from the previous Room.
17. WHEN the Player selects New Game (and confirms the erase of criterion 15 where a save exists), THE Engine SHALL show the name entry screen: a grid of the characters that the text file defines for names, the entries ERASE and START, and the name so far; the cursor SHALL move with the D-pad, A SHALL add the highlighted character (up to 8 characters), B SHALL delete the last character, ERASE SHALL clear the whole name, and START SHALL accept the name, doing nothing WHILE the name is empty.
18. IF a character of the name entry grid is absent from the Game_Project character map, THEN THE Build_Tool SHALL emit a Config_Error naming the text file and the character.
