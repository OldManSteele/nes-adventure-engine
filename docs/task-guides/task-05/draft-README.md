# DRAFT: Task 5 for dummies: the spike gate (rename to README.md when the hardware result is in)

Fill the parts marked FILL after the hardware run. The rest is taken from `notes-dr5-dr6.md`, `notes-real-song.md`, `design.md` section 12 and `ram-budget.md`; check the figures against them before you rename this file.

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
| DR9 sound update | Runs in the NMI after the PPU work. Plan 3,700 cycles per update. A song over it is refused; Mercury (4,412) is, Mars (3,532) is not. |
| DPCM | Off. Known limitation 15 (design section 11): DMC reads delay the split timing in the emulator. The converter refuses it. |
| DR1, DR2, DR7, DR9 on hardware | FILL: confirmed or not, from the results file |

## The hardware run
FILL: date, hardware, ROM identifier, result of H1 to H9, link to the results file. Say that the pass is for the Everdrive's FPGA mapper core only, and that DPCM and real songs were not run on hardware.

## How to run it again
```sh
.venv/bin/python -m nesbuild build-demo --out build/demo
tools/mesen/darwin-arm64/Mesen.app/Contents/MacOS/Mesen build/demo/demo.nes     # the emulator pre-check
```
Then copy `build/demo/demo.nes` to the SD card and follow `test_harness/hardware/checklist.md`. Notes of the analysis: `notes-dr5-dr6.md`, `notes-real-song.md`. The bank-call measurement: `measure_call_bank.py`.

## Open items
* Real MMC3 chip revisions are not tested (FPGA core only).
* The per-song limit is checked by the harness. Task 7.5 adds the Build_Tool report and enforcement.
* DPCM needs a split-safe method and a DPCM-safe controller read (task 8.4) before a game can use it.
* Task 7.4: decide on multiple music banks now or when real songs exist.
* FILL: anything the hardware run turned up.
