# Task 1: the project base
## Overview
- Sets up the folders, tools and checks that every later task builds on.
- Makes sure everyone builds the game with the same tool versions.
- Builds a small test ROM that proves the cartridge's bank switching is safe.
- Adds a robot that checks every change and confirms the build gives the same file every time.
## Description
The project makes games for the NES. Before any game code exists, it needs a tidy layout, a repeatable build and an automatic check. Task 1 provides all three. It comes first because a flaky build or a wrong memory layout would break every later task in confusing ways.

Task 1 also builds a small throw-away test ROM, called a spike ROM. It tests the hardest hardware trick early: switching which part of the game file the console can see.

It has three parts:
- [1.1 Repository layout and pinned tools](1.1-repository-layout.md) splits the project into separate folders and fixes the exact version of each tool.
- [1.2 The memory map for the MMC3 cartridge](1.2-ld65-mmc3-config.md) decides how the game file is cut into swappable banks, and proves with the spike ROM that swapping is safe.
- [1.3 The automatic check and the double build](1.3-ci-determinism-check.md) has a robot build the ROM twice and compare the two files.

The parts fit together. 1.1 gives the folders and says which tool versions are allowed. The build refuses to run if the installed tools differ. 1.2 supplies the content that gets built. 1.3 builds that content twice and runs every check from one command, on your own computer and on the robot.

The emulator tests do not yet run on the robot's Linux machine. They run on a Mac only. The check that a stray timestamp makes the robot fail has not been done on the real robot job. Because of these two points, task 1 stays marked as in progress.
