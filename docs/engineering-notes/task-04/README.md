# Task 4 technical notes: the Emulator_Test_Harness spike
Plain guide: [../../task-guides/task-04/README.md](../../task-guides/task-04/README.md)

## What this task is for

Task 4 builds the machinery that runs the ROM in the Mesen emulator with no window, feeds it buttons, measures it, replays sessions, and (4.5) prepares the real-hardware test of the spike gate (R49, R50.2; design 9).

## Glossary

| Term | Plain meaning |
|---|---|
| **Harness** | `test_harness/harness`: Python that starts headless Mesen with a Lua test script and collects PASS/FAIL lines. |
| **Symbol / label file** | Name and address of a ROM variable; the build writes them to `spike.lbl` (`demo.lbl`). Tests read RAM by name. |
| **Recording** | A text file, one line of held buttons per frame. |
| **Frame** | 1/60 s. Frames are counted from 1. |
| **State hash** | One number per frame made from the frame's state; two replays must match. |
| **Scroll check** | `scroll_check.lua`: HUD unscrolled and Playfield scroll equal to the Camera on every frame. |
| **Demo ROM** | The spike built with `-D DEMO`; runs with no harness; goes on the flash cartridge. |

## The parts

| Sub-task | Guide |
|---|---|
| 4.1 | [run a recording in headless Mesen from one command](4.1-headless-mesen-runner.md) |
| 4.2 | [Cycles per frame and stack peaks in every run](4.2-cycle-and-stack-limits.md) |
| 4.3 | [replay a recorded session and compare it frame by frame](4.3-recorded-session-replay.md) |
| 4.4 | [the shared test infrastructure](4.4-shared-test-infrastructure.md) |
| 4.5 | [the hardware test kit (demo ROM, checklist, results file)](4.5-hardware-test-kit.md) |

## How the parts fit together

1. [4.1 Headless Mesen runner](4.1-headless-mesen-runner.md): one command runs a ROM with a Lua test and a recording; RAM by symbol.
2. [4.2 Cycles and stack limits](4.2-cycle-and-stack-limits.md): every run measures frame cycles and both stacks and fails on lag or less than 16 bytes of margin.
3. [4.3 Recorded session replay](4.3-recorded-session-replay.md): the controller mapping and a recorded session whose per-frame hashes repeat.
4. [4.4 Shared test infrastructure](4.4-shared-test-infrastructure.md): fixtures, seeded generator, hash tool, failure artifacts.
5. [4.5 Hardware test kit](4.5-hardware-test-kit.md): the demo ROM, `test_harness/hardware/checklist.md` and `results-template.md`.
```
recording --> harness (Mesen, Lua) --> limits (4.2) + scroll check + hashes (4.3, 4.4) --> artifacts on failure
spike sources --(-D DEMO)--> demo.nes --> Mesen GUI, FCEUX --> Everdrive N8 Pro on a NES-001 --> results file
```

## How to run everything

```sh
.venv/bin/python -m pytest -q test_harness/tests          # all harness tests (long; the soaks are marked and slow)
.venv/bin/python -m pytest -q test_harness/tests/test_demo.py   # task 4.5 only, about 63 s
sh scripts/ci.sh                                           # the full CI run, including the determinism check
.venv/bin/python -m nesbuild build-demo --out build/demo   # the ROM for the hardware test
```

## Open items and not verified

* Emulator tests do not run on the Linux CI runner yet (task 1.3).
* The hardware run of the checklist is task 5; no result exists yet.
* Physics and Game_Project fixtures are placeholders (tasks 6, 7); the template and Reference_Game build command (R49.2) is not done.
* Each guide lists its own open items. The 4.5 guide lists what a person must judge by eye and ear.
