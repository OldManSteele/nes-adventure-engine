# Task 2: the video foundation
## Overview
- Gives the test ROM a steady 60-pictures-a-second heartbeat that never runs late.
- Fixes where the game's data lives in the NES's tiny memory, and stops the project from outgrowing it.
- Keeps the HUD still while the world scrolls beneath it.
- Builds two kinds of scrolling Room, one wider than the screen and one taller, with new map pieces drawn just before they appear.
- Ends with a 20-minute-per-Room test run that checks every frame.
## Description
A NES game draws 60 pictures a second. Everything the game does for one picture must fit between two pictures. Every change to the screen must be made in the short gap when the console is not drawing. Task 2 proves the hard parts of this work before any real game exists. If this base is weak, every later feature, such as sprites, physics and Rooms, breaks in ways that are hard to find.

It has seven parts:
- [2.1 The frame loop](2.1-nmi-handler-frame-loop.md) is the 60-times-a-second heartbeat, with a signal when a frame runs late.
- [2.2 Memory layout](2.2-zero-page-pools-oam.md) decides where data lives and fails the build when a memory budget is passed.
- [2.3 The HUD split](2.3-mmc3-irq-scroll-split.md) keeps the top 32 lines still while the rest scrolls.
- [2.4 The sideways Room](2.4-horizontal-streaming-room.md) is a Room wider than the screen, with a Camera that follows the Player.
- [2.5 The up-and-down Room](2.5-vertical-room-second-split.md) is a Room taller than the screen, with an extra scroll change where the picture wraps.
- [2.6 The scroll check](2.6-ppu-scroll-check.md) is one shared check that the HUD stays still and the world follows the Camera on every frame.
- [2.7 The group check](2.7-video-group-check.md) runs both Room types for 20 minutes of game time each, twice, then the whole test suite.

The parts fit together. 2.1 supplies the frame loop. Everything else runs inside it. 2.2 fixes where variables live. 2.3 adds the HUD split to the heartbeat. 2.4 and 2.5 add the two Room types on top. 2.6 turns the earlier scroll checks into one shared check and tests the check by breaking the ROM on purpose. 2.7 runs everything together.

Several things are not finished. Nothing in task 2 has been tried on a real console. Only the Mesen emulator was used, and the timing margins are the numbers to watch when the first cartridge test happens. The emulator tests do not run on the robot's Linux machine, so the long runs happen on a Mac. The Player is a stand-in, a point moved by a scripted step, with no physics and no hitbox. Moving between Rooms, larger Rooms, sprites in the Playfield and HUD colour rules are not covered yet.

Several design decisions were approved and written into the design and requirements. They cover the 128-tile HUD picture bank, the second split, the dedicated streaming buffer, the lower cap on screen writes per gap, and the wording of the central-third rule.
