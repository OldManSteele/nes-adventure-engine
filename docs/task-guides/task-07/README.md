# Task 7: Turning a game's files into a ROM
## Overview
- Task 6 read and checked a game's files. Task 7 turns them into the bytes of a ROM.
- The build tool now writes one game file that starts in an emulator or on a flash cartridge.
- The ROM only views the game. It draws the Rooms and scrolls through them.
- Every byte comes from the game's own files, and the same files always give the same ROM.
- A printed report shows how much of each limit the game uses.

## Description
Task 6 read and checked a game's files. Task 7 turns them into the bytes of a ROM. The build tool now writes one game file that starts in an emulator or on a flash cartridge. The ROM only views the game. It draws the Rooms and scrolls through them. Every byte comes from the game's own files, and the same files always give the same ROM. A printed report shows how much of each limit the game uses.

The build command runs six stages: prepare, load, pipeline, compile, link and ROM. It stops at the first stage that fails and writes nothing after an error. Sub-tasks 7.1 to 7.8 are the steps inside the pipeline stage. Sub-task 7.9 adds the compile, link and ROM stages and joins everything.
- [7.1 Jump physics](7.1-physics-model.md): movement numbers are converted and checked, and jump height and distance are worked out.
- [7.2 Rooms](7.2-room-blobs.md): the block list and the Room rules are checked, and each Room becomes a block of bytes.
- [7.3 Pictures and colours](7.3-png-to-chr-and-palettes.md): PNG pictures become tile data, and Area colours are checked and written.
- [7.4 Numbers and ROM layout](7.4-bank-packer-flags-map.md): Rooms, items and bosses get numbers, and a packer places the data in the ROM.
- [7.5 The Limit_Report](7.5-limit-report.md): a table shows the use of each limit and stops the build when a game goes over.
- [7.6 Generated code](7.6-generated-c.md): three code files hand game facts to the Engine.
- [7.7 Repeat and read-back tests](7.7-determinism-and-round-trips.md): tests show that tables decode and that builds repeat.
- [7.8 Sprites](7.8-sprite-definitions-and-tables.md): sprite sheets become tiles and tables.
- [7.9 A ROM that shows the Rooms](7.9-view-only-rom.md): the build command writes the ROM, and a three-Room sample game tours its Rooms.
- [7.10 Group check](7.10-group-check.md): the sample builds twice to the same ROM, and the whole test suite passes.

The viewing ROM starts in the emulator with no skipped frames and shows the colours the game lists. It uses only the game's data, and a second game with much larger Rooms draws correctly with no Engine change. The tour loads a sideways Room, an up-and-down Room and a one-screen Room in order. The first and last screen of each match the Room's map. The status bar does not move while the Rooms scroll.

Some things are not done yet. The Limit_Report prints "not yet available" for rows that wait on later work: the Enemy and boss behaviour counts, custom behaviour counts, the fade Doorways, the music data size and the worst music tick. No Player, Enemy, collision, sound or hook runs in this ROM. A Room's data has no placements, items, gates, markers or boss section yet. Area picture banks use the first Area's, so a game with two Areas needs per-Area banks. Music, text and the minimap are not packed yet. Two build files have less test coverage than the rest, and a later task can add a test for them. The technical notes list the open decisions, such as the block list file name, the arrival position, the Room index order and the hook function arguments.
