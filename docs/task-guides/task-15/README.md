# Task 15: Measure the slice and fix what the measurements found
## Overview
- Part A measured the slice (`docs/maintainer-notes/task-15/15-measurements.md`); the parts B fix or record its findings.
- Part B1 is done: open gates and Door arrivals no longer drop a frame in the game ROM.
- Part B2 is done: the Dynamite explosion is drawn in the game ROM.
- Part B3 is done: a weapon change fits the HUD row, and two scenarios of the whole slice are tests.
- Part B5 is done: the game ROM plays the Item jingles and the low-health loop.
- Part B4 is done: the Limit_Report shows more rows and warns about sprite names that slow a Room.
- Part B5 is done: the game ROM plays the low-health beep and the Item jingles.
- Part B6 is done: the mine keeps its dim palette after an Ability message and is dark blue, not grey.
## Description
Task 15 checks the slice `games/dust_and_iron` against the frame and memory budgets and fixes the parts that do not fit. The decisions of every part are in `docs/spec-proposals/group-15.md`. The guides are:
- [15.B1 Open gates and Door arrivals without lag](15.B1-gates.md): the open-gate column and row cost less, the Door arrival is spread over three black frames, a vertical Room gate fix and the test game `games/gate_vworld`.
- [15.B4 A fuller Limit_Report](15.B4-limit-report.md): the Environment, hazard and slide RAM rows, the linker's free bytes, the banks line and the sprite cache warning.
- [15.B2 The Dynamite explosion is drawn](15.B2-explosion.md): the blast of a detonating projectile shows as a growing ring in the game ROM, with no lag frame.
- [15.B3 Weapon changes and two slice scenarios](15.B3-hud-scenarios.md): no HUD pass over 800 cycles on a weapon change, the route from the street to the defeated Boss, and the Boss Room recording with the Sprites at the most the content gives.
- [15.B6 The grey screen after an Item pickup](15.B6-grey-screen.md): a dark Room keeps its dim palette after an Ability message, and the dim mine palette is a dark blue tint.
- [15.B5 The low-health beep and the Item jingles](15.B5-jingles.md): the second sound stream in the game ROM, the beep below the Health threshold and the Item jingles in the slice.
- [15.B7 The grey Player after an Item pickup in popup_world](15.B7-grey-sprites.md): the `--popup` ROM keeps the text table where its message code can read it, so the message is right and the Sprite colours stay.

The other carried bullets (row figures, RAM and bank room, world size, the arena items, the sprite cache) are decided in the group file under heading D; the tracked cycle figures are in `engine/docs/cpu-budget.md` ("Task 15 tracked rows"). The cartridge run of the checklist is your own test.
