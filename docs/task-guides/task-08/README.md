# Task 8: collision and Player movement
## Overview
- Gives the Player a body that stands on floors, walks, jumps and lands on platforms.
- Adds jump timing that forgives small mistakes, so jumps feel fair.
- Gives the Player a set of states, such as standing, in the air, knocked back and dead.
- Adds damage with a push back and a short period of immunity.
- Ends with a playable demo, so you can feel all of it in the emulator.
## Description
Before this task the Engine could draw Rooms and scroll them. After it, the Player has a hitbox, which is the rectangle that bumps into things. The Player stops at walls, floors and ceilings, jumps, drops through platforms, takes damage and dies at zero Health. Every rule is tested in the emulator. The Player in the demo is a plain box, not final artwork.

Each frame, the game reads the controller. It then checks for hazard damage and runs one movement step. The step moves the Player sideways, handles jumping, then moves the Player up or down. It always asks the Metatile lookup what is at a given pixel. The sub-tasks are:
- [8.1 The Metatile lookup](8.1-metatile-lookup.md): answers "what block is at this pixel?".
- [8.2 The physics step](8.2-physics-step.md): moves the Player and stops it at walls, floors, ceilings and platforms.
- [8.3 Movement and jump timing](8.3-movement-and-jump-timing.md): speeding up, slowing down, jumping, and the forgiving jump timers.
- [8.4 The Player state machine](8.4-player-state-machine.md): the Player states, the pause button and a safer controller read.
- [8.5 Extra jumps, damage and Knockback](8.5-extra-jumps-damage-and-knockback.md): double jumps, damage, push back and immunity.
- [8.6 Movement and collision tests](8.6-movement-and-collision-properties.md): tests that the rules hold in all situations at once.
- [8.7 The playable demo](8.7-playable-demo.md): a small game Room where you try it all.
- [8.8 Group check](8.8-group-check.md): the final check of the whole group.

The group check showed that the full test run passed with no failures and nothing skipped. The recorded demo session, played twice, gave identical results on every frame. The movement code fits its time budget. Three demo-only parts use more time than a final version may: the box drawing, the status line and the hazard test. Later tasks replace them.

Three decisions were made. The Engine does not stop a Player who falls out of the bottom of a Room, and a later task adds a bottomless pit that kills the Player. The template game gives 60 frames of immunity after a hit. The controller read stays as built, and it repeats until two reads agree.

Several things are not done yet: Enemies, weapons, Items, saves, music, Camera moves, Room changes, ladders, water and crawling. The real HUD and sprite drawing, Enemy damage, the pause screen and the code that gives Abilities also belong to later tasks. Playing the demo on a real cartridge is your own testing.

The terms used here are in the [task glossary](glossary.md).
