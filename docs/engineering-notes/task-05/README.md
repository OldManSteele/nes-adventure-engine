# Task 5 technical notes: the spike gate
Plain guide: [../../task-guides/task-05/README.md](../../task-guides/task-05/README.md)

## What this task is for

The figures come from `../../maintainer-notes/task-05/notes-dr5-dr6.md`, `../../maintainer-notes/task-05/notes-real-song.md`, `design.md` section 12 and `ram-budget.md`.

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
Then copy `build/demo/demo.nes` to the SD card and follow `test_harness/hardware/checklist.md`. Notes of the analysis: `../../maintainer-notes/task-05/notes-dr5-dr6.md`, `../../maintainer-notes/task-05/notes-real-song.md`. The bank-call measurement: `../../maintainer-notes/task-05/measure_call_bank.py`.

## Open items and not verified

* Real MMC3 chip revisions are not tested (FPGA core only).
* The per-song limit is checked by the harness. Task 7.5 adds the Build_Tool report and enforcement.
* DPCM needs a split-safe method and a DPCM-safe controller read (task 8.4) before a game can use it.
* Task 7.4: decide on multiple music banks now or when real songs exist.
* Doorway trigger regions are one Metatile deep (R11.21); no Room has Doorways until the Build_Tool exists.

## Part 2: the overscan test ROM (was overscan-test.md)
## Task 5: the overscan test ROM

### What this is for

The hardware test of the demo ROM showed that the user's CRTs hide part of the picture at the top, the right and the bottom. This guide explains the ROM that measures it. You do not need to know the NES. The requirement text is in `docs/spec-proposals/overscan-safe-area.md` (R49.19, R49.20), which is a proposal and not yet part of the spec.

### Glossary

| Term | Plain meaning |
|---|---|
| **Overscan** | The part of the picture a television draws outside the visible glass or bezel. The NES draws 256 x 240 pixels; a CRT hides some of the edge. |
| **Frame** | A 1-pixel rectangle drawn at a fixed distance (the **inset**) from the edge of the picture. The ROM draws 17 of them, at 0, 2, 4 ... 32 pixels. |
| **Inset** | The distance of a frame from the edge. The first complete frame you can see on a side tells how many pixels that side hides. |
| **Bad case** | The margins that TVs since the 1980s are known to hide: left 8, right 8, top 16, bottom 11 pixels. |
| **Title-safe area** | Nintendo's conservative safe area, 224 x 192 pixels: 16 pixels in at the left and right, 24 at the top and bottom. |

### What was built, and where

| File | What |
|---|---|
| `build_tool/nesbuild/overscan.py` | Draws the picture as a 256 x 240 bitmap of four colours, cuts it into 8 x 8 Tiles, removes duplicate Tiles, and builds the ROM. Also decodes Tiles back to a bitmap, for the tests. |
| `engine/src/overscan.s` | The whole program, 80 lines of assembly: set the mapper and palette, copy the nametable, switch the background on, loop. No NMI, no sprites, no music, no C runtime. |
| `build_tool/nesbuild/cli.py` | The command `nesbuild build-overscan`. |
| `build_tool/tests/test_overscan_build.py` | Host tests (no emulator, about 1 s). |
| `test_harness/tests/test_overscan.py` | Mesen test (about 1 s) and the stored screenshot. |
| `docs/task-guides/task-05/images/overscan-test.png` | What the ROM shows in Mesen (256 x 240). |
| `test_harness/hardware/overscan-checklist.md`, `overscan-results-template.md` | How to run it on a television and where to write the numbers down. A pointer is in section 4 of `checklist.md`. |

The ROM is a separate build output. It reuses `engine/src/header.s` (the same iNES header as the demo: mapper 4, no battery bit, no PRG-RAM, 64 KB PRG, 8 KB CHR, so the Everdrive starts it the same way) and the linker file `engine/cfg/mmc3_spike.cfg`, and nothing else of the spike. The spike and demo ROM pins changed once when the header lost the battery bit (docs/spec-proposals/feature-removals.md, rule 3).

### How to run or check it

```sh
.venv/bin/python -m nesbuild build-overscan --out build/overscan     # writes overscan.nes, overscan.map, overscan.lbl
shasum -a 256 build/overscan/overscan.nes
tools/mesen/darwin-arm64/Mesen.app/Contents/MacOS/Mesen build/overscan/overscan.nes
```
The ROM is 73,744 bytes. The build is deterministic.

### How it works

1. Python draws the picture: white frames at insets 0, 2 ... 32; a yellow rectangle for the bad case; a cyan rectangle for the title-safe area; a label with the inset on each of the four sides every 4 pixels; the letters T, B, L, R; and the instruction text. The text uses the 5 x 7 glyphs of the demo font (`engine/src/demo_font.inc`), read by the build.
2. The bitmap is cut into 8 x 8 Tiles. The picture needs 255 different Tiles (blank included). One pattern table holds 256, so the picture was simplified until it fitted (a label is only the number, not the side letter plus the number; the text sits on the Tile grid).
3. The ROM copies the Tiles into the CHR image, the Tile numbers into the nametable, and four colours into every background palette: black `$0F`, white `$30`, yellow `$28`, cyan `$2C`.
4. `overscan.s` turns the background on and loops forever.

### How to read it

Find, on each side, the first frame whose line you see in full at the middle of the side. Its label is the number of hidden pixels. See `test_harness/hardware/overscan-checklist.md` for the steps, the photo, the comparison table and what the numbers mean.

| Mark | Meaning |
|---|---|
| White line, white number | Ruler frame at that many pixels from the edge |
| Yellow line | Bad case: left 8 and right 8 (labels 8), top 16 (label 16), bottom 11 (an extra label 11 beside the bottom labels) |
| Cyan line | Title-safe: left and right 16, top and bottom 24 |
| T, B, L, R | Top, bottom, left, right (one at the middle of each side) |

A yellow or cyan line replaces the white frame line where they coincide (left and right 8, left and right 16, top 16, top and bottom 24), so those frames look yellow or cyan on one or two sides and white on the others.

### How we know it works

* Host: deterministic build, same header as the demo, frames at the intended insets, Tiles in the ROM decode to the intended bitmap, at most 256 Tiles, no label overlapping another.
* Mesen: after 120 frames the background is on and sprites are off, the PPU's pattern table, nametable and palette decode to the intended bitmap, and the rendered picture equals the bitmap in four distinct colours.

### Open items and not verified

* Nobody has yet looked at it on a real television. Whether the 5 x 7 labels are readable on composite is not known; if not, the labels need a bigger size (for example 8 x 8 drawn twice as large), which costs Tiles.
* Mesen shows the full 256 x 240. Mesen's own overscan setting (Video menu) can crop the picture and test the reading.
* Proposal for the spec: R49.19 asks for a "numbered grid along each screen edge"; this ROM uses nested frames with a numbered label every 4 pixels, which gives the same readings.
* After the first television results, `docs/overscan.md` (design 5.10 of the proposal) should record them.
