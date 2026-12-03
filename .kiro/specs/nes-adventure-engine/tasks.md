# Implementation Plan: NES Adventure Engine

Tasks follow the four milestones of [milestones.md](milestones.md). Each milestone ends with a checkpoint that must pass before the next milestone starts (R50). Requirement references name the requirement and, where useful, the criterion (R23.8). Design references name the section number from [design.md](design.md), which maps each section to its part file.

Each task has a Verify line. Test tasks are required, not optional.

## Definition of done and test rules

A task is done only when **all** of the following hold. A task marked done without them is reopened.

1. **Its Verify line passes.** Each task names the test, property or measurement that confirms it. Write that test first (or at the same time as the code) and see it fail before the code exists.
2. **The full suite is green.** Host tests and the emulator harness suite pass in CI on the task's commit, including every earlier test. No test is skipped, disabled or loosened to pass.
3. **Negative cases are tested.** Every validation rule has a failing fixture that asserts the exact error text, and a passing fixture at each range boundary. Every state machine has a test for each blocked transition.
4. **Properties run on many inputs.** Host property tests run at least 200 examples. Harness property tests run at least 50 seeded random input sequences of 3600 frames each. A failing seed is stored as a permanent regression recording.
5. **Determinism is checked.** Each harness test replays its recording twice and compares per-frame state hashes. A difference fails the test.
6. **Budgets are checked.** The run reports cycles per frame, peak stack use and RAM use. A budget breach fails the task, and a new figure is written into `ram-budget.md` or `engine/docs/cpu-budget.md`.
7. **Builds are clean.** cc65 and Python code compile with warnings as errors, and the build is byte-identical on a second run.
8. **Bugs get regression tests.** Any bug found later gets a recording or fixture that fails before the fix and passes after it, added in the same commit.
9. **Hardware is the final judge.** Milestone checkpoints run on real hardware. A result that passes the emulator but fails on hardware counts as a failure and is fixed before the milestone closes.
10. **Group checks run before moving on.** Each group of tasks ends with a group check that runs the whole group's tests together, so problems are found before the next group builds on them.
11. **It is documented.** The task's guide exists at the path named in its Docs line, follows the guide layout above, matches the code as built, and lists open items and anything not verified. A task without its guide is reopened.

**Documentation layout.** Guides live in `docs/task-guides/task-NN/`, with a two-digit folder per top-level task (task-01, task-02, task-10). Every sub-task N.M gets its own guide `docs/task-guides/task-NN/N.M-<short-name>.md`, written right after the sub-task passes its Verify line, in "for dummies" style: purpose, short glossary, what was built and where (file paths), how to run or check it, how we know it works, and what is still open or unverified. Every top-level task folder has a `README.md` overview (purpose, glossary shared by its sub-tasks, how the parts fit, how to run everything, open items, links to each sub-task guide), written or updated when the last sub-task of that top-level task completes. A top-level task with no sub-tasks (the checkpoint tasks 5, 15, 22 and 27) gets only `docs/task-guides/task-NN/README.md`.

---

## Milestone 1: Technical spike

Goal: prove the hardware risks (HUD split, vertical wrap, audio, RAM, cycles) on a small ROM before building features (R50.2).

- [x] 1. Repository, toolchain and CI skeleton
  - Docs: docs/task-guides/task-01/README.md (overview, updated when the last sub-task completes)
  - [x] 1.1 Create the repository layout with `engine/`, `build_tool/`, `test_harness/` and `games/` as separate top-level directories
    - Status: done. Layout, pins, `nesbuild versions`, `nesbuild setup-tools` (downloads and verifies the pinned Mesen build) and 9 layout tests pass. A copy of the repository files in an empty directory with a fresh virtualenv built and passed everything with the one command `scripts/ci.sh`.
    - Pin cc65, FamiStudio, Mesen and Python versions in a tools file and print them from the build command
    - Keep milestones.md current as the milestones document
    - Verify: Fresh clone builds with one command on a clean machine; the printed tool versions match the pins; a test fails if any Engine file contains a `games/` path.
    - Docs: docs/task-guides/task-01/1.1-repository-layout.md
    - _Requirements: R1.4, R2.1, R2.7, R2.9, R9.1, R50.1_
    - _Design: 2.1, 2.3_
  - [x] 1.2 Write the ld65 configuration for MMC3 with 8 KB banks, fixed last two banks, and `$8000`/`$A000` windows
    - Status: done. Host checks of the ROM layout plus runtime checks in headless Mesen: calls into banks 0 and 2 return correct values, the previous bank is restored, and 41,000 bank switches over 600 frames with the NMI switching `$A000` every frame gave 0 errors. A deliberately broken NMI gave 32 errors, so the test detects the race.
    - Write the iNES header with mapper 4, battery bit and 8 KB PRG-RAM
    - Write reset code, vectors and bank-switch routines that save and restore the `$8000` select value
    - Declare bank-wrapped calls with `#pragma wrapped-call` and test a call into each window
    - Verify: Harness test calls a function in each banked window and checks the previous bank after return; a stress test fires NMI at random points during bank writes (1000 runs) and the bank state stays valid.
    - Docs: docs/task-guides/task-01/1.2-ld65-mmc3-config.md
    - _Requirements: R9.1, R9.5, R9.6_
    - _Design: 3.1, D4_
  - [x] 1.3 Add a CI job that builds the spike ROM twice and compares hashes
    - Status: GitHub Actions runs `scripts/ci.sh` with the host tests and the determinism check on Ubuntu (cc65 2.19 from apt). Still open, required by R49.10: the emulator tests do not run on Linux CI. Headless Mesen 2.1.1 printed nothing on the Ubuntu runner, with no missing libraries; the cause is unknown. Options: debug the Linux build with more logging, or run the emulator tests on a self-hosted runner. Until then they run only locally.
    - Verify: CI job fails when two builds differ; deliberately inject a timestamp and confirm the job fails, then remove it.
    - Docs: docs/task-guides/task-01/1.3-ci-determinism-check.md
    - _Requirements: R2.4, R5.3, R49.10_
    - _Design: 2.3, 8 (P5)_

- [x] 2. Frame loop and PPU foundation
  - Docs: docs/task-guides/task-02/README.md (overview, updated when the last sub-task completes)
  - [x] 2.1 Implement the NMI handler, main-loop handshake, lag flag and cycle counter hook
    - OAM DMA first, then the PPU update buffer flush, then register setup
    - Cap PPU buffer writes at the vblank budget
    - Verify: Harness records cycles for 3600 frames and asserts no lag flag; a test that adds a deliberate delay triggers the lag flag; PPU buffer cap test writes more than the cap and checks the rest is deferred.
    - Docs: docs/task-guides/task-02/2.1-nmi-handler-frame-loop.md
    - _Requirements: R9.3, R9.7, R9.25_
    - _Design: 3.3_
  - [x] 2.2 Implement the zero-page layout, structure-of-arrays pool macros and the OAM_Shadow_Buffer
    - Use 8×8 Sprites with the background table at `$0000` and the sprite table at `$1000`
    - Verify: Link-map test asserts zero-page and RAM use against the budget table; a static assert fails the build if a pool exceeds its declared size.
    - Docs: docs/task-guides/task-02/2.2-zero-page-pools-oam.md
    - _Requirements: R9.2, R9.6, R9.27_
    - _Design: 3.2_
  - [x] 2.3 Implement the first Scroll_Split with the MMC3 IRQ
    - Set latch, reload and enable once per frame, acknowledge in the handler
    - Write scroll values and CHR banks inside the handler window and find the latch constant empirically
    - Verify: Harness reads PPU scroll on 3600 frames and checks HUD scroll (0,0) and Playfield scroll equal the Camera on every frame; Mesen event viewer screenshot of the split line is stored; the same ROM runs on real hardware at checkpoint 5.
    - Docs: docs/task-guides/task-02/2.3-mmc3-irq-scroll-split.md
    - _Requirements: R45.10, R45.11, R45.12_
    - _Design: 4.2_
  - [x] 2.4 Build one Horizontal_Scrolling spike Room with Streaming
    - Ring of 32 Metatile columns, per-column attribute recomputation from the map, one queue entry per frame
    - Camera follow with central-third rule and clamping
    - Verify: Harness scrolls the whole Room left and right and compares the nametable to the decoded map at every camera step (round-trip P4); a test with Camera speed 8 and 16 checks one queue entry per frame.
    - Docs: docs/task-guides/task-02/2.4-horizontal-streaming-room.md
    - _Requirements: R10.12 to R10.20, R9.15 to R9.18_
    - _Design: 4.1, 4.4, 5.19_
  - [x] 2.5 Build one Vertical_Scrolling spike Room with the HUD rows excluded from the ring
    - Implement the 28-slot ring, slot-based attribute pairing and the second scroll write at the wrap point
    - Cover every distance to the wrap from 1 to 207 scanlines
    - Verify: Harness drives the Camera through every distance to the wrap point (1 to 207 scanlines) and compares the screen against the expected rows; PPU scroll check (2.6) passes for every case; no HUD row appears in the Playfield.
    - Docs: docs/task-guides/task-02/2.5-vertical-room-second-split.md
    - _Requirements: R45.17, R45.20, R10.18, R10.19_
    - _Design: 4.3_
  - [x] 2.6 Write the PPU scroll check (HUD unscrolled, Playfield scrolled on every frame) as a Lua test
    - Verify: The check fails when a test ROM scrolls the HUD or leaves the Playfield unscrolled.
    - Docs: docs/task-guides/task-02/2.6-ppu-scroll-check.md
    - _Requirements: R45.14_
    - _Design: 8 (P36)_
  - [x] 2.7 Group check: video foundation
    - Verify: Run the PPU scroll check, the nametable round-trip test and a 20-minute soak recording on both Room types; require zero lag frames and every earlier test still green.
    - Run before starting the next task group
    - Docs: docs/task-guides/task-02/2.7-video-group-check.md

- [x] 3. Audio spike
  - Docs: docs/task-guides/task-03/README.md (overview, updated when the last sub-task completes)
  - [x] 3.1 Link the FamiStudio engine into the fixed bank and play one track and one sound effect from the NMI
    - Note: 3.1 pins FamiStudio 4.5.4 (the ca65 engine is vendored from the source tree at that tag; checksums in `tools.toml`); 3.2 decides only the conversion method (DR3).
    - Map the music bank at `$A000` in the NMI and restore the previous bank
    - Record the Sound_Engine RAM and ROM size
    - Verify: Harness plays 10 seconds and asserts the APU registers change each frame; a sound effect mutes only its own channel and the music resumes without restarting; bank state is correct after every NMI.
    - Docs: docs/task-guides/task-03/3.1-famistudio-sound-engine.md
    - _Requirements: R5.6, R46.4, R46.8, R46.10_
    - _Design: 5.12_
  - [x] 3.2 Decide the audio conversion method
    - Test whether the FamiStudio command line reads the text export, then pick the command line or a converter
    - Record the result in design.md section 12 (DR3)
    - Verify: A test converts the sample export, builds the ROM twice and compares hashes; the decision is recorded in design.md section 12 (DR3).
    - Docs: docs/task-guides/task-03/3.2-audio-conversion-method.md
    - _Requirements: R46.8, R50.2_
    - _Design: 12_

- [x] 4. Emulator_Test_Harness spike
  - Docs: docs/task-guides/task-04/README.md (overview, updated when the last sub-task completes)
  - [x] 4.1 Run Mesen headless with a Lua script from one command
    - Status: started early because task 1.2 needed it. Done: headless Mesen run from Python, symbol lookup from the label file, RAM reads by symbol, pass or fail through the exit code. Task 4.1 added the input recording reader (`harness/recording.py`), the Lua input feed, RAM write test, `python -m harness run` and a controller read in the spike ROM. Not yet done: building the template and Reference_Game for the command (R49.2).
    - Read an input recording one line per frame
    - Read and write RAM by symbol from the symbol file
    - Verify: One command runs a recording and exits 0; a failing assertion makes it exit non-zero and print the test name and reason; RAM read by symbol returns the expected value.
    - Docs: docs/task-guides/task-04/4.1-headless-mesen-runner.md
    - _Requirements: R49.1, R49.3, R49.4_
    - _Design: 9.2_
  - [x] 4.2 Measure cycles per frame, peak hardware stack and peak software stack in every run
    - Fail a run that exceeds one NMI interval or comes within 16 bytes of a stack limit
    - Verify: A ROM with a deliberate overrun fails with the frame number and cycles; a ROM with a deep call stack fails the 16-byte margin check.
    - Docs: docs/task-guides/task-04/4.2-cycle-and-stack-limits.md
    - _Requirements: R9.25, R49.8, R49.9_
    - _Design: 9.2_
  - [x] 4.3 Run one recorded session through the spike ROM
    - Verify: The recorded session replays twice and produces identical per-frame state hashes.
    - Docs: docs/task-guides/task-04/4.3-recorded-session-replay.md
    - _Requirements: R50.2_
  - [x] 4.4 Build the shared test infrastructure
    - Fixture library (Rooms, physics files, Game_Projects, input recordings), a seeded generator for random input sequences, a per-frame state-hash tool, and failure artifacts (the recording and a RAM dump) saved by CI
    - Verify: Fixtures (rooms, physics files, recordings) load in both host and harness tests; the seeded generator reproduces a failing sequence from its seed; a failing harness test saves its recording and a RAM dump as artifacts.
    - Docs: docs/task-guides/task-04/4.4-shared-test-infrastructure.md
    - _Requirements: R49.3, R49.4, R49.5, R49.6_
    - _Design: 9.1, 9.2_
  - [x] 4.5 Build the hardware test kit for the spike gate: a demo mode ROM, the spike Hardware_Test_Checklist and a results file
    - Add a demo build of the spike ROM that runs with no harness: skip the bank stress loop, turn rendering on, and cycle on a timer through the split test, the Horizontal_Scrolling Room and the Vertical_Scrolling Room, with the Camera sweeping each Room end to end and the vertical Room passing every distance to the wrap point (1 to 207 scanlines); the music plays throughout
    - Show the current mode and a frame or cycle counter in the HUD_Band so a phone video shows which test was on screen; let the controller pause and step to the next mode
    - Keep the harness build unchanged; the demo is a build option of the same sources, and its ROM is the file copied to the flash cartridge
    - Write `test_harness/hardware/checklist.md` with the spike items (boot, split stable in each mode, no HUD rows in the Playfield at the wrap point, smooth Streaming, steady music tempo), each with what the tester should see and what counts as a failure, and a results file template with the R49.16 fields (date, ROM build identifier, hardware, tester, pass or fail per item) plus console model, cartridge, firmware and mapper core version (R49.12)
    - Verify: A harness test boots the demo ROM with no RAM writes from the script, checks that it reaches every mode in order and that the shared PPU scroll check passes in each, and checks that the HUD_Band shows the mode; the demo ROM builds byte-identical twice; the checklist and results template exist and name every spike item.
    - Docs: docs/task-guides/task-04/4.5-hardware-test-kit.md
    - _Requirements: R49.11, R49.12, R49.13, R49.16, R50.2_
    - _Design: 9.3, 4.2, 4.3_

- [-] 5. Checkpoint: spike gate
  - Run the demo ROM of task 4.5 on real hardware (NES-001 and Everdrive N8 Pro) with the checklist of 4.5, confirm a stable split in each Room_Type, and commit the filled-in results file
  - Record measured RAM, fixed-bank size and cycles in `ram-budget.md` and `engine/docs/cpu-budget.md`
  - Fill in decisions DR1, DR2, DR5 and DR6 in design.md section 12
  - Resolve any budget breach in the requirements before Milestone 2 (R50.5)
  - Docs: docs/task-guides/task-05/README.md
  - _Requirements: R50.2, R50.5, R9.24, R9.26_
  - _Design: 3.2, 3.4, 12_

---

## Milestone 2: Vertical slice

Goal: 8 Rooms, 1 Area, 2 Abilities, 3 Enemy Archetypes, 1 Boss, 1 Save_Point, HUD, audio, and an Auto_Save on an Ability pickup (R50.3).

### Build_Tool core

- [ ] 6. Build_Tool foundation
  - Docs: docs/task-guides/task-06/README.md (overview, updated when the last sub-task completes)
  - [ ] 6.1 Create the Python package and the single documented build command
    - Stage runner that stops on the first failing stage, prints the stage name and exits non-zero
    - Write all output under `build/<project>/` and leave the Engine directory untouched
    - Verify: Host test runs the build on the template and checks the exit codes, the stage name in the failure output and that the Engine directory is unchanged (hash before and after).
    - Docs: docs/task-guides/task-06/6.1-.md
    - _Requirements: R2.3, R2.6, R2.7, R1.5_
    - _Design: 2.2, 2.4_
  - [ ] 6.2 Implement the YAML and Tiled JSON loaders with file and line information
    - Config_Error with file, field path, expected value and found value
    - Collect all errors in a stage before exiting, and write no ROM on any error
    - Read Room_Type, dimensions, Metatile layer, placements, Doorways and entry positions from Tiled maps
    - Verify: One host test per syntax and schema error type checks file, line and field text; a test with five errors in different files reports all five; no .nes file exists after any error.
    - Docs: docs/task-guides/task-06/6.2-.md
    - _Requirements: R3.3, R3.4, R4.2, R4.3, R4.10, R4.11, R4.12_
    - _Design: 2.5_
  - [ ] 6.3 Implement Schema loading and validation for the file types the slice needs
    - Write Schemas for game, starting_state, physics, abilities, weapons, items, enemies, bosses, areas, connections, hud, audio, text
    - Add reference resolution, duplicate detection and Archetype parameter defaults
    - Verify: Each Schema has a valid fixture and at least one invalid fixture per rule; unresolved and duplicate identifiers are reported with both files named.
    - Docs: docs/task-guides/task-06/6.3-.md
    - _Requirements: R3.1, R3.2, R3.6, R4.1, R4.4, R4.5, R7.5, R7.7, R7.8, R7.9_
    - _Design: 2.2, 6.5_
  - [ ] 6.4 Write host tests for YAML and Tiled round trips and for the exact text of each error
    - Verify: Hypothesis tests run 200 examples each for the YAML and Tiled round trips.
    - Docs: docs/task-guides/task-06/6.4-.md
    - _Requirements: R3.7, R3.8, R4.2 to R4.7_
    - _Design: 8 (P1, P2), 9.1_
  - [ ] 6.5 Group check: Build_Tool core
    - Verify: Run the full pytest suite and require coverage of the loader and validator at 90 percent or more and all earlier tests green.
    - Run before starting the next task group
    - Docs: docs/task-guides/task-06/6.5-.md

- [ ] 7. Content_Pipeline stages for the slice
  - Docs: docs/task-guides/task-07/README.md (overview, updated when the last sub-task completes)
  - [ ] 7.1 Convert physics values to Fixed_Point_8_8, validate ranges, and implement the Python Physics_Step model
    - Compute and print the Physics_Report from simulation
    - Reject a Full_Jump below 16 or above 96 pixels
    - Verify: Host tests cover the range boundaries of every physics field (below, at, above); the Python model and the Engine agree on the jump height within 1 pixel (P7); the Physics_Report for the Reference_Game values prints 57.75 pixels.
    - Docs: docs/task-guides/task-07/7.1-.md
    - _Requirements: R15.1 to R15.12, R6.29, R6.30_
    - _Design: 5.1, 5.15_
  - [ ] 7.2 Build the Metatile_Table, Room_Header, Metatile_Map and Room blob emitters
    - Validate Metatile indices, Room dimensions, Doorway rules and Entry_Position rules
    - Assign Fade_Transition or Transition_Scroll to each Doorway
    - Verify: A table of invalid rooms (bad index, wrong size, missing reciprocal, bad entry position) each yields the expected Config_Error; a test checks the Fade or Scroll decision for every combination of axis and Area.
    - Docs: docs/task-guides/task-07/7.2-.md
    - _Requirements: R5.4, R9.9, R9.10, R9.11, R9.13, R9.19, R10.6, R10.9 to R10.11, R11.1 to R11.3, R11.6 to R11.9, R11.12 to R11.19, R4.6, R4.7_
    - _Design: 6.2, 6.3_
  - [ ] 7.3 Implement the PNG to CHR converter, the Area palette assignment and the HUD reservation
    - Reserve background palette 3 for the HUD
    - Verify: A PNG fixture with too many colors per tile is rejected; the CHR output is decoded and compared pixel for pixel with the source.
    - Docs: docs/task-guides/task-07/7.3-.md
    - _Requirements: R3.5, R5.5, R45.12_
    - _Design: 4.2_
  - [ ] 7.4 Implement the bank packer, the map file, the symbol file, the Flag_Index assignment and the Defeated_Flag assignment
    - Pack Room blobs first-fit in Room-index order
    - Verify: Host test checks Flag_Index and Defeated_Flag values for a fixture project and that they do not change when files are listed in a different order.
    - Docs: docs/task-guides/task-07/7.4-.md
    - _Requirements: R5.8, R5.9, R6.14, R6.18, R6.24, R6.7_
    - _Design: 2.3, 3.1_
  - [ ] 7.5 Implement the Limit_Report
    - Include RAM, ROM, flag, save and per-Room scanline figures
    - Report and enforce the per-song limit per Game_Project: the worst `famistudio_update` tick of each music track, with the game's configured number of effect streams busy, must be at most 3,700 cycles (DR9). Over it is a Config_Error naming the song, track, pattern and row of the worst tick. The harness measures it today (`test_harness/harness/song_limit.py`); the Build_Tool does not run an emulator, so it needs a measurement step run by the harness or a conservative static estimate
    - Verify: Golden-file test for the Limit_Report of the template; a test with RAM forced over 2048 bytes yields the Config_Error with the largest contributors named.
    - Docs: docs/task-guides/task-07/7.5-.md
    - _Requirements: R2.8, R6.1 to R6.6, R6.9 to R6.12, R6.15, R6.19 to R6.22, R6.25 to R6.28, R6.31, R6.32, R6.35_
    - _Design: 2.6_
  - [ ] 7.6 Generate `config_generated.h`, the Archetype dispatch switch and the Hook_Table
    - Generate `switch` statements only, with no function-pointer tables
    - Keep every game-specific value out of Engine sources and read content from tables only
    - Verify: Generated C compiles with warnings as errors; a test greps the output for function-pointer tables and finds none.
    - Docs: docs/task-guides/task-07/7.6-.md
    - _Requirements: R1.1, R1.2, R5.1, R5.2, R5.7, R8.4, R31.20_
    - _Design: 5.6, 6.4_
  - [ ] 7.7 Write host tests for determinism and table round trips
    - Verify: Hypothesis property tests run 200 examples each for table decoding and byte-identical builds.
    - Docs: docs/task-guides/task-07/7.7-.md
    - _Requirements: R5.3, R5.10, R9.18, R15.12, R28.24_
    - _Design: 8 (P3 to P6, P22)_
  - [ ] 7.8 Group check: pipeline
    - Verify: Build the template twice, compare hashes, compare the Limit_Report with its golden file and run the full host suite.
    - Run before starting the next task group
    - Docs: docs/task-guides/task-07/7.8-.md

### Engine core

- [ ] 8. Collision and Player movement
  - Docs: docs/task-guides/task-08/README.md (overview, updated when the last sub-task completes)
  - [ ] 8.1 Write the assembly Metatile lookup and the C-callable interface
    - Document the routine in `engine/docs/asm-routines.md`
    - Remove the `initlib` call from crt0.s (DR6; about 37 bytes of RAM); confirm with the full suite that nothing relies on cc65 constructors, and record the RAM figure.
    - Verify: Harness test compares the lookup against a reference Python lookup for 10,000 random positions in several Rooms; routine timing is recorded against its cycle budget.
    - Docs: docs/task-guides/task-08/8.1-.md
    - _Requirements: R9.12, R9.14, R9.23_
    - _Design: 5.2_
  - [ ] 8.2 Implement the Physics_Step: input, horizontal move and resolve, vertical move and resolve, state update
    - Solid and platform rules, Drop_Through, corner landing, clamps
    - Place code per DR5: only the interrupt core, bank switching, Sound_Engine, Collision_System, runtime, dispatch and fixed tables in the fixed banks; subsystems in code banks, one banked call per subsystem per frame.
    - Verify: Harness tests: flush landing on a corner, platform from above and below, ceiling bump, wall slide; invariant tests P9 over 50 random input sequences of 3600 frames.
    - Docs: docs/task-guides/task-08/8.2-.md
    - _Requirements: R17.1 to R17.17_
    - _Design: 5.2, 5.4_
  - [ ] 8.3 Implement ground and air movement, jumping, Coyote_Time, Jump_Buffer and the landing frame
    - Verify: Harness tests: Coyote_Time at 0, 4 and 15; Jump_Buffer at 0, 4 and 15; tap and full jump heights match the Physics_Report; P8 over 50 random sequences.
    - Docs: docs/task-guides/task-08/8.3-.md
    - _Requirements: R16.1 to R16.20_
    - _Design: 5.15_
  - [ ] 8.4 Implement the Player state machine and its transition table
    - `switch` dispatch on one State_Byte, one transition per step, blocked transitions
    - Pause and controller mapping
    - Read the controller until two consecutive reads match (the standard fix for DMC DMA corrupting $4016 reads), and test it with a harness fault that corrupts one read.
    - Verify: A table-driven test attempts every transition from every state and compares with the documented table (including blocked ones); P12 runs over 50 random sequences.
    - Docs: docs/task-guides/task-08/8.4-.md
    - _Requirements: R22.1 to R22.13, R31.18_
    - _Design: 5.4_
  - [ ] 8.5 Implement extra airborne jumps and damage with Knockback and invincibility
    - Verify: Harness tests: extra jump count, damage direction on equal centers, invincibility frames, Knockback blocked input; death at zero Health.
    - Docs: docs/task-guides/task-08/8.5-.md
    - _Requirements: R18.1, R18.2, R19.1 to R19.4_
    - _Design: 5.15_
  - [ ] 8.6 Write harness tests for the movement and collision properties
    - Verify: This task is the test suite for 8.2 to 8.5 and must run in CI.
    - Docs: docs/task-guides/task-08/8.6-.md
    - _Requirements: R16.17 to R16.20, R17.16, R17.17, R15.13, R22.11_
    - _Design: 8 (P7 to P9, P12)_
  - [ ] 8.7 Group check: movement and collision
    - Verify: Replay every movement recording twice and require identical per-frame state hashes (P21); run the full harness suite and check the cycle budget.
    - Run before starting the next task group
    - Docs: docs/task-guides/task-08/8.7-.md

- [ ] 9. Rooms, Camera and transitions
  - Docs: docs/task-guides/task-09/README.md (overview, updated when the last sub-task completes)
  - [ ] 9.1 Implement Room load, the Camera and the Doorway trigger test
    - Verify: Harness test: Camera stays within the central third and clamps at both bounds; a Doorway test with and without the movement direction.
    - Docs: docs/task-guides/task-09/9.1-.md
    - _Requirements: R10.1 to R10.8, R10.12 to R10.17, R11.4, R11.5, R11.11_
    - _Design: 4.1, 5.19_
  - [ ] 9.2 Implement Transition_Scroll
    - Linear Player carry, outgoing sprites, streaming, mirroring switch, exact end position
    - Verify: Harness test checks every frame of a transition: scroll step, Player position, no gap in the nametable and final position equals the Entry_Position (P35) for each Transition_Speed 1, 2, 4 and 8.
    - Docs: docs/task-guides/task-09/9.2-.md
    - _Requirements: R12.1 to R12.17_
    - _Design: 4.5_
  - [ ] 9.3 Implement Fade_Transition and Direct_Load
    - Palette fade that leaves HUD palette 3 alone and a row-per-frame destination load
    - Build the fade palettes directly in the PPU queue entry, not in a separate 32-byte buffer (DR6).
    - Verify: Harness test: palette 3 unchanged on every fade frame; transition length equals 2 x fade + load frames; Direct_Load leaves the Player standing with zero velocity.
    - Docs: docs/task-guides/task-09/9.3-.md
    - _Requirements: R13.1 to R13.5, R14.17 to R14.21_
    - _Design: 4.6, 4.7_
  - [ ] 9.4 Implement the common transition rules
    - Freeze entities and timers, ignore input and pause, fire hooks, switch Area music
    - Verify: Harness test: during a transition, hashes of Enemy, projectile and timer RAM are unchanged and no damage is applied; hook order is exit, then enter.
    - Docs: docs/task-guides/task-09/9.4-.md
    - _Requirements: R14.1 to R14.16, R14.22_
    - _Design: 5.19_
  - [ ] 9.5 Write harness tests for transitions
    - Verify: This task is the test suite for 9.1 to 9.4 and must run in CI.
    - Docs: docs/task-guides/task-09/9.5-.md
    - _Requirements: R12.17, R45.14_
    - _Design: 8 (P35, P36)_
  - [ ] 9.6 Group check: rooms and transitions
    - Verify: Run a recorded session through all Doorway kinds (scroll, fade, direct) and check the HUD, audio continuity and full harness suite.
    - Run before starting the next task group
    - Docs: docs/task-guides/task-09/9.6-.md

- [ ] 10. Combat and Enemies for the slice
  - Docs: docs/task-guides/task-10/README.md (overview, updated when the last sub-task completes)
  - [ ] 10.1 Implement Weapons, projectiles, aiming, Ammo and the Ammo_Warning
    - Include melee Swings, the Melee_Hitbox and projectile Archetypes (straight and timed detonation)
    - Verify: Harness tests: all four aim directions, fire interval, max projectiles, Ammo spend, Ammo_Warning with no state change (P15), melee hits each target once (P14).
    - Docs: docs/task-guides/task-10/10.1-.md
    - _Requirements: R7.3, R23.1 to R23.17, R23.22_
    - _Design: 5.5, 5.21_
  - [ ] 10.2 Implement the Enemy_Pool, the Lifecycle_State machine, contact damage, hit reactions and the shared damage function
    - Verify: Harness tests: every Lifecycle_State transition against the table (P13); hit reaction timing; armored and invulnerable hits leave Health unchanged (P17).
    - Docs: docs/task-guides/task-10/10.2-.md
    - _Requirements: R24.1 to R24.7, R26.1 to R26.13, R27.3, R27.4, R31.1 to R31.13_
    - _Design: 5.6, 5.17_
  - [ ] 10.3 Implement the Patrol, Shooter and Sine_Flyer Archetypes
    - Verify: Per-Archetype harness tests with scripted Player positions: Patrol reverses at edges, Shooter spacing at least the fire interval, Sine_Flyer offset within 1 pixel.
    - Docs: docs/task-guides/task-10/10.3-.md
    - _Requirements: R7.1, R7.2, R25.1 to R25.12_
    - _Design: 5.16_
  - [ ] 10.4 Implement Enemy_Random and the spawn and despawn system with the Spawn_Queue
    - Verify: Harness tests: defeat, leave, return gives one Enemy at the original position (P19); spawn order by distance; deferral when the pool or the sprite budget is full; same seed gives the same Enemy_Random sequence (P18).
    - Docs: docs/task-guides/task-10/10.4-.md
    - _Requirements: R27.6 to R27.14, R29.1 to R29.26_
    - _Design: 5.6_
  - [ ] 10.5 Write harness tests for combat and spawning
    - Verify: This task is the test suite for 10.1 to 10.4 and must run in CI.
    - Docs: docs/task-guides/task-10/10.5-.md
    - _Requirements: R23.19 to R23.21, R23.23, R26.19, R26.20, R26.21, R26.24, R26.25, R29.29, R29.30_
    - _Design: 8 (P14 to P19)_
  - [ ] 10.6 Group check: combat and enemies
    - Verify: Run a 5-minute scripted fight with the Max_Active_Enemies cap reached; check pool RAM, cycles and the full harness suite.
    - Run before starting the next task group
    - Docs: docs/task-guides/task-10/10.6-.md

- [ ] 11. Boss, items and flags for the slice
  - Docs: docs/task-guides/task-11/README.md (overview, updated when the last sub-task completes)
  - [ ] 11.1 Implement the Boss_Slot, the Boss_Vulnerable_Flag, title card, exit sealing and the defeat sequence
    - Verify: Harness tests: seal on entry, no recreation after defeat (P31), title card only on first entry, hit rejection when not vulnerable.
    - Docs: docs/task-guides/task-11/11.1-.md
    - _Requirements: R31.14 to R31.17, R32.1 to R32.8, R33.1 to R33.4, R33.15_
    - _Design: 5.7, 5.21_
  - [ ] 11.2 Implement the Phase_Runner Boss_Archetype
    - Verify: Harness test: phase changes at each Health threshold and never goes backward.
    - Docs: docs/task-guides/task-11/11.2-.md
    - _Requirements: R34.1 to R34.4_
    - _Design: 5.7_
  - [ ] 11.3 Implement Items, Drops, Drop_Eviction, Placed_Items and reward persistence
    - Verify: Harness tests: Drop_Eviction order, expiry at exactly Drop_Lifetime, protected Items never evicted, reward appears once (P29, P30).
    - Docs: docs/task-guides/task-11/11.3-.md
    - _Requirements: R40.3 to R40.8, R41.1 to R41.4, R42.1 to R42.18, R43.1 to R43.11_
    - _Design: 5.8, 5.18, 5.21_
  - [ ] 11.4 Implement the Ability_Mask, Ability pickup and the Ability_Gate
    - Verify: Harness tests: gate is solid without the Ability and passable with it; Ability pickup sets the bit and the Collected_Flag on the same frame.
    - Docs: docs/task-guides/task-11/11.4-.md
    - _Requirements: R39.1 to R39.6, R39.8, R39.10, R7.4_
    - _Design: 5.3, 5.8_
  - [ ] 11.5 Write harness tests for flags, rewards and drops
    - Verify: This task is the test suite for 11.1 to 11.4 and must run in CI.
    - Docs: docs/task-guides/task-11/11.5-.md
    - _Requirements: R42.20 to R42.22, R43.13 to R43.16, R32.5_
    - _Design: 8 (P29 to P31)_
  - [ ] 11.6 Group check: Boss, items and flags
    - Verify: Run a scripted Boss fight, death, respawn and Continue, and check the flags after each step against the expected table.
    - Run before starting the next task group
    - Docs: docs/task-guides/task-11/11.6-.md

- [ ] 12. Save system
  - Docs: docs/task-guides/task-12/README.md (overview, updated when the last sub-task completes)
  - [ ] 12.1 Implement the Save_Record layout, CRC, alternating slots, write-enable window, read-back and retry
    - Verify: Host test of the CRC and the record layout against a reference implementation; harness test of two alternating slots across 300 saves including counter wraparound.
    - Docs: docs/task-guides/task-12/12.1-.md
    - _Requirements: R44.1, R44.7 to R44.9, R44.11 to R44.14, R44.18 to R44.20, R44.25 to R44.28_
    - _Design: 5.9_
  - [ ] 12.2 Implement Continue, New Game, corrupt-save handling, death restore from SRAM, Checkpoints and Auto_Save
    - Verify: Harness tests: Continue picks the newest valid slot; corrupt slot handling; death restores from SRAM; Auto_Save position and flags.
    - Docs: docs/task-guides/task-12/12.2-.md
    - _Requirements: R44.2 to R44.6, R44.15 to R44.17, R44.22 to R44.24, R44.30, R40.1, R40.2, R47.4_
    - _Design: 5.9, 5.21_
  - [ ] 12.3 Write the per-byte power-loss test and the round-trip and persistence tests
    - Verify: The power-loss test interrupts a save after every byte for both save kinds, resets, and checks that Continue gives the old or the new record and never a partial one (P34).
    - Docs: docs/task-guides/task-12/12.3-.md
    - _Requirements: R44.10, R44.21, R44.29, R49.7_
    - _Design: 8 (P32 to P34)_
  - [ ] 12.4 Group check: saves
    - Verify: Run the power-loss test for both save kinds and a 300-save endurance run.
    - Run before starting the next task group
    - Docs: docs/task-guides/task-12/12.4-.md

- [ ] 13. Presentation for the slice
  - Docs: docs/task-guides/task-13/README.md (overview, updated when the last sub-task completes)
  - [ ] 13.1 Implement the HUD rows, dirty-flag redraw, Health bar, Ammo counter, weapon icon, Boss bar and Ammo flash
    - Keep the HUD update inside the remaining PPU buffer budget
    - Measure the main-loop cost of `ppu_queue` per entry and per byte before building on it. Task 4.2 found that the spike's test routine `queue_test_writes` took 43,105 cycles of logic to queue 20 to 40 entries in one frame (see docs/task-guides/task-04/4.2-cycle-and-stack-limits.md), which suggests 1,000 or more cycles per entry. Record the figure in engine/docs/cpu-budget.md and speed up `ppu_queue` if a per-frame HUD update would not fit the frame budget.
    - Verify: Harness test reads the HUD nametable rows after each event (damage, pickup, weapon change, Boss start) and compares them with expected tiles; an update-budget test checks the PPU buffer never exceeds its cap.
    - Docs: docs/task-guides/task-13/13.1-.md
    - _Requirements: R45.1 to R45.9, R45.13, R45.15, R45.16_
    - _Design: 5.10_
  - [ ] 13.2 Implement the Minimap with Room positions
    - Add the Minimap position field, the overlap check and the ROM grid
    - Verify: Harness test: walk through Rooms and compare Minimap tiles with expected states; a host test rejects overlapping Minimap positions.
    - Docs: docs/task-guides/task-13/13.2-.md
    - _Requirements: R10.4, R45.5, R45.6, R45.18, R45.19_
    - _Design: 5.10_
  - [ ] 13.3 Implement the Sprite_Budget, the OAM builder, Flicker_Policy and the Playfield offset
    - Verify: Harness test with maximum sprites: Player entries first, each category within budget, every sprite appears exactly once (P20), no Playfield sprite row above the Playfield top.
    - Docs: docs/task-guides/task-13/13.3-.md
    - _Requirements: R30.1 to R30.17, R30.20 to R30.23, R9.4_
    - _Design: 5.11_
  - [ ] 13.4 Implement audio events, priorities, jingles and music switching
    - Verify: Harness tests: sound priority (higher wins, equal drops), jingle pauses and resumes the music, Boss music starts within one frame.
    - Docs: docs/task-guides/task-13/13.4-.md
    - _Requirements: R46.1 to R46.6, R46.9, R46.11, R46.12_
    - _Design: 5.12, 5.21_
  - [ ] 13.5 Implement text conversion, the character map and the message screen
    - Verify: Host test rejects unmapped characters; harness test compares the drawn message tiles with the expected tiles.
    - Docs: docs/task-guides/task-13/13.5-.md
    - _Requirements: R47.1 to R47.3, R39.4_
    - _Design: 5.13, 3.5_
  - [ ] 13.6 Implement the Game_Hooks mechanism and the hook events
    - Verify: Harness test: each hook event fires with the documented arguments in the documented order; a hook that overruns the frame is reported by name; unregistered events do nothing.
    - Docs: docs/task-guides/task-13/13.6-.md
    - _Requirements: R8.1 to R8.8, R8.10_
    - _Design: 5.14_
  - [ ] 13.7 Group check: presentation
    - Verify: Run a full-feature recording (HUD, sprites at the budget limit, audio events) and require zero lag frames and the full harness suite green.
    - Run before starting the next task group
    - Docs: docs/task-guides/task-13/13.7-.md

- [ ] 14. Template Game_Project and slice content
  - Docs: docs/task-guides/task-14/README.md (overview, updated when the last sub-task completes)
  - [ ] 14.1 Create the template Game_Project that boots to a playable Room
    - Verify: The template builds with no warnings and the harness boots it, walks and jumps for 600 frames.
    - Docs: docs/task-guides/task-14/14.1-.md
    - _Requirements: R2.2, R2.5_
    - _Design: 5.20_
  - [ ] 14.2 Create the Reference_Game slice with the content listed in R50.3
    - Include a dead-end Room that holds an Item
    - Verify: The slice builds with no Config_Errors; the Limit_Report is checked against the R50.3 minimums by a script.
    - Docs: docs/task-guides/task-14/14.2-.md
    - _Requirements: R10.21, R50.3, R48.1 to R48.4_
    - _Design: 5.20_

- [ ] 15. Checkpoint: slice gate
  - Every applicable harness test passes, including the save power-loss test
  - The full Hardware_Test_Checklist passes on real hardware and the results file is committed
  - Re-measure RAM and cycles against the budgets (R50.5)
  - Docs: docs/task-guides/task-15/README.md
  - _Requirements: R50.4, R49.11 to R49.17, R9.8_
  - _Design: 9.3, 10_

---

## Milestone 3: Engine feature complete

Goal: Requirements 1 to 47 and 49 implemented and tested against the template and test fixtures.

- [ ] 16. Remaining Build_Tool validation
  - Docs: docs/task-guides/task-16/README.md (overview, updated when the last sub-task completes)
  - [ ] 16.1 Implement reachability and the gate fixpoint
    - Parse the `guards` list of each Ability_Gate and compute reachable Rooms and Items
    - Verify: Host tests on fixture worlds: a gate needing an Ability with no source is reported; an unreachable Room is reported; a solvable world passes; one-way Doorways respected.
    - Docs: docs/task-guides/task-16/16.1-.md
    - _Requirements: R4.8, R4.9, R39.3, R39.7, R39.11 to R39.13_
    - _Design: 5.20_
  - [ ] 16.2 Implement the remaining Limit_Report checks and Build_Tool warnings
    - Scanline analysis, placement density, drops budget, Fade_Transition duration, override limit, Metatile twins
    - Verify: Each check has a fixture that triggers it and one that does not; warnings do not change the exit status.
    - Docs: docs/task-guides/task-16/16.2-.md
    - _Requirements: R6.8, R6.11, R6.13, R6.16, R6.17, R6.23, R6.33, R6.34, R6.36, R11.20, R13.5, R29.27, R29.28, R30.18, R30.19, R42.19_
    - _Design: 2.6, 5.20_
  - [ ] 16.3 Implement the remaining validation rules
    - Enemy, Boss, Miniboss, Weapon, Hit_Reaction, Item, HUD, audio and text checks
    - Verify: Every rule has a failing fixture asserting the exact message, plus a passing fixture at each boundary.
    - Docs: docs/task-guides/task-16/16.3-.md
    - _Requirements: R12.2, R12.3, R15.7 to R15.10, R18.11, R19.4, R23.18, R24.8 to R24.15, R26.15 to R26.18, R26.22, R29.2, R29.3, R30.2 to R30.5, R33.5, R33.6, R33.9, R33.14, R34.2, R34.11, R35.8, R35.11, R36.8, R36.18, R36.20, R38.5, R38.11, R38.14 to R38.17, R40.9, R41.5, R41.6, R42.2, R42.7, R42.8, R43.12, R45.7, R46.7, R47.3_
    - _Design: 5.20_
  - [ ] 16.4 Implement custom Archetype registration, validation and code generation
    - Enemy and boss sections of the Archetypes_File, link checks, bank placement, index assignment, limits and Behavior_State_Count
    - Verify: Fixtures for each Archetypes_File error; a build with a custom Archetype links and calls it; a hook that calls into another switchable bank fails at link time.
    - Docs: docs/task-guides/task-16/16.4-.md
    - _Requirements: R7.11, R28.1 to R28.21, R37.1 to R37.17, R31.19 to R31.25, R8.7_
    - _Design: 5.14, 6.4_
  - [ ] 16.5 Write host tests for every new validation rule and for the Archetypes_File round trip
    - Verify: This task is the test suite for 16.1 to 16.4 and must run in CI with coverage reporting.
    - Docs: docs/task-guides/task-16/16.5-.md
    - _Requirements: R28.23, R37.19, R49.6_
    - _Design: 8 (P1), 9.1_

- [ ] 17. Remaining Enemy and Boss behavior
  - Docs: docs/task-guides/task-17/README.md (overview, updated when the last sub-task completes)
  - [ ] 17.1 Implement the Hopper, Charger, Dropper, Turret and Chaser Archetypes
    - Verify: Per-Archetype harness tests with scripted Player tracks (Hopper apex within 1 pixel, Charger direction fixed, Dropper return, Turret 8 directions, Chaser turn limit).
    - Docs: docs/task-guides/task-17/17.1-.md
    - _Requirements: R25.13 to R25.34_
    - _Design: 5.16_
  - [ ] 17.2 Implement Enemy melee Weapons, armor, Invulnerable_Flag and the Enemy projectile rules
    - Verify: Harness tests: melee damage once per attack and not before startup; armor tables; projectile skip when the category is full.
    - Docs: docs/task-guides/task-17/17.2-.md
    - _Requirements: R24.11 to R24.20, R26.11 to R26.14, R26.23, R27.1, R27.2, R31.27, R31.28_
    - _Design: 5.17_
  - [ ] 17.3 Implement building-block attacks for Bosses and the Duelist
    - Verify: Harness test P23: a Boss using an Enemy_Archetype matches an Enemy with the same parameters frame by frame; Duelist timing P27.
    - Docs: docs/task-guides/task-17/17.3-.md
    - _Requirements: R7.10, R33.7 to R33.12, R33.16, R34.5 to R34.10, R34.12_
    - _Design: 5.7_
  - [ ] 17.4 Implement the Arena_Hazard and Weak_Point Archetypes with the override list
    - Verify: Harness tests: Arena_Hazard has at most one active hazard (P28) and restores the Metatiles; Weak_Point health changes only when exposed (P24).
    - Docs: docs/task-guides/task-17/17.4-.md
    - _Requirements: R35.1 to R35.15, R6.33_
    - _Design: 5.3, 5.7_
  - [ ] 17.5 Implement the Segmented and Summoner Archetypes
    - Verify: Harness tests: Segmented part Health and defeat condition (P25); Summoner vulnerability and Max_Active_Enemies limit (P26).
    - Docs: docs/task-guides/task-17/17.5-.md
    - _Requirements: R36.1 to R36.19_
    - _Design: 5.7_
  - [ ] 17.6 Implement Minibosses
    - Verify: Harness tests: exits sealed if and only if the Miniboss is alive (P31); title card, music and reward behavior.
    - Docs: docs/task-guides/task-17/17.6-.md
    - _Requirements: R31.14, R38.1 to R38.13, R11.10_
    - _Design: 5.18_
  - [ ] 17.7 Implement custom Enemy and Boss Archetype runtime support
    - Bank selection, public header accessors and the Boss_Vulnerable_Flag functions
    - Verify: A sample custom Enemy and custom Boss are built, run for 3600 frames, and checked for correct bank restore and state size.
    - Docs: docs/task-guides/task-17/17.7-.md
    - _Requirements: R28.14 to R28.19, R37.13 to R37.16, R8.9_
    - _Design: 5.14_
  - [ ] 17.8 Write harness tests for the remaining Enemy and Boss properties
    - Verify: This task is the test suite for 17.1 to 17.7 and must run in CI.
    - Docs: docs/task-guides/task-17/17.8-.md
    - _Requirements: R25.4, R25.9, R25.12, R25.24, R25.34, R31.26, R33.11, R34.12, R35.9, R35.15, R36.9, R36.19, R37.20, R38.18_
    - _Design: 8 (P13, P23 to P28, P31)_

- [ ] 18. Remaining Player movement
  - Docs: docs/task-guides/task-18/README.md (overview, updated when the last sub-task completes)
  - [ ] 18.1 Implement Crawl, wall grab and wall leap
    - Verify: Harness tests: hitbox switch keeps the bottom and center, stand-up blocked under a low ceiling, wall slide speed, leap velocity.
    - Docs: docs/task-guides/task-18/18.1-.md
    - _Requirements: R18.3 to R18.10, R23.17_
    - _Design: 5.15_
  - [ ] 18.2 Implement hazards, the Bottomless_Pit and drowning damage
    - Verify: Harness tests: hazard Knockback direction, invincibility blocks hazards, pit death regardless of invincibility, drowning ignores invincibility.
    - Docs: docs/task-guides/task-18/18.2-.md
    - _Requirements: R19.5 to R19.9_
    - _Design: 5.15_
  - [ ] 18.3 Implement ladders and swimming with breath
    - Verify: Harness tests: ladder centering (P10), Ladder_Top rules, swimming constants, Breath_Timer range (P11).
    - Docs: docs/task-guides/task-18/18.3-.md
    - _Requirements: R20.1 to R20.10, R21.1 to R21.9_
    - _Design: 5.15_
  - [ ] 18.4 Write harness tests for ladders, swimming and breath
    - Verify: This task is the test suite for 18.1 to 18.3 and must run in CI.
    - Docs: docs/task-guides/task-18/18.4-.md
    - _Requirements: R20.10, R21.9_
    - _Design: 8 (P10, P11)_

- [ ] 19. Remaining progression, presentation and audio
  - Docs: docs/task-guides/task-19/README.md (overview, updated when the last sub-task completes)
  - [ ] 19.1 Implement dynamic Metatiles for gates and Arena_Hazard
    - Twin entries, override list, re-stream on change, clear on Room unload
    - Verify: Harness tests: gate and hazard tiles change on screen and in collision together; Room unload restores the original map.
    - Docs: docs/task-guides/task-19/19.1-.md
    - _Requirements: R39.5, R39.6, R35.5 to R35.7, R6.33, R6.34_
    - _Design: 5.3_
  - [ ] 19.2 Implement breath bonus, raise-maximum Items, Checkpoint respawn and Boss death flow
    - Verify: Harness tests: breath bonus cap, maximum raises, Checkpoint respawn without SRAM writes, Boss death restores flags.
    - Docs: docs/task-guides/task-19/19.2-.md
    - _Requirements: R39.9, R39.10, R40.5 to R40.7, R44.6, R32.6_
    - _Design: 5.18, 5.21_
  - [ ] 19.3 Implement the breath meter, the Miniboss Health bar and the remaining HUD rules
    - Verify: Harness test compares HUD rows with expected tiles for breath and Miniboss bars.
    - Docs: docs/task-guides/task-19/19.3-.md
    - _Requirements: R45.1, R45.8, R45.9, R38.10_
    - _Design: 5.10_
  - [ ] 19.4 Implement the low-health warning, channel muting and sound-effect priority
    - Verify: Harness test: warning loop at the threshold, channel muting and resume.
    - Docs: docs/task-guides/task-19/19.4-.md
    - _Requirements: R46.4, R46.6, R46.9_
    - _Design: 5.12, 5.21_

- [ ] 20. Documentation
  - Docs: docs/task-guides/task-20/README.md (overview, updated when the last sub-task completes)
  - [ ] 20.1 Write the developer guide, limits, hooks, player-states, lifecycle, archetypes, custom-archetypes and asm-routines documents
    - Include the worked custom Archetype examples and the NTSC statement
    - Verify: A script checks that each document names every item listed in its requirement and that all code samples build.
    - Docs: docs/task-guides/task-20/20.1-.md
    - _Requirements: R1.6, R6.1, R7.6, R8.2, R9.20, R15.3, R19.10, R22.3, R22.4, R25.35, R27.5, R28.22, R31.3, R31.23, R33.13, R37.18, R49.18_
    - _Design: 14_
  - [ ] 20.2 Write a CI check that every Archetype and Game_Config field has documentation
    - Verify: CI fails when a field, Archetype or hook has no documentation entry.
    - Docs: docs/task-guides/task-20/20.2-.md
    - _Requirements: R1.6, R7.6_

- [ ] 21. Full test suite
  - Docs: docs/task-guides/task-21/README.md (overview, updated when the last sub-task completes)
  - [ ] 21.1 Implement every remaining correctness property as a harness or host test
    - Verify: A traceability script lists every FOR ALL criterion and fails when one has no named test.
    - Docs: docs/task-guides/task-21/21.1-.md
    - _Requirements: R49.5, R49.6_
    - _Design: 8_
  - [ ] 21.2 Make `harness run` build the template and the Reference_Game, run all tests and exit non-zero on failure
    - Run it in CI on every commit to main
    - Verify: Run `harness run` on a clean checkout and confirm it builds both projects, runs every test and exits non-zero when one test is broken on purpose.
    - Docs: docs/task-guides/task-21/21.2-.md
    - _Requirements: R49.2, R49.10, R9.21, R9.22_
    - _Design: 9.2_
  - [ ] 21.3 Add coverage gates
    - Build_Tool line and branch coverage of at least 90 percent, and a harness report of Engine functions that no test reached
    - Verify: CI reports line and branch coverage of the Build_Tool and fails below 90 percent; the harness reports which Engine functions ran and lists any that no test reached.
    - Docs: docs/task-guides/task-21/21.3-.md
    - _Requirements: R49.5, R49.6_
    - _Design: 9.1, 9.2_
  - [ ] 21.4 Add the requirement traceability check
    - Every requirement criterion is covered by a task and by at least one named test
    - Verify: A script reads tasks.md and the test list and fails if any requirement criterion has no task and no test, or any test names no criterion.
    - Docs: docs/task-guides/task-21/21.4-.md
    - _Requirements: R49.5, R49.6, R49.10_
    - _Design: 13_

- [ ] 22. Checkpoint: feature-complete gate
  - Every harness and host test passes in CI
  - RAM reserve is at least 205 bytes and the cycle budget keeps its 10 percent reserve
  - Docs: docs/task-guides/task-22/README.md
  - _Requirements: R9.24, R9.26, R6.32_

---

## Milestone 4: Reference_Game "Dust & Iron"

Goal: the full content of R48, built and played through on real hardware.

- [ ] 23. Content foundations
  - Docs: docs/task-guides/task-23/README.md (overview, updated when the last sub-task completes)
  - [ ] 23.1 Define physics, Starting_State, Weapons, Items, HUD, text and audio assignments from R48
    - Verify: The Reference_Game config passes every Schema and the Physics_Report shows at least 48 pixels of Full_Jump.
    - Docs: docs/task-guides/task-23/23.1-.md
    - _Requirements: R48.12 to R48.15, R48.17, R48.31, R48.35, R48.39, R48.42, R47.1_
    - _Design: 5.20, 6.5_
  - [ ] 23.2 Define the six Abilities and place their gates
    - Double_Jump, Wall_Climb, Dynamite_Blast, Pickaxe, Rifle, Crawl
    - Verify: Harness test: each gate blocks without its Ability and opens with it; the Crawl tunnel is only passable by crawling.
    - Docs: docs/task-guides/task-23/23.2-.md
    - _Requirements: R48.6, R48.7, R48.33, R48.34_
    - _Design: 5.20_

- [ ] 24. Areas and Rooms
  - Docs: docs/task-guides/task-24/README.md (overview, updated when the last sub-task completes)
  - [ ] 24.1 Author the five Areas with tilesets, palettes, music, Save_Points and the Rooms of Frontier Town and Desert Canyon
    - Verify: Build with no Config_Errors; reachability check passes; one recorded walkthrough of each Area passes in the harness.
    - Docs: docs/task-guides/task-24/24.1-.md
    - _Requirements: R48.5, R48.10, R48.11, R48.15, R48.16_
  - [ ] 24.2 Author the Rooms of Abandoned Mine, Saloon and Bone Gulch
    - Include at least one Room of each Room_Type, dead-end Item Rooms, water, ladders, hazards and a Crawl tunnel
    - Verify: Same, plus a Room_Type count check and a dead-end Item check by script.
    - Docs: docs/task-guides/task-24/24.2-.md
    - _Requirements: R48.10, R48.16, R48.33_
  - [ ] 24.3 Place Items, upgrades and Placed_Items within the flag limits
    - Verify: The Limit_Report shows flag counts within 256 and 32; a script confirms every Item is reachable.
    - Docs: docs/task-guides/task-24/24.3-.md
    - _Requirements: R48.13, R48.21, R48.22_

- [ ] 25. Enemies and Bosses
  - Docs: docs/task-guides/task-25/README.md (overview, updated when the last sub-task completes)
  - [ ] 25.1 Define the eight western Enemies, armor examples, a melee Enemy_Weapon and the Custom_Enemy_Archetype
    - Verify: Per-Enemy harness check that each behaves per its Archetype in its Room; the armor progression check prints no warning.
    - Docs: docs/task-guides/task-25/25.1-.md
    - _Requirements: R48.8, R48.24, R48.25, R48.40, R48.41, R48.26_
  - [ ] 25.2 Define the five Bosses, the Custom_Boss_Archetype, and at least two Minibosses
    - Verify: A recorded fight of each Boss ends with the Boss defeated and the reward present; Miniboss exits seal and unseal.
    - Docs: docs/task-guides/task-25/25.2-.md
    - _Requirements: R48.9, R48.14, R48.27 to R48.30_

- [ ] 26. Tuning and validation
  - Docs: docs/task-guides/task-26/README.md (overview, updated when the last sub-task completes)
  - [ ] 26.1 Balance Weapon damage, Enemy Health, drops and Boss Health
    - Verify: Balancing recordings (a clear run and a minimum-damage run) still complete; values recorded in the config.
    - Docs: docs/task-guides/task-26/26.1-.md
    - _Requirements: R48.39_
  - [ ] 26.2 Run the Reference_Game through every build check with no Config_Errors and no unexpected warnings
    - Verify: Build with no Config_Errors and a warnings list that matches an approved baseline file.
    - Docs: docs/task-guides/task-26/26.2-.md
    - _Requirements: R48.4, R48.19, R48.20, R48.23, R48.32, R48.37_
  - [ ] 26.3 Add the rebuild test that changes Ability, Enemy and Area definitions and checks the new ROM
    - Verify: The test builds a copy with changed definitions and diffs the ROM tables against the expected changes.
    - Docs: docs/task-guides/task-26/26.3-.md
    - _Requirements: R48.18, R1.3, R2.5, R48.2, R48.3, R48.38_
  - [ ] 26.4 Check the Sprite scanline report and the Boss Sprite counts
    - Verify: The report shows no Room above 8 sprites per scanline or each exception is listed and approved.
    - Docs: docs/task-guides/task-26/26.4-.md
    - _Requirements: R48.30, R6.8, R30.18_

- [ ] 27. Checkpoint: release gate
  - Every harness test passes for the Reference_Game
  - Run the full Hardware_Test_Checklist, the 20 power-off tests and the playthrough from New Game to the final Boss on real hardware
  - Commit the results file and mark no release final until every item passes
  - Docs: docs/task-guides/task-27/README.md
  - _Requirements: R48.36, R49.11 to R49.17, R50.6, R9.8_
  - _Design: 9.3, 10_
