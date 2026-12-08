# Task 5: The spike gate
## Overview
- Checks that the risky parts of the design work well enough to build the rest of the engine on them.
- Records the decisions this check led to, for memory, sound and the cartridge banks.
- Reports the first run of the demo game on a real console with a flash cartridge. All nine checks passed.
- Adds an overscan test game that measures how much of the picture a television hides.
- Moves the demo HUD text to rows that a television does not cut off.
## Description
Task 5 is a checkpoint at the end of the first milestone. It has no sub-tasks. It asks one question: do the risky parts of the design hold up? Those parts are the split screen that keeps the HUD still while the Playfield scrolls, the two scrolling Room types that draw new edges as the Camera moves, and the music player running alongside them.

The task made five decisions. Only the code that the interrupts and bank switching need stays in the two cartridge banks that are always visible, because space there is scarce. Other parts of the engine are called through one bank switch per frame. The full engine would need more always-visible space than exists, so this plan is required. The music player needs less memory than was set aside for it, so the limit in the plan stays and the projected reserve is comfortable. The music update runs in the NMI, after the screen work, and a song whose update takes too long is refused. One of the two test songs is over the limit and the other is not. Sampled sound (DPCM) stays off, because reading samples delays the split-screen timing in the emulator, and the converter refuses it. Four of the design decisions were also confirmed on a real console.

The demo game ran on an NES-001 with an Everdrive N8 Pro flash cartridge, over NTSC composite into a CRT television. All nine checklist items passed. The pass covers the Everdrive's FPGA mapper core only. Sampled sound and real songs were not run on hardware. The run showed that the television hides the top rows of the HUD. On the television used, some rows at the top and bottom and a few columns at the sides were hidden. This led to rules for a safe area on the screen, an overscan test game, and a demo with its HUD text moved down to a visible row.

![The demo with the HUD text in the safe area](images/demo-hud.png)

Televisions draw the picture past the visible glass, and each set hides a different amount. The overscan test game is a small separate game that shows how much your set hides. It draws white frames at a fixed distance from each edge of the picture, with a number on each. On each side, find the first frame you can see in full. Its number is how many pixels that side hides. A yellow line marks the margins that older televisions are known to hide. A cyan line marks the conservative safe area that Nintendo recommended. The letters T, B, L and R mark the top, bottom, left and right sides. The game has no sound, no sprites and no interrupts, so it is as plain as it can be.

![The overscan test picture in Mesen](images/overscan-test.png)

To see it, open the overscan test game in Mesen, which shows the full picture. On a television, follow the overscan checklist, take a photo and write the numbers in the results form. Tests check that the picture in the game file matches the intended picture and that the build is repeatable. Nobody has looked at it on a real television yet. If the small labels are hard to read on composite video, they will need a larger size.

Some things are not done yet. Real MMC3 chip revisions are not tested, only the flash cartridge's imitation. The limit on the music update time is checked by the test tools, and a later task adds the report and enforcement to the Build_Tool. Sampled sound needs a method that is safe with the screen split before a game can use it. Whether to use more than one music bank will be decided when real songs exist. Doorway trigger regions are one Metatile deep, and no Room has Doorways until the Build_Tool exists.

Terms used here are in [glossary.md](glossary.md) and [../glossary.md](../glossary.md).
