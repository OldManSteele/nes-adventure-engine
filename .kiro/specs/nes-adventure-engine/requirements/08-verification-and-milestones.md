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
