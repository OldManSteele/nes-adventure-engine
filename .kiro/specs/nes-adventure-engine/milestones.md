# Delivery Milestones

Defined by Requirement 50. Each milestone ends with its exit tests passing before the next begins.

## Milestone 1: Technical spike

Scope: an MMC3 ROM with the HUD_Band and Scroll_Split, one Horizontal_Scrolling Room and one Vertical_Scrolling Room, Streaming, the FamiStudio Sound_Engine playing music and a sound effect, and the Emulator_Test_Harness running one recorded session.

Exit tests:

1. The Scroll_Split is stable in the harness and on real hardware.
2. Measured RAM and per-frame cycles are recorded against ram-budget.md and the Requirement 9 budgets.
3. ram-budget.md is updated with measured sizes, including the fixed-bank size, and any budget breach (the estimate is 336 bytes of reserve against the 205-byte target) is resolved in the requirements.
4. The second Scroll_Split of Requirement 45, criterion 17 is stable in a Vertical_Scrolling Room in the harness and on real hardware.
5. The audio conversion method of Requirement 46, criterion 8 is selected and recorded in the decision record of design.md (section 12).

## Milestone 2: Vertical slice

Scope: the template Game_Project plus at least 8 Rooms, 1 Area, 2 Abilities, 3 different Built_In_Enemy_Archetypes, 1 Boss, 1 Save_Point, the HUD, music and sound effects, and an Auto_Save on an Ability acquisition. This milestone also builds the Build_Tool stages that the slice needs.

Exit tests:

1. Every applicable Emulator_Test_Harness test passes, including the save power-loss test.
2. The full Hardware_Test_Checklist passes on real hardware and the results file is committed.

## Milestone 3: Engine feature complete

Scope: all Requirements 1 to 47 and 49 implemented and tested against the template Game_Project and test fixtures.

## Milestone 4: Reference_Game

Scope: the full "Dust & Iron" content of Requirement 48, built and played through on real hardware.

Exit tests: every Hardware_Test_Checklist item passes, including the full playthrough.
