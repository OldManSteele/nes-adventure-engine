# Task 4: The test harness spike
## Overview
- Builds the tools that run a game file in the Mesen emulator with no window.
- Feeds the game recorded button presses and measures time and memory use.
- Replays a session and proves the replay is identical in every frame.
- Gives later tasks shared test tools and saves files when a test fails.
- Prepares a demo game and a checklist for testing on a real console.
## Description
Task 4 is the "spike" of the test harness: a first working version of the machinery that every later task uses to check the game. A person does not have to watch a screen. The harness plays a recording of button presses, looks at what the game does and says pass or fail.

The parts build on each other:
- [4.1 Run a recording in Mesen with one command](4.1-headless-mesen-runner.md). One command runs a game with a recording and reports pass or fail.
- [4.2 Measure frame time and stack use](4.2-cycle-and-stack-limits.md). Every run checks that no frame runs over, and that the two stacks keep a safety margin.
- [4.3 Replay a recorded session](4.3-recorded-session-replay.md). A real session is replayed and compared frame by frame.
- [4.4 Shared test tools](4.4-shared-test-infrastructure.md). Fixtures, a seeded button generator, saved fingerprints and files left by failed tests.
- [4.5 The hardware test kit](4.5-hardware-test-kit.md). A demo game, a checklist and a results form.

The flow is: a recording goes into the harness, which runs Mesen. The harness checks the time and stack limits, the screen scroll and the frame fingerprints. When a test fails, it leaves files behind. For the hardware test, the demo is built from the same sources, tried in Mesen, then run on a flash cartridge in a real console, and the results go in a file.

![Demo in the split test](images/4.5-demo-split-test.png)

Some things are not done. The emulator tests do not run on the online Linux check yet. Physics and game project test files are placeholders until tasks 6 and 7. The build command for the template game and the Reference_Game is not done. The real hardware run is covered by task 5, and each part guide says what a person must judge by eye and ear.

Terms used in these guides are in [glossary.md](glossary.md) and [../glossary.md](../glossary.md).
