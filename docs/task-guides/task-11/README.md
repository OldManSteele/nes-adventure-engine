# Task 11: Bosses
## Overview
- Tasks 11.1 to 11.6 are done. Task 11.6 played a whole Boss fight and checked the flags after every step.
- A Room can hold a Boss with its own slot, a title card, sealed exits, a defeat sequence and a Boss bar.
- The Boss takes damage only while it is vulnerable.
- A Phase_Runner Boss changes its attack and speed at set Health thresholds.
- Items, Enemy Drops and a Boss reward can be picked up. A collected Placed_Item or reward never comes back.
- An Ability Item unlocks Ability_Gates that block passages, Doorways and Doors.
## Description
Before task 11 the Player fought Enemies only. This task adds Bosses. Task 11.1 builds the frame of a Boss fight: the Boss_Slot, the Boss_Vulnerable_Flag, the title card, the sealed exits, the defeat sequence and the Boss bar. Task 11.2 adds the Boss phases, 11.3 the Items, Drops and reward, and 11.4 the Abilities and gates. Task 11.5 tests flags, rewards and drops with random sequences. Task 11.6 plays a scripted fight from the first step to a new game and found no bug. The guides are:
- [11.1 The Boss fight frame](11.1-boss.md)
- [11.2 The Phase_Runner Boss](11.2-phase-runner.md)
- [11.3 Items, Drops and the Boss reward](11.3-items.md)
- [11.4 Abilities and the Ability_Gate](11.4-abilities.md)
- [11.5 Tests for flags, rewards and drops](11.5-tests.md)
- [11.6 Group check: Boss, items and flags](11.6-group-check.md)

Some parts wait for later tasks: the real Player Health and lives and the music after a death (12.4); the audio hooks (13.4); the title card text and the acquisition message (13.5); the game loop calls and the locked-door message (14.1); retiring the arena pickup (14.2); measurements, a vertical gate test and one scenario with the fight and real Room changes (15); the other attack building blocks (17.3); Enemies and shots reading the gates (17.4); the Segmented bar (17.5).
Terms are explained in the [task 11 glossary](glossary.md).
| Sub-task | Status |
|---|---|
| 11.1 | Done |
| 11.2 | Done |
| 11.3 | Done |
| 11.4 | Done |
| 11.5 | Done |
| 11.6 | Done |
