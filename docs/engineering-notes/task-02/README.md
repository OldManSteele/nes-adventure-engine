# Task 2 technical notes: frame loop and PPU foundation
Plain guide: [../../task-guides/task-02/README.md](../../task-guides/task-02/README.md)

This guide explains task 2 of the NES Adventure Engine spec. You do not need to know the NES, C, assembly or Lua. Task 1 ([overview](../task-01/README.md)) gave us the repository, the toolchain and a spike ROM. Task 2 gives that ROM a heartbeat, a memory layout, a still HUD, and two kinds of scrolling Room. Each part has its own guide. This page gives the overview and the terms they share.

## What this task is for

A NES game draws 60 pictures per second. Everything the game does for a picture must fit in the time between two pictures, and every change to the screen must be made in the short gap (vblank) when the console is not drawing. Task 2 proves that the hard parts of that work before any game exists: a frame loop that never runs late, a HUD that stays still while the world scrolls under it, and new map columns or rows that appear at the screen edge without a glitch. If this base is shaky, every later feature (sprites, physics, Rooms) breaks in ways that are hard to find. It comes before the audio and harness spikes because they build on a ROM that runs stably.

## Glossary

Each part guide repeats the terms it needs. These are the ones used by more than one part.
| Term | Plain meaning |
|---|---|
| **Frame** | One picture, 1/60 second. A frame is 29,780 CPU cycles. |
| **Vblank / NMI** | The gap between pictures (2,273 cycles available for writes). The NMI is the interrupt that starts it; its handler does the screen updates. |
| **Lag frame** | A frame where the main loop was not finished when the NMI came. The engine sets a flag and skips the update. The soak requires zero. |
| **PPU** | The NES's picture chip. Its nametables hold the background map, as tile numbers. |
| **Nametable / Attribute_Table** | The screen's tile grid and its colour-palette grid. |
| **HUD / Playfield** | The top 32 scanlines (status bar, never scrolled) and the 208 scanlines below (the world). |
| **Scroll_Split** | Changing the scroll in the middle of a frame so the HUD and the Playfield scroll differently. The MMC3 chip's IRQ fires on a chosen scanline to do it. |
| **Second split** | In a vertical Room, one more scroll write where the view reaches the end of the nametable ring and wraps back. |
| **Room, Metatile** | A Room is one map. A Metatile is a 16 x 16 pixel block of 4 tiles. |
| **Camera** | The scroll position that follows the Player (central third rule, clamped to the Room, at most 16 pixels per frame). |
| **Streaming** | Writing the one column (or row) that is about to scroll in, one queue entry per frame, into a ring of nametable slots. |
| **Round trip (P4)** | Reading the nametable back, decoding it to Metatile numbers and comparing with the map. |
| **State hash** | A fingerprint of the per-frame state. Two runs with the same input must give the same hash (determinism). |
| **Soak** | A very long run (here 72,000 frames, 20 minutes of game time) that checks every frame. |
| **Mesen / headless / Lua** | The emulator, run without a window, and the script language it runs. The tests read real PPU and RAM state through Lua. |

## The parts

| Part | Guide | One line |
|---|---|---|
| 2.1 | [NMI handler and frame loop](2.1-nmi-handler-frame-loop.md) | The 60 Hz heartbeat, the handshake with the main loop, the lag flag and the cycle counter. |
| 2.2 | [Zero page, pools and OAM](2.2-zero-page-pools-oam.md) | Where data lives in the NES's tiny memory, and a build check that stops it outgrowing the budget. |
| 2.3 | [HUD split with the MMC3 IRQ](2.3-mmc3-irq-scroll-split.md) | The top 32 lines stay still, the rest scrolls. |
| 2.4 | [Horizontal streaming Room](2.4-horizontal-streaming-room.md) | A Room wider than the screen, a Camera, and one new column per 16 pixels of scrolling. |
| 2.5 | [Vertical Room and second split](2.5-vertical-room-second-split.md) | A Room taller than the screen, a ring of 28 rows, and a second scroll write at the wrap point. |
| 2.6 | [PPU scroll check](2.6-ppu-scroll-check.md) | One shared Lua check that the HUD is unscrolled and the Playfield equals the Camera on every frame. |
| 2.7 | [Group check: video foundation](2.7-video-group-check.md) | A 20-minute soak of both Room types, run twice, plus the whole suite. |

## How the parts fit together

1. 2.1 supplies the frame loop: NMI, handshake, lag flag, cycle counter, and the cap on PPU writes per vblank. Everything else runs inside it.
2. 2.2 fixes where variables live (zero page, pools, OAM) and fails the build when a budget is passed.
3. 2.3 adds the IRQ split to the NMI: HUD at scroll (0, 0), Playfield at the Camera.
4. 2.4 and 2.5 add the two Room types on top of the frame loop and the split. Each adds a Camera, a streaming builder (main loop) and a flush (NMI). 2.5 also adds the second split.
5. 2.6 turns the scroll checks of 2.3, 2.4 and 2.5 into one shared Lua check, and tests the check by breaking the ROM on purpose.
6. 2.7 runs everything together for 20 minutes of game time per Room type, with all checks on every frame.

## How to run everything

From the repository root (setup as in the [task 1 overview](../task-01/README.md)):
```sh
sh scripts/ci.sh                                     # everything, including both soaks
PYTEST_ARGS='-m "not soak"' sh scripts/ci.sh         # everything except the soaks (about 19 minutes shorter)
.venv/bin/python -m pytest -q test_harness/tests/test_soak.py           # only the soaks
SOAK_FRAMES=3600 .venv/bin/python -m pytest -q test_harness/tests/test_soak.py   # soaks at 1 minute of game time, for development
.venv/bin/python -m pytest -q test_harness/tests -m "emulator and not soak"      # the emulator tests of 2.1 to 2.6
```
A full run ends with pytest reporting all tests passed, then `deterministic: sha256 ...`. The soaks write their figures to `build/soak/<room>_<frames>.json`. Run times are in [2.7](2.7-video-group-check.md).

## Open items and not verified

1. **Real hardware: not verified for any part.** Only Mesen 2.1.1 was used. The Scroll_Split timing margins and the 263 spare cycles in the worst NMI (2010 of 2273 cycles: a vertical Room row, a second-split frame and a full generic PPU entry set, task 2.5; [cpu-budget.md](../../../engine/docs/cpu-budget.md)) are the numbers to watch at checkpoint 5.
2. **Emulator tests do not run on Linux CI** (open item from [task 1.3](../task-01/1.3-ci-determinism-check.md)). The soaks are marked `emulator` too, so on Linux they do not run until that is solved.
3. **Design decisions approved and recorded** (all in `.kiro/specs/nes-adventure-engine/`; hardware confirmation is still due at checkpoint 5):
   - DR2, the 128-tile HUD bank with R0 only ([2.3](2.3-mmc3-irq-scroll-split.md)): design 4.2 item 3 and the decision record in design.md.
   - DR1, the second split with its corrected cost of about 145 cycles instead of 60 ([2.5](2.5-vertical-room-second-split.md)): design 4.3 and the decision record in design.md.
   - DR7, the dedicated `stream_buf` stream buffer ([2.4](2.4-horizontal-streaming-room.md)): design 4.4 items 6 to 8 and the decision record in design.md.
   - R45.11 wording ("first Scroll_Split ... same scanline every frame"): requirements/07, criterion 11, with the note in design 4.3 and issue 1 of design.md.
   - R10.14, central third measured against the 208-scanline Playfield: requirements/02, criterion 14.
   - DR8, the PPU flush budget of 80 units instead of the 200-byte cap ([2.1](2.1-nmi-handler-frame-loop.md)): design 3.3, rules 1 and 3 (design/02-runtime-and-video.md) and the decision record in design.md.
4. **Stored recordings are a stand-in.** The soaks replay a seeded sequence from a text fixture. The general input recording format and reader are tasks 4.1 and 4.4 ([2.7](2.7-video-group-check.md)).
5. **The Player is a stand-in** (a point moved by a scripted step; no physics, no hitbox). Real input and physics come later.
6. **Test-first was not strictly followed** in 2.4 and 2.5 (see their guides); fault-injection tests show the checks detect broken behaviour.
7. **Not covered by task 2:** Room switching and Transitions, Rooms larger than the spike Rooms, sprites in the Playfield, HUD palette rules.
