# Delivery Milestones

Defined by Requirement 50. Each milestone ends with its exit tests passing before the next begins.

## Milestone 1: Technical spike

Scope: an MMC3 ROM with the HUD_Band and Scroll_Split, one Horizontal_Scrolling Room and one Vertical_Scrolling Room, Streaming, the FamiStudio Sound_Engine playing music and a sound effect, and the Emulator_Test_Harness running one recorded session.

Exit tests:

1. The Scroll_Split is stable in the harness and on real hardware.
2. Measured RAM and per-frame cycles are recorded against ram-budget.md and the Requirement 9 budgets.
3. ram-budget.md is updated with measured sizes, including the fixed-bank size, and any budget breach (the estimate is 224 bytes of reserve against the 205-byte target, DR6) is resolved in the requirements.
4. The second Scroll_Split of Requirement 45, criterion 17 is stable in a Vertical_Scrolling Room in the harness and on real hardware.
5. The audio conversion method of Requirement 46, criterion 8 is selected and recorded in the decision record of design.md (section 12).

**Finding (R50.5, task 5):** the spike measured the Engine RAM against ram-budget.md and the plan's reserve of 336 bytes does not hold. The Sound_Engine uses 174 bytes of RAM against 160 planned (196 with the optional music features), the Streaming entry buffer of DR7 (74) and cc65 library data (37) were not in the plan, and the zero-page region is 254 bytes, not 256. The full-game projection is a reserve of 209 bytes with the spike audio and 187 with the music features, against the 205-byte target, so the target is breached with music features. Resolution (DR6, no requirement change): remove the `initlib` call from `crt0.s` (+37 bytes, 224 to 246 projected) and build fade palettes in the PPU queue entry instead of a 32-byte buffer (up to +32 bytes, up to 278). Both changes are in tasks 8.1 and 9.3. The projection is re-measured at Milestone 2 (R50.5); the fallback is a 96-byte software stack, then a requirements decision on R9.26. The same task moved the test and demo variables into separate linker segments so that the Engine figures are reported apart from them, and DR5 moves most subsystems out of the fixed banks (design 3.1).

## Milestone 2: Vertical slice

Scope: the template Game_Project plus at least 8 Rooms, 1 Area, 2 Abilities, 3 different Built_In_Enemy_Archetypes, 1 Boss, the HUD, music and sound effects. This milestone also builds the Build_Tool stages that the slice needs.

Exit tests:

1. Every applicable Emulator_Test_Harness test passes.
2. The full Hardware_Test_Checklist passes on real hardware and the results file is committed.

## Milestone 3: Engine feature complete

Scope: all Requirements 1 to 47 and 49 implemented and tested against the template Game_Project and test fixtures. Tasks marked Deferred in tasks.md (Enemy and Boss behavior, documentation, the full test suite and some validation and presentation rules) wait until the mage game is done; the exit tests cover the tasks that stay.

## Milestone 5: Mage game

Scope: a metroidvania about a mage who frees the realm from an evil wizard, as a new Game_Project built on the Engine, optimized against the measured budgets (cycles per frame, vblank use, free bytes per bank) of task 28.10.

Exit tests: every Emulator_Test_Harness test of the game passes, the budgets hold in the game's worst case, and every Hardware_Test_Checklist item passes, including a full playthrough.
