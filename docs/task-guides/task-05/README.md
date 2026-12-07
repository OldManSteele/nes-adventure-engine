# Task 5 for dummies: the spike gate

## What this task is for

The figures come from `notes-dr5-dr6.md`, `notes-real-song.md`, `design.md` section 12 and `ram-budget.md`.

Task 5 is the checkpoint at the end of Milestone 1. It asks one question: do the risky parts of the design work well enough to build the rest of the engine on them? The parts are the MMC3 Scroll_Split with a HUD_Band, the two scrolling Room types with Streaming, and the Sound_Engine running with them (R50.2, R50.5, R9.24, R9.26).

## Glossary

| Term | Plain meaning |
|---|---|
| **Spike** | The small ROM of tasks 1 to 4 that tests the risky parts. Not a game. |
| **Demo ROM** | The spike built with `-D DEMO` (`build-demo`); runs with no harness and goes on the flash cartridge. |
| **DR1 to DR9** | Numbered decisions in `design.md` section 12. Each has an Outcome. |
| **Fixed banks** | The two 8 KB areas of the cartridge that are always mapped (`$C000` and `$E000`). Space there is the scarce resource (DR5). |
| **Everdrive N8 Pro** | The flash cartridge. Its MMC3 is an FPGA core, not a real MMC3 chip. |
| **Per-song limit** | A song whose worst `famistudio_update` tick, with two effects, is over 3,700 cycles is refused (DR9). |

## What the task decided

| Decision | Result |
|---|---|
| DR5 fixed banks | Keep only what the interrupts and cross-bank calls need in the fixed banks; call the other subsystems through one banked call per frame (136 cycles each in the wrapper). The full Engine by estimate needs about 22.8 KB of fixed space against 16.4 KB, so this plan is required. |
| DR6 RAM | Sound_Engine 177 bytes (Mars's features) or 191 (Mercury's), zero page 8, against 196 assumed. R9.26 stays 205. Projected reserve 229 to 297. |
| DR9 sound update | Runs in the NMI after the PPU work. Plan 3,700 cycles per update. A song over it is refused; Mercury (4,403) is, Mars (3,532) is not. |
| DPCM | Off. Known limitation 15 (design section 11): DMC reads delay the split timing in the emulator. The converter refuses it. |
| DR1, DR2, DR7, DR9 on hardware | Confirmed on 2026-12-04 (FPGA mapper core only; DR9 for the hand-written song) |

## The hardware run

Run on 2026-12-04 on an NES-001 with an Everdrive N8 Pro (OS 2.14), NTSC composite into a Magnavox CRT. ROM SHA-256 `d7978968...87c4`. Items H1 to H9 all passed. Results: `test_harness/hardware/results/2026-12-04-d79789682553.md`. The pass is for the Everdrive's FPGA mapper core only. DPCM and real songs were not run on hardware.

The first run (ROM `cfdda2f5`, `2026-12-04-cfdda2f5920e.md`) showed that the television hides the top HUD rows. That led to the safe-area rules (R45.24, R45.25, R10.22, R10.23), the overscan test ROM (`build-overscan`, `overscan-test.md`) and a demo with its HUD text in tile row 2. On the user's television the hidden area was about 12 rows at the top, 10 at the bottom and 0 to 2 columns at the sides.

## The parts

None. Task 5 is a checkpoint with no sub-tasks (tasks.md, Documentation layout).

## How the parts fit together

Not applicable: Task 5 has no sub-tasks.

## How to run everything

```sh
.venv/bin/python -m nesbuild build-demo --out build/demo
tools/mesen/darwin-arm64/Mesen.app/Contents/MacOS/Mesen build/demo/demo.nes     # the emulator pre-check
```
Then copy `build/demo/demo.nes` to the SD card and follow `test_harness/hardware/checklist.md`. Notes of the analysis: `notes-dr5-dr6.md`, `notes-real-song.md`. The bank-call measurement: `measure_call_bank.py`.

## Open items and not verified

* Real MMC3 chip revisions are not tested (FPGA core only).
* The per-song limit is checked by the harness. Task 7.5 adds the Build_Tool report and enforcement.
* DPCM needs a split-safe method and a DPCM-safe controller read (task 8.4) before a game can use it.
* Task 7.4: decide on multiple music banks now or when real songs exist.
* Doorway trigger regions are one Metatile deep (R11.21); no Room has Doorways until the Build_Tool exists.
