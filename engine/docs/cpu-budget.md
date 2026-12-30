# CPU budget (measured)

Figures from the emulator harness (Mesen 2.1.1, NTSC). One frame is 29780 CPU cycles, vblank 2273 cycles.
A test fails if a new figure breaches its limit. Each row names the test that measured it.

| Item | Cycles | Limit | Task | Measured by |
|---|---|---|---|---|
| NMI work including the Scroll_Split, **split-only baseline, not the worst case** (no PPU buffer data, no Streaming entry; the worst NMI is 2010, see task 2.5 below) | 813 max (763 in task 2.3; task 2.5 added the second-split set-up) | 2273 (vblank) | 2.3, 2.5 | `test_scroll_split.py::test_3600_frames_hud_scroll_zero_and_playfield_equals_camera` |
| `split_nmi` alone (Camera latch, HUD scroll, CHR, IRQ setup, second-split values) | 142 max (115 in task 2.3) | part of the vblank limit | 2.3 | same |
| IRQ handler, from its first instruction to the `rti` (first IRQ of a frame, with or without a second IRQ armed) | 146 max (140 in task 2.3) | one scanline pair, see below | 2.3 | same |

The IRQ handler is mostly a counted wait (50 cycles for 10 loops of 5 cycles). The handler starts on
scanline 30 and ends on scanline 31, so it costs about 140 + 13 (interrupt entry and `rti`) cycles of the main
loop's frame. Main-loop time lost per frame to the split: about 153 + 115 cycles.

## Streaming (task 2.4)

Measured over the spike Room (81 x 13 Metatiles) with Player speed 1, 8 and 16 and 50 random sequences of 3600 frames.

| Item | Cycles | Limit | Task | Measured by |
|---|---|---|---|---|
| `stream_build` (one Metatile column: 52 Tiles, 7 attribute bytes, from the map) | 1361 max | 1500 (design 3.4) | 2.4 | `test_horizontal_room.py::test_budgets_are_reported_and_within_limits` |
| `stream_flush` (NMI writes one column to the PPU) | 712 max (701 when measured in task 2.4; re-measured in task 5) | part of the vblank limit | 2.4 | same |
| NMI with a column and the split, no generic data | 1485 max | 2273 (vblank) | 2.4 | same |
| NMI with a column and a full generic PPU entry set in the same frame | 1970 max | 2273 (vblank) | 2.4 | `test_horizontal_room.py::test_nmi_with_a_column_and_generic_entries_fits_vblank` |
| Main-loop logic of a frame, including `room_frame` and `stream_build` | 3145 max | 29780 (frame) | 2.4 | `test_budgets_are_reported_and_within_limits` |
| Hardware stack depth | 14 bytes max | 64 (design 3.2) | 2.4 | same |

A column in the NMI costs 40 budget units of the generic buffer (`PPU_STREAM_COST` in `frame.s`), so the generic
entries of the same frame get 40 of their 80 units. The test above runs both at full load and stays 303 cycles
under the vblank.

## Vertical_Scrolling Room and the second split (task 2.5)

Measured over the spike Room (16 x 45 Metatiles) with Player speed 1, 2, 8 and 16 and 50 random sequences of 3600 frames
with a random ring origin. All figures are cycles. The row builder figure leaves out interrupts: the first IRQ of the
split lands inside the builder in some frames, and the test subtracts the handler and the 13 cycles of interrupt entry
and `rti`.

| Item | Cycles | Limit | Measured by |
|---|---|---|---|
| `stream_build_row` (one Metatile row: 64 Tiles, 8 attribute bytes, partner row merged), interrupts excluded | 1392 max (raw 1551 when the first IRQ lands inside it; the test subtracts the handler and 13 cycles of entry and `rti`) | 1500 (design 3.4) | `test_vertical_room.py::test_budgets_are_reported_and_within_limits` |
| `stream_flush` for a row | 707 max | part of the vblank limit (a column: 712) | same |
| NMI with a row and the split, no generic data | 1560 max | 2273 (vblank) | same |
| NMI with a row, a second-split frame and a full generic PPU entry set | 2010 max, the worst NMI (a column took 1970); 263 cycles spare | 2273 (vblank) | `test_vertical_room.py::test_nmi_with_a_row_and_generic_entries_fits_vblank` |
| Main-loop logic of a frame, including `vroom_frame`, `stream_build_row` and any IRQ that lands in it | 4696 max | 29780 (frame) | `test_50_random_sequences_of_3600_frames_keep_screen_nametable_and_scroll_correct` |
| Hardware stack depth | 14 bytes max | 64 (design 3.2) | `test_budgets_are_reported_and_within_limits` |

### Cost of the second split

| Path | Handler cycles (first instruction to `rti`) | Plus interrupt entry and `rti` | Extra main-loop time on a straddling frame |
|---|---|---|---|
| Frame without a second split | 146 | 13 | 0 (the baseline of task 2.3) |
| Distance 2 to 207: first handler arms the IRQ (same cycles as above), second handler | 146 + 132 | 13 + 13 | 132 + 13 = **145** |
| Distance 1: first handler waits one scanline and writes | 245 to 250 | 13 | 245 to 250 - 146 = **about 100** |

The design (4.3) estimated "about 60 extra cycles" on straddling frames. It does not hold: the second handler costs 145
cycles. The reason is the counted wait that lines the write up with the horizontal blank: 13 loops of 5 cycles plus
two NOPs, 68 of the 132 cycles. The rest is saving and restoring three registers (29), the acknowledge, the dispatch
and the first `$2006` write. At 145 cycles it is 0.5 percent of a frame, so the budget does not need a change, but the design text
should say about 150.

## Sound_Engine in the NMI (task 3.1)

FamiStudio 4.5.4 in the configuration of `engine/src/audio.s` (NTSC, 2 effect streams, no optional track features), playing the 4-channel test track
(4 seconds, looping) and the test effect. The NMI now ends with the sound update: `split_nmi`, then `audio_nmi` (save the select value and R7, map the
music bank at `$A000`, run the requests of the main loop, `famistudio_update`, restore R7 and the select value). It runs on every frame, lag frames included. Since task 3.2 (DR9) the
NMI executes `cli` between `split_nmi` and `audio_nmi`: the PPU work runs with IRQs masked, the sound update with IRQs enabled, so the split IRQ can interrupt it.
The figures below were re-measured with the `cli` in place (2 cycles more per NMI than in task 3.1).
All figures are cycles measured by the harness in `test_harness/tests/test_audio.py` (Mesen 2.1.1, NTSC).

| Item | Cycles | Limit | Measured by |
|---|---|---|---|
| `famistudio_update`, music alone, over the 10-second run | 1095 min, 1213 mean, 2613 max (the max is the tick where all four channels start a note, tick 240 of the loop) | design 3.4 plans 3700 for the update (raised from 2000 to 2800, then to 3700 with the converted song, DR9): the worst tick of 2613 is **1087 under the plan** | `test_the_sound_update_cycles_with_and_without_an_effect` |
| `famistudio_update` with an effect playing | +96 to +272 per effect and tick; 2805 max with two effects (one per stream) at the worst tick, **895 under the plan of 3700** | as above | `timing[...-two-effects]` in `test_audio.py` |
| The whole sound call (`nmi_audio_call` to `nmi_audio_done`: bank save, map, check, requests, update, tick count, restore) | 2754 max, 2946 with two effects. The bank handling and the mailbox cost 141 cycles | part of the NMI total below | same |
| PPU work of the NMI (OAM DMA, flush, registers, `split_nmi`), IRQs masked, unchanged by the sound update | 2003 max with a Streaming column and a full generic queue (horizontal Room), 2010 with a row, a second split and a full generic queue (vertical Room) | 2273 (vblank) | `test_the_ppu_work_ends_inside_vblank_before_the_sound_update` |
| The whole NMI (first instruction to the `rti`, any IRQs it took included), worst case: Streaming and a full generic queue, music alone | 4800 (horizontal), 4806 (vertical). With this song the NMI ends before the split IRQ is due, so no IRQ lands in it | 29,780 less 20,000 left to the main loop (the test limit; DR9: the budget is the frame and the next NMI) | `test_irqs_are_masked_for_the_ppu_work_and_unmasked_for_the_sound_update_and_the_split_is_unchanged` |
| The whole NMI with two effects at the worst tick | 4993 (horizontal), 4998 (vertical): 24,782 cycles of the frame left | as above | same |
| Hardware stack, whole NMI including the sound engine | 20 bytes; 24 when the split IRQ lands in the sound update | 64 (design 3.2) | same, and the padded tests below |
| Split write window (first write, dots) | 260 to 279 in the Rooms (task 2.3: 259 to 270 in the wait loop); legal 248 to 284 | the PPU scroll check of task 2.6 passes on every frame | same |

The split IRQ is due on scanline 30, dot 260 of the PPU, 5872 to 5875 cycles after the NMI starts (the NMI starts at the first cycle of vblank). In task 3.1 the NMI
kept IRQs masked to its end, so an NMI that ran past that point would have delayed the split. Since task 3.2 the sound update runs with IRQs enabled and the split IRQ
interrupts it like any main-loop code (latency: the instruction in progress, at most 7 cycles). The earlier figure of 1970 cycles for a column plus a full generic queue
(task 2.4) was measured before task 2.5 added the second-split set-up to `split_nmi`; the same case now measures 2003.

### The split IRQ inside the sound update (task 3.2, DR9)
Measured with copies of the Engine that add a counted wait in `audio_nmi` after the music bank is mapped (`pad_asm` in `test_audio.py`), so that the sound call runs
across the split IRQ. The PPU scroll check of task 2.6, the bank-state check and the tick count pass on every frame of every run.

| Wait (cycles) | Run | IRQ in the sound call | IRQ inside `famistudio_update` | Worst NMI incl. IRQs | Split write window (dots) |
|---|---|---|---|---|---|
| about 2,570 | horizontal / vertical, with and without two effects | 122 to 199 of 369 frames | 64 to 92 frames | 7,724 | first 260 to 276; second 265 to 281 |
| about 5,140 | horizontal / vertical | 369 of 369 frames | (in the wait) | 10,068 | first 260 to 279 |
| about 5,140 | vertical sweep of every distance 1 to 207 | 723 of 723 frames, the distance-1 frame included | | | first 260 to 267; second 265 to 277 |
| about 9,000 | vertical, Camera moving 16 pixels a frame (distances 42 to 202) | 369 of 369; the second IRQ on 39 frames | | 13,926 (15,854 of the frame left) | second 265 to 282 |
| about 2,570 | bank state, IRQ on random lines 1 to 20 | 829 IRQs in 1,197 NMIs | | | |

An IRQ in the NMI costs its handler (146 cycles, 245 to 250 on the distance-1 path, 132 for a second IRQ) plus 13 for the entry and `rti`: at most 159 measured in one NMI.

Cost to the main loop: the NMI takes about 1350 more cycles per frame than before on an average frame (1213 mean update plus 141 for the bank handling, 4.5 percent of 29,780) and up to 2754 at the worst tick (9.2 percent). Design 3.4 plans 3,700 cycles for the update (DR9). The worst tick of 2,613 is within the plan, and so is the 2,805 with two effects (895 under); the converted song of task 3.2 is 263 under it (below).

## Sound_Engine with a converted FamiStudio export (task 3.2)

The same configuration and the same measurements as above, with the music and the effect converted by the FamiStudio 4.5.4 command line from
`test_harness/fixtures/audio/spike_sample.txt` (4 channels, 240-frame loop, 5 instruments, no optional features). The default spike build still uses
the hand-written data, so the figures above stay those of `test_audio.py`. Measured by `test_harness/tests/test_audio_converted_song.py` (Mesen 2.1.1, NTSC).

| Item | Cycles | Limit | Measured by |
|---|---|---|---|
| `famistudio_update`, music alone | 1191 min, 1288 mean, **3437 max** at the loop tick (tick 240); 2418 at the pattern change of tick 120, where all four channels also start a note | 4000 (the test limit); design 3.4 plans 3700 (DR9), **263 under the plan** | `test_the_update_cycles_of_the_converted_song_per_tick` |
| `famistudio_update` with two effects at the loop tick | **3629** | as above: **71 under the plan** | `timing[...-two-effects]` |
| The whole sound call | 3578 max, 3770 with two effects | part of the NMI | same |
| PPU work of the NMI | 2003 (horizontal), 2010 (vertical), unchanged | 2273 | same |
| The whole NMI, worst case | 5625 (horizontal), 5630 (vertical); 5816 and 5822 with two effects | 20,000 cycles of the frame left (the test limit): **23,958** left at the worst frame | `test_the_converted_song_costs_what_it_costs_and_the_split_still_lands_on_every_frame` |
| End of the NMI before the split IRQ is due (reported, no longer a limit) | 249 (horizontal), 245 (vertical); 57 and 53 with two effects. With IRQs masked for the whole NMI (task 3.1) this would have been the limit | none since DR9 | same |
| Hardware stack | 20 bytes | 64 | same |
| Split write window (dots) | first 260 to 279, second 265 to 280 | the scroll check passes on every frame | same |

Why the loop tick costs more: FamiStudio puts an instrument change at the start of each channel's loop (it cannot know which instrument was playing
before the jump) and a tempo-envelope reset on pulse 1. The hand-written song had those bytes before its loop labels. A build of the converted song
with those five bytes moved in front of the loop labels (an experiment, not kept) measured 2610 at the loop tick, so the four instrument loads and the
tempo reset cost 827 cycles together, about 200 per instrument load. Real songs change instruments at pattern starts too, so this is the cost to plan
for, not an artefact of the test song. With IRQs masked for the whole NMI, the worst frame ended 53 cycles before the split IRQ was due; that is why DR9 now lets the
split IRQ interrupt the sound update.

## Measured in every harness run (task 4.2)
Every `run_rom` run now measures the main-loop cycles of each frame (from `frame_begin` to the next `frame_end`, interrupts inside it included), the true low-water mark of the hardware stack and the peak of the cc65 software stack, and fails at a lag frame, more than 29,780 cycles in a frame, or less than 17 bytes of margin on either stack (details in `docs/engineering-notes/task-04/4.2-cycle-and-stack-limits.md`). These figures come from the 1,500-frame random-plan runs of the spike (seed 2):

| Figure | Horizontal Room | Vertical Room | Limit |
| --- | --- | --- | --- |
| Main-loop cycles per frame, max (mean) | 3,327 (1,976) | 4,698 (2,198) | 29,780 |
| Hardware stack peak | 20 bytes | 20 bytes | 64 (fails at 48) |
| Software stack peak | 14 bytes | 20 bytes | 128 (fails at 112) |

The hardware stack figure is the true low-water mark (a write callback on the stack page), so it includes the NMI and IRQ pushes wherever they land. It agrees with the 20 bytes of the sound-engine section above.

## Recorded session with the controller mapping (task 4.3)
`main.c` reads the controller and maps it to the Player step (`pad_read`, `pad_step`) in every frame in which `t_pad_mode` is set. With `t_pad_mode` 0 (every test before 4.3) the cost is the one `if` of task 4.1, so the figures above are unchanged. The 897-frame session `test_harness/recordings/session_spike.txt`, measured by the 4.2 checks of the run itself:
| Figure | Horizontal Room | Vertical Room | Limit |
| --- | --- | --- | --- |
| Main-loop cycles per frame, max (mean) | 3,821 (2,254) | 5,204 (2,317) | 29,780 |
| Lag frames | 0 | 0 | 0 |
| Hardware stack peak | 25 bytes | 25 bytes | 64 (fails at 48) |
| Software stack peak | 14 bytes | 20 bytes | 128 (fails at 112) |
The hardware stack peak is 5 bytes above the 20 of the random-plan runs: the controller read and `pad_step` are called from the main loop (two more calls deep) and the NMI or the IRQ can land inside them.
## Demo build (task 4.5)
The demo ROM (`build_spike(out, demo=True)`) is the spike sources built with `-D DEMO` and runs with no harness. The figures below are the demo's own, measured by `test_harness/tests/test_demo.py` through `test_harness/lua/demo_check.lua` over a full cycle of the three modes (2,100 frames) and over the controls session (a pause, manual control, Start and Select through all three modes). The harness build's figures above are unchanged: its ROM is byte-identical to the build before task 4.5.
| Item | Cycles | Limit | Measured by |
|---|---|---|---|
| Main-loop logic of a frame outside a mode switch, timed sweep: pad read, frame counter, `room_frame` or `vroom_frame`, `stream_build` or `stream_build_row`, the 5-digit HUD update, any IRQ that lands in it | 8015 max | 29780 (frame) | `test_demo.py::test_full_cycle_no_ram_writes_every_mode_in_order` |
| The same, with a state change (pause, manual control, Start: the two HUD text rows are rebuilt, one row a frame) | 17654 max | 29780 (frame) | `test_demo.py::test_controls_pause_manual_start_and_next_mode` |
| PPU work of the NMI (OAM DMA, flush, registers, split set-up), the demo's HUD entries, a Streaming column or row and the sound update not included | 2021 max | 2273 (vblank) | both tests above |
| A mode switch: blank frame, Room load with the NMI still running (the NMI then takes its lag path and runs only the sound update), first picture | 3 frames (split test), 11 (horizontal Room), 12 (vertical Room); the test accepts 14. The NMI takes its lag path in them (the main loop is busy loading) by design; there is no lag frame anywhere else | no frame limit; the sound update still runs once per frame | same |
| Hardware stack peak, software stack peak (the runner checks both with its 16-byte margin; they are not opted out) | 27 of 64 bytes, 26 of 128 bytes | margin 16 (R49.9) | `test_demo.py::test_full_cycle_no_ram_writes_every_mode_in_order` |
Building a 32-Tile text row costs about 12,000 to 14,000 cycles in cc65 code (a Metatile column costs 1361), so the demo writes one HUD row per frame; both rows in one frame took 42,298 cycles in the first version and lagged the frame (found by this test). The mode timers are build constants in `engine/src/demo.c`: `DEMO_SPLIT_FRAMES` (300, overridable with `-D`) and `DEMO_DWELL_FRAMES` (60). The full sweep of every mode takes about 15 seconds in headless Mesen, so the test uses the same values as the hardware demo.
The player marker (one Sprite written to `oam_buf` by `marker_update` in `demo.c`, sent by the existing OAM DMA) added about 320 cycles to the main-loop logic of a frame (7694 to 8015; 17339 to 17654 with a state change) and nothing measurable to the NMI: the DMA already copied the whole buffer, and the Sprite palette adds 16 bytes to one queue entry of a mode switch (2022 to 2021 is noise from the changed switch frames).
## Test variables in their own segments (task 5)
Task 5 moved the harness test variables, the demo variables and a few test-only counters into the linker segments `TESTZP`, `TESTBSS`, `TESTCODE` and `TESTRODATA` (`engine/cfg/mmc3_spike.cfg`). Zero-page variables stay in zero page, so no instruction changed size or addressing mode; only addresses changed. The same scripts as `test_horizontal_room.py::test_budgets_are_reported_and_within_limits`, `test_nmi_with_a_column_and_generic_entries_fits_vblank` and the vertical counterparts were run on the ROM before and after the move: `stream_build` 1365, `stream_flush` 712, NMI with a column 1523, NMI with a column and a full generic queue 2003, `stream_build_row` 1392, NMI with a row and a full generic queue 2010 are identical in both ROMs, and the main-loop logic maximum differs by 1 cycle in the vertical Room (4691 before, 4692 after). No figure above changes because of task 5.

## Plan against measured, and the banked call (task 5)

Plan against measured (design 3.4 line against the worst figure above): NMI PPU work 2010 against 1900, IRQ on frames with a second split 304 against 200. Both stay inside their real limits (vblank 2273, one frame). Every other measured line is under its plan line.

| Item | Cycles | Bytes | Task | Measured by |
|---|---|---|---|---|
| Banked call through `_call_bank`, wrapper only | 136 (75 to the callee, 61 back) | `_call_bank` 43, `mmc3_set_r6` 15, once | 5 | `docs/maintainer-notes/task-05/measure_call_bank.py` |
| Banked call including the call site | about 156 | 13 to 14 per call site (3 for a direct `jsr`) | 5 | same |

DR5 calls each subsystem once per frame: five to seven banked calls cost 780 to 1,090 cycles (2.6 to 3.7 percent of a frame), taken from the 700 cycles that design 3.4 leaves unassigned and from the 10 percent reserve, which must be re-checked after Milestone 2. The wrapper pushes 3 bytes of hardware stack and the nested `jsr` 2 more, about 7 bytes over the caller's depth.

## Real songs (task 5)

Two songs of a CC0 pack (Mercury and Mars), reduced to the 2A03 channels, played for a full loop in copies of the Engine with the features each needs. Measured by `test_harness/tests/test_audio_real_song.py` (Mesen 2.1.1, NTSC). Cycles of `famistudio_update`:

| Song | Music alone: min / mean / max | Two effects: max | Worst tick | Per-song limit (3,700) |
|---|---|---|---|---|
| Mars, no DPCM | 755 / 1,140 / 3,335 | 3,532 | pattern starts | accepted |
| Mercury, no DPCM | 717 / 1,300 / 4,007 | 4,403 (4,412 before task 8.1: the figure counts the interrupts that land in the tick, and removing the 17 cycles of `initlib` moved the start-up phase) | pattern 5, row 0 (frame 1,729 of the loop) | refused |
| Mars, DPCM (not supported) | 755 / 1,144 / 3,491 | 3,773 | pattern starts | refused as DPCM |
| Mercury, DPCM (not supported) | 720 / 1,339 / 4,386 | 4,794 | pattern starts | refused as DPCM |

The worst ticks are pattern starts, where every channel reads its stream and loads its instrument. The plan of 3,700 cycles (design 3.4, DR9) stays. A song whose worst tick, with the game's effect streams busy, is over 3,700 cycles is refused, naming the song, track, pattern and row (`test_harness/harness/song_limit.py`). The worst whole NMI of the accepted song (Mars) is 5,448 to 5,692 cycles, leaving at least 24,088 of the frame; Mercury's is 7,252 with DPCM (22,528 left). With DPCM playing, the DMC's sample fetches delay the split IRQ's timed writes by up to 5 dots on 1 to 16 of about 370 frames; DPCM is therefore refused (design.md section 11 item 15).
## Metatile lookup (task 8.1)
`engine/src/collide.s`, measured in the view-only ROM of the template Game_Project by `test_harness/tests/test_metatile_lookup.py` (Mesen 2.1.1, NTSC): 11,000 pixel positions, 1,000 in each of 3 template Rooms and 8 synthetic Room sizes. Cycles from the first instruction of the routine to the end of its `rts`; the `jsr` (6) and the caller's argument pushes are not in them. A sample during which the NMI or the split IRQ ran is left out.
| Routine | Path | Cycles (worst) | Budget | Task |
|---|---|---|---|---|
| `col_find` (register interface) | width 16, inside the Room | 86 | 110 | 8.1 |
| | other width (row pointer table), inside | 100 | 110 | 8.1 |
| | outside the Room | 43 (width 16), 81 (table) | 110 | 8.1 |
| `tile_at` (C interface) | width 16, inside / outside | 139 / 96 | 175 | 8.1 |
| | table, inside / outside | 153 / 134 | 175 | 8.1 |
| `props_at` (C interface) | width 16, inside / outside | 147 / 99 | 185 | 8.1 |
| | table, inside / outside | 162 / 137 | 185 | 8.1 |
How the budget was chosen: design 3.4 gives Player physics, state and collision 3,240 cycles a frame (3,500 until the Input row was raised), and the Physics_Step makes at most 5 lookups per axis (design 5.2), 10 for the Player. Ten lookups at the `col_find` budget of 110 cost 1,100, 34 percent of that allowance. The C entries add the copy of two arguments, the pop of the software stack and the return value: 65 cycles for `tile_at`, 75 for `props_at`, which gives 175 and 185. Ten Player lookups through the C interface at its budget of 175 cost 1,750 cycles, 54 percent of the allowance, before the `jsr` (6) and the caller's argument pushes, so the Physics_Step of task 8.2 should call `col_find` (or a routine that tests a whole edge in one call) and leave the C interface to code that is not hot (Items, projectiles).
`col_set_room` runs once per Room load: 574 cycles measured for a width of 256 (the row pointer table; the figure includes about 15 cycles of the probe's loop), a little less for width 16.

## Open items and not verified

None recorded in this file. The guide of each task lists its own open items.
## Physics_Step (tasks 8.2, 8.3 and 8.4)
Measured by `test_harness/tests/test_physics_step.py` (Mesen 2.1.1, NTSC) in the view-only ROM of the template Game_Project: 50 random input sequences of 3,600 steps in random Rooms (16 x 13, 16 x 16 and 19 x 13 Metatiles, with solid, platform and ladder cells and pits), hitbox 10 x 22 (the template hero). Cycles are counted from the first instruction of `physics_step` to the end of its `rts`; a step during which the NMI or the IRQ ran is left out (the interrupt adds its own cycles). The Physics_Step runs in code bank 0, so the main loop pays one banked call per frame (DR5: 136 cycles in the wrapper, about 156 with the call site) on top of these figures.
| Item | Cycles | Limit | Measured by |
|---|---|---|---|
| `physics_step`, normal physics (walking 1.5, terminal 4.0; instant acceleration), 170,876 steps | 2,676 max, 1,495 mean, 655 min | 3,240 less the 156 of the banked call = 3,084 (design 3.4: Player physics, state and collision) | `test_p9_50_random_sequences_of_3600_steps` |
| `physics_step`, the largest speeds (walking 8.0, terminal 16.0, Gravity 1.0), 12 sequences, 40,966 steps | 2,690 max, 1,526 mean | same | `test_p9_with_the_largest_speeds` |
| `physics_step`, slow accelerations (0.5, 0.25, 0.125: `approach` takes its add and subtract paths), 12 sequences, 40,932 steps | 2,647 max, 1,558 mean | same | `test_p8_and_p9_with_slow_accelerations` |
Task 8.2 measured 2,467 max and 1,363 mean; task 8.3 adds `approach`, the Coyote_Time and Jump_Buffer checks, the counter updates and the event byte. The worst case after 8.3 is 2,690, which with the 156 cycles of the banked call is 2,846 of the 3,240 cycles of design 3.4 (88 percent). The figures are the largest seen in random play, not a proved bound; the worst path makes the same 5 lookups as before and the 8.3 code adds straight-line work (the worst case rose by 209 cycles in the normal runs and by 250 in the fast runs).
### After task 8.4 (the Player state machine, pause and controller read)
The state machine is part of `physics_step`, in the same banked call: no new call is made for it. The dispatch on the State_Byte, the Start toggle, the button mask and the state update add straight-line work to every step. Re-measured with the same tests:
| Item | Cycles | Limit | Measured by |
|---|---|---|---|
| `physics_step`, normal physics, 170,326 steps | 2,836 max, 1,590 mean, 807 min (2,676, 1,495, 655 after 8.3) | 3,084 | `test_p9_50_random_sequences_of_3600_steps` |
| `physics_step`, the largest speeds, 40,816 steps | 2,847 max, 1,626 mean (2,690, 1,526) | 3,084 | `test_p9_with_the_largest_speeds` |
| `physics_step`, slow accelerations, 40,776 steps | 2,804 max, 1,652 mean (2,647, 1,558) | 3,084 | `test_p8_and_p9_with_slow_accelerations` |
| `physics_step` with random Start presses, pauses, held states and state requests (P12), 176,228 steps | 2,828 max, 601 mean, 56 min (a step that is paused or held does almost nothing) | 3,084 | `test_p12_50_random_sequences_of_3600_steps` |
| `pad_read_stable`, clean bus (two reads) | 301 | design 3.4 gives Input 460 (decided) | `test_the_controller_read_returns_the_buttons_and_survives_one_corrupted_read` |
| `pad_read_stable`, one corrupted read in the second pass (four reads) | 609 | same | same test |
| `request_state` | not measured separately: a table lookup of under 60 cycles, called between steps, not in every frame; the one the step makes itself is inside the figures above | | |
The worst `physics_step` after 8.4 is 2,847 cycles. With the 156 cycles of the banked call that is 3,003 of the 3,240 of design 3.4 (93 percent; 2,846 after 8.3). The state machine therefore costs up to about 157 cycles of the worst case. The figures are the largest seen in random play, not a proved bound.
Input: design 3.4 gave Input 200 cycles. `pad_read_stable` needs two full reads (about 150 cycles each) to see that two reads agree, so it costs 301 cycles when the bus is clean, plus 156 for its banked call if it is called from C: 457. The user decided (option a of open item 1 in the guide of 8.4) to accept the read as built and raise the Input row to 460 cycles. The 260 cycles are taken from the Player physics row, which goes from 3,500 to 3,240; its measured worst case is 3,003 with the banked call, so 237 cycles of slack remain. The frame total of the two rows, `physics_step` 3,003 plus the read 457, is 3,460 of their 3,700. The subtotal of design 3.4 (26,100), the reserve and the unassigned cycles are unchanged. The read in the spike, harness and demo ROMs (`pad_read`, `frame.s`) is unchanged.
The worst path makes 5 Metatile lookups (`col_find`, 100 cycles at most each): 3 on the column of the leading edge and 2 on a row of the hitbox, or 2 on the support row and 2 for the landing or ceiling row. Design 5.2 allowed 5 lookups on each axis, 10 in all. A taller hitbox adds one lookup per 16 pixels of height; a wider one adds one per 16 pixels of width.


### After task 8.5 (extra airborne jumps, damage, Knockback and invincibility)
`damage_player` is a separate call between steps; the step gained the extra jump test and the two counters (the invincibility counter, the Knockback timer and the end of KNOCKED_BACK). Re-measured with the same tests; the figures of 8.4 are in brackets:

| Item | Cycles | Limit | Measured by |
|---|---|---|---|
| `physics_step`, normal physics, 170,172 steps | 2,858 max (2,836) | 3,084 | `test_p9_50_random_sequences_of_3600_steps` |
| `physics_step`, the largest speeds, 40,779 steps | 2,870 max (2,847) | 3,084 | `test_p9_with_the_largest_speeds` |
| `physics_step`, slow accelerations, 40,776 steps | 2,821 max (2,804) | 3,084 | `test_p8_and_p9_with_slow_accelerations` |
| `physics_step` with random Start presses, pauses, held states and state requests (P12), 176,221 steps | 2,850 max (2,828) | 3,084 | `test_p12_50_random_sequences_of_3600_steps` |
| `physics_step` with random damage, Knockback, invincibility, requests and 0 to 4 extra jumps, 46,665 steps | 2,832 max; an extra jump step 2,298 max, a step that ends Knockback 2,096 max | 3,084 | `test_random_play_with_damage_knockback_invincibility_and_extra_jumps_follows_the_model` |
| the same at the largest speeds and a Knockback of 8 pixels, 23,381 steps | 2,846 max | 3,084 | `test_random_play_with_the_largest_speeds_follows_the_model_and_fits_the_budget` |
| an extra jump with a wall on the leading edge and a ceiling above (5 lookups), constructed | 2,220 (2,040 for the same step with no extra jump) | 3,084 | `test_the_worst_cases_of_the_new_paths_fit_the_step_budget` |
| `damage_player`, from its first instruction to its return, including the pop of the two stack arguments | 73 to 100 when nothing happens, 346 to 351 for a hit (156 when the Knockback duration is 0), 189 to 191 for a kill | called between steps; no row in design 3.4 yet (Combat and Enemies) | `test_random_play_with_damage_knockback_invincibility_and_extra_jumps_follows_the_model` |

The worst `physics_step` after 8.5 is 2,870 cycles, from 2,847. With the 156 cycles of the banked call that is 3,026 of the 3,240 of design 3.4 (93 percent): 214 cycles of slack remain (237 after 8.4). The two counters and the extra jump test cost 17 to 23 cycles in every step; the code that is only run on an extra jump, on a request to end Knockback and in `damage_player` is not in the worst random path, which is a landing step. A step that did a landing and ended Knockback at once is the largest sum of new work on the existing worst path (the end costs a `request_state`, under 60 cycles): about 2,930 with that, 3,086 with the banked call, which still fits (an estimate, not measured as one step). The figures are the largest seen in random play, not a proved bound. `damage_player` is called once for each hit, not each frame, so it is not part of the steady figure; its banked call adds about 156 and the pushes of its three arguments about 40.
### The slide (task 13A.9, `-D SLIDE` only)
Measured by `test_harness/tests/test_slide.py` (Mesen, NTSC) in the view-only ROM of a copy of the template with a slide Ability (16 frames at 2.5 pixels a frame, the hitbox 10 x 12 while sliding, 10 x 22 standing): the 200 random Rooms of the property test (low ceilings, walls, ledges under low ceilings, platforms), 300 steps each, play heavy with slides, jumps and walking.
| Routine | Measured (cycles) | Budget | Test |
|---|---|---|---|
| `physics_step`, every timed step of the property test, 56,602 steps | 2,957 max (a slide that leaves a ledge under a low ceiling: the walk-off, the fall and the stand-up test in one step), 1,675 mean | 3,084 | `test_property_the_player_hitbox_never_overlaps_a_solid_metatile_after_a_physics_step` (asserts every step) |
| `physics_step` in SLIDING, 10,818 of those steps | 2,835 max, 1,758 mean | 3,084 | same |
| `physics_step`, a constructed run (start, the extension under a ceiling, the wall, the slide back, the stand-up) | 2,691 max (the stand-up step) | 3,084 | `test_a_slide_step_stays_inside_the_physics_row_of_the_frame_budget` |
With the 156 cycles of the banked call the worst step is 3,113 of the 3,240 of design 3.4 (127 cycles of slack). A first version of the stand-up test scanned every row of the strip above the slide hitbox and measured 3,323 on the ledge step; it now scans only the Metatile rows that the slide hitbox does not reach (one row scan on flat ground). The ROMs without `-D SLIDE` run the same code as after 8.5.
### Drifting Metatiles (task 13B.6, `-D DRIFT` only)
Measured by `test_harness/tests/test_drift.py` (Mesen, NTSC) in the drift demo (the `drift_demo` project built with `--arena`, with its three Enemies; the Player is put at a random place of Room yard every 90 frames) and in the `drift_slide_demo` project built with `--sprites`. Cycles are counted as in the table above (a step that an NMI or an IRQ interrupted is left out); `ph_drift_step` is timed from its first instruction to its `rts` (`ph_drift_step` and `ph_drift_rts` are timing hooks).
| Routine | Measured (cycles) | Budget | Test |
|---|---|---|---|
| `ph_drift_step` on a drifting Metatile (Player standing, the move and the wall scan), 6 sequences of 3,600 frames, 1,010 steps | 1,361 max (1,266 to 1,361 in the six runs), about 1,280 mean | inside the Player physics row | `test_random_play_on_the_belts_stays_inside_the_physics_row_and_never_lags` (prints it) |
| `ph_drift_step` standing on a Metatile without a drift (the lookup only) | 276 to 293 max in the first three runs (not kept in the test) | same | measured once in the test run of the first build |
| `physics_step`, every timed step of the same 6 sequences (drift steps included), about 12,000 steps | 3,161 max, about 1,740 mean | 3,084 (3,334 with a drift) | same (50 sequences of 3,600 frames in the long test) |
| `physics_step`, a slide under the low passage on `belt_right` (the stand-up test every step, plus the drift) | 3,073 max (the slide step; the run has no step above it) | 3,084 | `test_a_slide_under_a_low_ceiling_on_a_belt_stays_inside_the_physics_row_and_does_not_lag` |
After the jump momentum was added (a few instructions in `ph_horizontal`, none in the air) the six sequences give a worst step of 3,161 (seed 5: a landing on a belt, the landing step plus the drift step) and the slide under a ceiling on a belt 3,073. The landing on a belt is therefore over the 3,084 of the physics row by about 80 cycles, with the banked call 3,317 of 3,240. A ROM with `-D DRIFT` is allowed 250 more (3,334, taken from the unassigned cycles of design 3.4); no frame lags in any run. The test limit is `DRIFT_STEP_CYCLES`. The long test shows the 50 sequence maximum. The drift step is a lookup (`col_find`, about 110 cycles, plus the set-up) and then `ph_move_x` of the walk, so a standing step with a drift costs about 1,300 more than one without. A shorter version that scanned the wall only when the leading edge entered a new Metatile column cost 780 on average and 1,514 at the worst (more than the plain one at the worst) and was not kept. An Enemy: `enemy_drift` runs once for each active, stunned or knocked back Enemy that has gravity (one `ROWSETUP` and, on a drifting Metatile, one `mvx` step; not measured separately); no frame of the demo lags with three Enemies in the Room (`test_a_carried_enemy_stops_at_a_wall_and_no_frame_lags`, the property run). The ROMs without `-D DRIFT` run the same bytes as before.

2026-12 (task 30.7): after task 30 the long test's worst step (50 sequences, seed 5400: a landing on `belt_right` at x 73, the landing step plus the drift step) was 3,470 cycles, 3,517 with the follow-up fixes, over the 3,334. The profile of that step: the collision scan (`ph_scan`) about 600, `col_find` about 750 (9 calls), `ph_pixadd` 324, the drift step 1,402. Shortened, with the same behaviour (the state hash of the run is unchanged): `ph_pixadd` without pha/pla (8 cycles a call), `ph_addv` moves the high byte by the carry and the sign (about 17 a call), the room width inline in `ph_room_clamp` (`ph_room_limit` removed), and the drift velocity stored directly in `ph_drift_step` (no copy through the stack). Now 3,321 worst over the 50 sequences, the drift step 1,305 worst and 1,239 mean (`test_random_play_on_the_belts_stays_inside_the_physics_row_and_never_lags`).
## The playable stand-in demo (task 8.7)
Measured by `test_harness/tests/test_playtest.py::test_the_frame_cycles_stay_inside_the_budget` over the recorded session of the demo ROM (`nesbuild build <project> --playtest`, the template's hub Room, 1,240 frames of the main loop after the Room load; Mesen 2.1.1, NTSC). Each part runs from one label to the next of the main loop (`test_harness/lua/playtest_check.lua`); the maxima come from different frames. The demo has no Sound_Engine, so the NMI is only its PPU work.
| Part | Cycles (max) | Row of design 3.4 | Measured by |
|---|---|---|---|
| Controller read, `_pad_read_stable` entry to the hazard test, with the edge logic | 448 | Input 460 | same |
| Hazard test `pt_touching_hazard`, to the entry of `physics_step` (the frame of a hit includes `damage_player` and its banked call) | 2,643 after task 9.7 (`col_hazard_box` in collide.s scans the cells in assembly; was 4,282 with a `props_at` call per cell, about 2,000 in an ordinary frame) | part of Player physics, state and collision (3,240); not built in the final Engine before task 18.2 | same |
| `physics_step` entry to the box drawing (the Physics_Step, its return and the bank restore; the 80 cycles of the wrapper's entry are not in it) | 2,814 | Player physics, state and collision 3,240 | same |
| `pt_draw_box` (6 Sprites, C) | 6,254 | OAM build 3,500 for 64 entries; the real OAM builder is task 13.3 | same |
| `pt_draw_hud` (at most two entries a frame) | 7,764 | HUD build 800; a demo diagnostic, not the HUD of task 13 | same |
| The whole main loop frame, `frame_begin` to `frame_end` | 17,873 | 23,980 left to the main loop once the NMI (1,900), the Sound_Engine (3,700) and the IRQs (200) are taken from the 29,780 of the frame | same |
| NMI PPU work (OAM DMA, flush with the status line, registers, split set-up), frames that did not lag | 1,032 | 2,273 (vblank) | same |
No frame lags after the Room load (the load itself takes one lag frame). The C code of the box and the status line is the cost: cc65 spends about 500 cycles on each Sprite, and `ppu_queue` about 190 cycles on each byte. Both are demo code; 13.3 and the HUD task replace them.

## Camera and Room triggers (task 9.1)
Measured by `test_harness/tests/test_world.py::test_the_camera_and_trigger_cycles_stay_inside_the_budget` in the task 9 test ROM (`nesbuild build <project> --world-probe` with the template Game_Project; Mesen 2.1.1, NTSC). Each figure runs from the first instruction of the routine to the end of its `rts`; a call with an NMI or IRQ inside is not counted, and the banked call (about 156 cycles, DR5) is not in it. Camera: 18 random Player paths of up to 16 pixels a frame over Rooms of 32, 47 and 256 Metatiles wide and 26, 40 and 240 tall, both directions to both clamps. Triggers: 1,200 random calls in Rooms with 0, 1, 2 and 4 Doorways and as many Doors.
| Item | Cycles (max) | Limit in the test | Row of design 3.4 |
|---|---|---|---|
| `camera_update`, no Streaming entry | 504 (Horizontal), 507 (Vertical) (task 13A.1, centred Camera; 503 and 506 before; 471 before the bank move) | 600 | Camera and Doorway/Door triggers 700 (see below) |
| `camera_update` with a column (`stream_build` inside, up to 1,361) | 1,967 (task 13A.1; 1,989 before; 1,914 before the bank move) | 2,400 | Streaming build 1,500 for the builder; the Camera part is in Camera and Doorway/Door triggers 700 |
| `camera_update` with a row (`stream_build_row` inside, up to 1,392) | 2,241 (task 13A.1; 2,275 before; 2,324 before the bank move) | 2,400 | the same |
| `camera_start` (once per Direct_Load, rendering off) | 543 | 900 | none: a load frame (rendering off) |
| `triggers_test`, no Doorway and no Door | 281 | 300 + 340 per region | Camera and Doorway/Door triggers 700 (see below) |
| `triggers_test`, 1 Doorway and 1 Door | 1,052 (888 before the bank move) | 980 | the same |
| `triggers_test`, 2 and 2 | 1,310 (1,146 before) | 1,660 | the same |
| `triggers_test`, 4 and 4 | 1,819 | 3,020 | the same |
Design 3.4 has a row "Camera and Doorway/Door triggers" of 700 cycles (added with task 9.1, approved by the user): all of it from the unassigned cycles, so the subtotal is 26,800 (was 26,100), the unassigned cycles 0 and the reserve stays at 2,978, the 10 percent of R9.24 (26,800 + 2,978 = 29,778). The Camera's own part is up to about 930 cycles in a frame with a row (2,324 less the builder, which the Streaming build row of 1,500 already holds), and the triggers cost about 150 to 250 cycles per region the Player is near. For the tour of 9.6 (a Room has at most 2 Doorways and 1 Door) the estimate is about 2,500 cycles for the Camera with its banked call and about 1,100 for the triggers with theirs, against the 6,107 cycles that the 8.7 frame leaves (17,873 of 23,980). The measured worst cases (Camera 506 with no new column, up to 2,275 with a row; triggers 281 to 1,819) are planning figures that exceed the row of 700 in the worst frames. The 8.7 frame has real headroom (17,873 of 23,980), and task 15 re-measures the full frame. Over-row items are tracked this way (box drawing, status line, hazard scan). 9.6 measures the real figure.
Task 9.4 moved world.s, transition.c and fade.c to code bank 2: a `triggers_test` hit calls `request_state` (bank 0) through the trampoline, which adds 164 cycles measured (the table rows above are after the move; the limit column in test_world.py allows `REQUEST_STATE_BANKED` = 160 plus the old figure). The Camera makes no banked call; the table rows above are the latest measured worst cases (503/506 plain, 1,989/2,275 with an entry, 543 for camera_start).

The NMI now restores `$8000` from `mmc3_select` in every build when the Sound_Engine is off (task 9.1, decision 1): `audio_nmi` runs `lda`, `bne` (not taken), `lda`, `sta`, `rts` (19 cycles) instead of `lda`, `beq` (taken), `rts` (13), so 6 cycles more per NMI with the Sound_Engine off, and 1 more with it on (`bne` taken, 3, instead of `beq` not taken, 2). The PPU work of the NMI (2,010 of 2,273 in the worst case) ends before `audio_nmi` is called and is unchanged. The NMI plan of design 3.4 is 1,900 for the PPU work, and the measured 2,010 was already over it; the limit that counts is vblank (2,273), so 263 cycles are spare as before.

## Transition_Scroll (task 9.2)
Measured by `test_harness/tests/test_transition.py::test_the_transition_frames_stay_inside_the_cycle_budget` in the task 9 test ROM of the template (Mesen 2.1.1, NTSC): the two chains of the test (start to hub to climb to hub to start through the real Doorways, and hub to start to hub to climb to hub to start with records of the other directions) at Transition_Speed 1 and 8, 2,376 transition frames. `transition_step` and `transition_begin` are C code without an `rts` label, so each figure runs from the first instruction to the probe's `wp_after`: the return half of the banked call and the store of the result are inside (an upper bound), the first half of the banked call (about 85 cycles) is not, and the cycles of the split IRQ that lands inside are taken out (a call with an NMI inside is dropped).
| Item | Cycles (max) | Limit in the test |
|---|---|---|
| `transition_step`, horizontal axis, a column queued (`queue_column` inside, about 1,560 more than a frame without an entry) | 5,006 | 6,000 |
| `transition_step`, vertical axis, a row queued (`queue_row` inside, about 1,740 more) | 5,784 | 6,000 |
| `transition_step`, no entry (horizontal / vertical) | 3,443 / 4,014 | 4,200 |
| `transition_begin` (once per transition; the kept coordinate is clamped into the Doorway span: 7,957 on the old chains, 7,489 on the current chains of `test_transition.py` in task 9.7, whose kept coordinate needs no division) | 7,957 | 8,000 |
| The NMI's PPU work on a transition frame (`nmi` to `nmi_ppu_done`) | 1,380 | 2,273 (vblank) |
A transition frame runs no Physics_Step, no Enemy, projectile or timer update and no Camera update (R14.3, R14.4; task 9.4 enforces it), so its work replaces the gameplay rows of design 3.4 instead of adding to them: with the banked call (156) and the drawing of the Player's Sprites (the stand-in box of 8.7 costs up to 6,254) a transition frame is about 12,200 cycles of the 23,980 the main loop has. `transition_begin` runs on the first frame of the transition, not on the frame of the trigger: the trigger frame already holds the Physics_Step, the Camera and the triggers (about 21,450), and about 8,000 more would make it a lag frame; the first transition frame is then `transition_begin` plus the first `transition_step`, about 13,900 with the two banked calls. The exit position of R12.4 is the same on both frames, because no Physics_Step runs once the trigger has set IN_TRANSITION.
The NMI's `stream_flush` writes `stream_mirror` to `$A000` on every non-lag NMI in the task 9 ROM (`.ifdef WORLD`, `lda` and `sta` absolute, 8 cycles). The worst PPU work of the NMI (a column plus a full generic buffer, 2,010 above) becomes about 2,018 in that ROM, inside the 2,273 of vblank. The other ROMs do not have the write.
`transition_step` is C because it runs only in transition frames. If a later task needs those cycles (for example a heavier Player drawing during the transition), the step can move to assembly; the same holds for `transition_begin`, whose cost is mostly cc65's stack-based 16 bit arithmetic.

## Fade_Transition and Direct_Load (task 9.3)

Measured by `test_harness/tests/test_fade.py::test_the_fade_frames_stay_inside_the_cycle_budget` in the task 9 test ROM of a copy of the template with two Areas (Mesen 2.1.1, NTSC): a chain of seven fades (a Door within an Area, a Doorway fade into another Area, a Door within the new Area, a respawn, a Door back with the Area_Intro, a New Game style respawn, and one with a fade of 8 frames and an intro of 60), 742 calls of `fade_step`. `fade_step` is C code without an `rts` label, so each figure runs from its first instruction to the probe's `wp_after`: the return half of the banked call and the store of the result are inside (an upper bound), the first half of the banked call (about 85 cycles) is not, the cycles of a split IRQ that lands inside are taken out (a call with an NMI inside is dropped).
| Frame of the fade | Cycles (max) | Limit in the test |
|---|---|---|
| Fade-out or fade-in frame that writes the palettes (3 entries, 27 bytes, built in the PPU buffer) | 7,990 / 8,127 | 8,500 / 8,600 |
| Fade-out or fade-in frame without a palette change | 641 / 668 | 800 |
| Area_Intro frame that writes a band entry (5 frames, 32 bytes each) | 5,421 | 5,800 |
| Area_Intro frame without one | 572 | 800 |
| Ready_Screen frame (the stand-in) | 357 | 800 |
| Load frame that opens the destination (`room_open_for_fade`, `camera_start`, first unit) | 2,440 | 3,000 |
| Load frame (one `queue_column` or `queue_row`) | 2,704 | 3,000 |
| The NMI's PPU work on the worst frame of the chain (palette entries, a column, the band) | 1,456 | 2,273 (vblank) |

A fade frame runs no Physics_Step, Enemy, Camera or Streaming work, so with the banked call (about 156) and the 8.7 stand-in box (6,254) the worst frame is about 14,500 of the 23,980 cycles. No frame lags, load frames included (`lag_count` is the same at the end as at the start of each fade). The palette change costs about 300 cycles a byte in cc65 code; a first version that tested the level inside the per-byte loop measured 11,273 (palettes) and 9,728 (band) and was cut to the figures above. The budget does not need it faster. The fade has no row in design 3.4: it is one of the frames in which the Player, Enemies and Camera do not run.

## Transition frame driver (task 9.4 part B)
Measured by `test_harness/tests/test_rules.py::test_the_transition_frame_driver_stays_inside_the_cycle_budget` (Mesen 2.1.1, NTSC; a scroll right, a scroll up, and a Door fade; from the first instruction of `transition_frame` to the probe's `wp_after`, so the banked call's return half and the probe's store are inside; the idle figure also holds the probe's 16 byte stand-in loop of about 400 cycles).
| Call of `transition_frame` | Measured worst | Limit in the test |
|---|---|---|
| idle (`TF_GAMEPLAY`), probe loop included | 1,132 | 1,250 |
| first call of a Transition_Scroll (exit hook, `transition_begin`, first step) | 10,955 | 12,000 |
| scroll frame | 3,881 | 4,300 |
| first call of a fade (exit hook, `fade_begin`, first step) | 10,308 | 11,400 |
| fade frame (a palette-writing frame) | 8,292 | 9,200 |
| last frame (arrival, ladder test, enter hook) | 4,077 | 4,400 |
The first call is a one-time cost of a transition (`transition_begin` up to 7,489 plus the first step; all six figures re-measured in task 9.7 after the carry rule and the `TX_UNALIGNED` refusal: the first call of a scroll went from 10,857 to 10,955 and the last frame from 3,988 to 4,077, the carry rule's cost). The 8,291 of a fade frame is a frame that writes palettes (the 9.3 table has 8,500 for that case). A transition frame runs no Physics_Step, Enemy or Camera work, so each frame fits in 29,780 cycles. The driver's own overhead is the difference to the piece alone and is not measured separately; the figures are the worst of three chains, not a proved bound.

## The tour, whole route with the Sound_Engine (task 9.6, part 4)
Measured over the recorded session `test_harness/recordings/tour.txt` (5,065 frames), re-measured in task 9.7 after the `TX_UNALIGNED` refusal and the assembly hazard scan (`test_tour_session.py::test_frame_cycles_of_the_whole_route_stay_inside_the_budget_and_no_frame_lags_after_the_loads`; Mesen 2.1.1, Mars, Theme and Blip playing, no sound effects), `frame_begin` to `frame_end` with the interrupts inside it, by kind of frame. The main loop has 23,980 (29,780 less the NMI 1,900, the Sound_Engine 3,700 and the IRQs 200). "With the NMI" is the NMI before the frame plus the frame.
| Frame | Main loop worst | With the NMI | Main loop budget |
|---|---|---|---|
| gameplay, Camera not moving | 20,259 | 22,469 | 23,980 |
| gameplay with the Camera moving (the vertical climb is the worst) | 22,742 | 26,581 | 23,980 |
| trigger frame (Doorway or Door hit) | 20,299 | 22,600 | 23,980 |
| Transition_Scroll frame | 22,608 | 26,579 | 23,980 |
| fade frame | 20,618 | 23,036 | 23,980 |
| respawn frame | 16,957 | 19,095 | 23,980 |
| refusal frame (`transition_begin` refused the scroll, the fade begins in its place) | 20,456 | 23,470 | 23,980 |
No frame lags after a Room load. The whole NMI (first instruction to `rti`) is at most **6,271** cycles (6,279 in the 9.6 measurement), against the 5,800 that design 3.4 sets aside for the NMI, the Sound_Engine and the IRQs together (1,900 + 3,700 + 200 is 5,800); task 15 re-measures it with the full frame. The worst main-loop frame plus the worst NMI is 22,742 + 6,271 = 29,013 of 29,780 (767 cycles left; 79 before task 9.7). Every row is inside the main-loop line of 23,980: the refusal frame, 24,044 in 9.6, is 20,456 since the hazard test no longer runs a `props_at` call per cell.

## The HUD (task 13.1)
The message line of part F (message set-up, entry, clear entry and cover step, with their cycles) was removed in task 13A.11; its rows are gone from the table below.
Measured in Mesen by `test_harness/tests/test_hud_name_health.py`, `test_hud_meter.py`, `test_hud_flash_icons.py` and `test_hud_session.py` on the `--hud` ROM; `hud_update` with its `jsr` and `rts`, worst clean sample (samples where the NMI or the scroll IRQ ran inside it are dropped). Row of design 3.4: HUD build 800.
| Part | Cycles (max) | Notes |
|---|---|---|
| `ppu_queue` (C, task 4.2 and 13.1 audit) | about 190 per byte, 400 to 500 per entry | a name, Health bar and Weapon_Meter redraw through it is about 5,500: the HUD does not use it (decision 8 of `docs/spec-proposals/hud-13-1.md`) |
| `hud_update`, steady frame | 80 (93 after 13A.12 B1/B2, 84 before) | 13A.12 B3: the weapon-icon change test moved from the start of `hud_update` to `hud_hook_wicon`; the steady test is `ora _hud_wsel`, `and _hud_wtmp` |
| Health inside a segment, Health delta, whole bar | 386, 502, 780 (786 for a new maximum, "full"; 13A.12 B3, measured by `test_hud_name_health.py`) | one element per frame; 802 and 808 after B1/B2, before B3 |
| Name | 378 | |
| Weapon_Meter redraw from uses, seconds, Item_Ammo | 756, 794 (821 by the full count), 746 | |
| Flash palette write, icon row | 353, 697 | |
| Arena: `hud_update` idle, shooting (mean, worst), weapon change | 49, 113 and 675, 859 | cellar with 4 Enemies; the meter looks every 4th frame |
| 13A.12 (part B2), `--hud --boss-probe` ROM: weapon icon (2 entries, 16 units), Weapon_Meter entry (8 units), Boss bar with the BOSS label (2 entries, 26 units) | 711, 655, 1,570 | worst frame of each unit count in an ad hoc run (`hud_update` from its first instruction to its `rts`, plus 12 for `jsr`/`rts`; NMI and IRQ samples dropped), not yet in a harness test: part C adds the rows to `test_hud_boss.py` and `test_hud_meter.py`. The Boss bar alone was not measured before 13A.12; both Boss entries together exceed the 800 row (the frame limit 29,780 is not near). Frames that queue nothing: 312 max |
| Arena, task 13A.12: meter updated during an Ammo_Warning flash (the frame after the flash event, any phase) | 778 max (739 in a second run) | ad hoc run of `arena_hud.lua` with the empty press and a weapon poke 0 to 7 frames later (the meter showed the new value 2 to 5 frames after the poke in every phase); the meter entry is 8 units, the flash event 7, both within the 40 of `HUD_FRAME_UNITS`. The 859 row (weapon change) is not re-measured: part C and `test_arena_cycles.py` |
| Worst whole frame in the recorded `--hud` session, loop plus NMI | 14,925 (18,919 in a Transition_Scroll, 17,694 in a Fade_Transition) | limit 29,780; one lag frame, the boot Room load |
Three frames are over the 800 row (the whole Health bar 807, a seconds redraw 821, the arena weapon change 859): carried to task 15 (decisions 24 and 35 of `docs/spec-proposals/hud-13-1.md`).
## The OAM builder (task 13.3 part C2)
Measured in Mesen by `test_harness/tests/test_sprites_builder.py::test_the_cycle_cost_of_one_build_with_all_budgets_full_and_with_the_player_only` on the `--sprites` ROM (`sprite_demo`), 40 builds each; one build is `oam_build` from the `jsr` to its return, with the NMI (first instruction to `nmi_end`, plus 13) and each IRQ (159) taken out. "All budgets full" is 22 entities, 62 of the 64 entries (Player 6 of 8, then 8, 12, 20, 8, 4 and 4); the counter changes each frame. Design 3.4 plans 3,500 cycles for the OAM build of 64 entries.
| Build | Cycles (min to max) | Limit | Notes |
|---|---|---|---|
| Player only (the hero, 6 entries, the other 58 entries cleared) | 2,404 to 2,459 | 2,600 (test) | design 3.4: 3,500 for 64 entries; the clear of 58 entries is about 930 of it |
| All budgets full, every entity facing right (62 entries, 22 entities) | 15,384 to 16,635 (18,514 raw, with the NMI or an IRQ inside) | 17,500 (test) | **4.8 times the 3,500 of design 3.4**; the Sprite loop is about 85 cycles per Sprite by the instruction count (62 Sprites, about 5,300) and the rest, about 500 per entity, is the sprite_table lookup, the Animation scan and step and the fetch (not measured separately) |
| All budgets full, every entity facing left | 21,931 to 23,182 (25,396 raw) | 24,500 (test) | the mirrored frame takes the 16-bit path: (23,182 - 16,635) / 62 is about 105 more cycles per Sprite |
Plan against measured: the OAM build 3,500 against 16,635 (right) and 23,182 (left) with the budgets full, 2,459 with the Player only. The test limits are regression limits above the measured figures, not the 3,500 of the design row; the row does not hold for a builder that reads each entity's Sprite_Definition, Animation and flip every frame (decision for the user). A one-frame Sprite_Definition keeps no Animation state and costs about 300 less. Size: code bank 4 1,021 bytes, fixed bank 33 bytes (the counter reset and the pstate table); RAM 33 bytes of BSS, 5 of zero page and 184 of TESTBSS (the test source of entities, not Engine RAM).
### The OAM builder after part C3 (speed)
Same test and method as above (40 builds each, NMI and IRQs taken out). Before is part C2, after is part C3; the max includes the first build after boot, which fills the definition slots (about 700 cycles more than a build in steady state).
| Build | Before (min to max) | After (min to max) | Limit (test) |
|---|---|---|---|
| Player only | 2,404 to 2,459 | 1,573 to 2,258 | 2,400 |
| All budgets full, facing right | 15,384 to 16,635 | 12,128 to 13,321 | 13,800 |
| All budgets full, facing left | 21,931 to 23,182 | 12,866 to 14,063 | 14,600 |
What changed: the Sprite_Definition data of an entity is read once and kept in a 4-slot zero-page table (slot = definition index and 3) for all later frames; it holds the Sprite count, palette bits, bytes per frame, frame 0, the last Animation record found, and a "safe zone" (x and y ranges, one pair for a mirrored entity) inside which every Sprite is inside the Playfield. An entity in its safe zone is written by a loop with no range test and no 16-bit math (x and y are sums modulo 256 whose true values are in range; a mirrored Sprite is `(x - 8) - dx`); a one-Sprite definition has no loop at all; the Animation record is looked up only when the wanted id changes; the Camera is subtracted once (as before, in the Player code); the budget is applied once per entity (a limit on the frame offset) instead of per Sprite; the flicker start is kept per category as (counter, n, start) and advanced by the counter's step, with the 8-step `mod` only for a first build, a smaller counter or a step of 64 or more; empty categories are skipped; the clear of unused entries writes 8 entries per round. Entities outside their safe zone (partly off screen or past the Playfield) use the C2 checked loops, so the OAM is the same bit for bit.
Where the cycles go (all budgets full, right, about 12,100 in steady state): the Sprite loops about 4,900 (about 72 cycles per Sprite with the loop; 60 to 100 for a one-Sprite entity), the per-entity test-source fetch and the category loop about 2,300 (22 entities; the real pools of part E replace the fetch), the per-entity slot check, safe-zone test and frame set-up about 3,000, the Animation state step about 1,200 (8 entities with several frames), the flicker start about 600, the clear, Player and R7 about 700. The goal of about 6,000 is not reached: the output of one Sprite is 4 stores, 3 reads from the frame and 4 index steps, and the 6502 needs about 70 cycles for that without self-modifying code, so 62 Sprites cost about 4,400 before any per-entity work. The next saving would be a frame format with the OAM stride (4 bytes per Sprite, changing `sprite_table` and so every ROM), which is a decision for the user.
Size after C3: code bank 4 1,708 bytes (C2: 1,021; the bank had 2,428 free, now 1,741), fixed bank 51 bytes, zero page 108 bytes (the `--sprites` ROM only), BSS 40 bytes, TESTBSS unchanged; RAM ends at $0770 (below $0780). The `--sprites` ROM pin moved to a2598229; no other ROM changed.
### The OAM builder after part D (the Player from `sprite_table`)
Same test and method (`test_sprites_builder.py::test_the_cycle_cost_of_one_build_with_all_budgets_full_and_with_the_player_only`, 40 builds each). Part D adds the choice of the Player's Animation by ph_state, ph_flags, ph_land, ph_vx and ph_vy, and the invincibility flicker test (R19.2); a frame in which the flicker hides the Player skips the Player code (about 6 entries less to write).
| Build | After C3 (min to max) | After D (min to max) | Limit (test) |
|---|---|---|---|
| Player only | 1,573 to 2,258 | 1,623 to 2,309 | 2,400 |
| All budgets full, facing right | 12,128 to 13,321 | 12,136 to 13,329 | 13,800 |
| All budgets full, facing left | 12,866 to 14,063 | 12,904 to 14,101 | 14,600 |
The Player's Animation choice costs about 50 cycles per build. The `--sprites` ROM pin moved to 40da2c41; no other ROM changed.
### The OAM builder in the arena (task 13.3 part F1)
The arena ROM (`-D ARENA`) draws the Player, the Player projectiles, the Enemies and the Enemy projectiles with `oam_build` (code bank 6 with `tour_run`; its cold part, a definition slot miss, the projectile constants and the checked loops of an entity at an edge, in code bank 0 through `call_bank`). It replaces `pt_draw_box_at`, `proj_draw`, `proj_draw_enemy` and `enemy_draw`. Measured by `test_harness/tests/test_arena_cycles.py` (`oam_build` from its entry to the return of its `jsr`, in the dearest logic pass of each tag, so an NMI that lands inside it is counted) and by a per-instruction profile of the shoot route with the interrupts taken out.
| Arena frame | `oam_build` (dearest pass) | Frame, NMI to `frame_end`: max (over 29,780) | Before part F1 (part E1) |
|---|---|---|---|
| cap (cellar, 4 Enemies, idle) | 3,406 | 22,422 (0) | under 29,780 |
| shoot (cellar, rapid_fire, the Enemies shooting) | 6,015 (an NMI inside; about 4,300 without it) | 32,486 (1 of 301) | 29,543 (0); 32,571 with the E1 Enemy-shot check |
| proj8 (4 Enemy projectiles kept live) | 5,225 | 28,756 (0) | 32,252 (1) |
| swing_cap, wchg_cap, grapple_cap | 2,619, 3,391, 3,095 | 24,552, 23,578, 22,244 (0) | under 29,780 |
| room_range_far (the dearest Room) | 4,175 | 23,287 (0) | under 29,780 |
Where the cycles go in the dearest shoot build (profile, interrupts out, 4,300 to 5,300): the Player about 900 (6 Sprites, its Animation step), each Enemy about 390 (2 Sprites, the direct path of a one-frame definition inside the Playfield), each projectile about 200 (the fast path: one 16-bit subtraction per axis against constants kept per kind until the Camera moves), the three category set-ups and flicker starts about 450, the clear (only the entries the last build wrote) and R7 about 150. The R27.2 Enemy-shot check (`ep_check`, enemy_a.s, the Sprite count of the last kind kept) costs about 130 in that frame (with E1's uncached check the shoot maximum was 32,571).
The shoot frame is the one over the limit: its logic was 237 cycles under 29,780 before this part, and the builder costs about 1,200 more than the four stand-in draws in that frame (the old draws wrote 2 fixed Tiles per Enemy and a fixed box). Means after this part: cap 19,610, shoot 23,891. A decision for the user (see the part F1 report).
### The arena frame after part F1b (speed: the shoot frame back under 29,780)
Same test (`test_arena_cycles.py`, frame = NMI to `frame_end`). The shoot frame was 32,486 after part F1 (one pass of 301; without the second NMI that lands in it, 30,833). Profile of that pass with the interrupts in (`lag_breakdown.py --profile shoot`, per routine): `enemy_frame` 10,995 (`enemy_a.s` 9,403 of it: the physics `phys`, `srow`/`scol`, `walk`, `sine_v`, `shooter_update`, `ky0`, `kx0`; `eproj_update` 1,462), `combat_frame` 4,841 (`proj_update` 4,688: `hit_slot` 2,314, `col_find` about 1,000), `oam_build` 4,362 (Enemies 1,766, projectiles 1,276, `draw_ent` 719), `pt_hazard_damage` 1,627, `physics_step` 1,994, `pickup_frame` 633, `pt_draw_hud` 430, `hud_update` 211, the NMI with the audio tick 2,367, `call_bank` about 600 (8 trampoline calls and 14 bank switches in the pass), other 2,435.
What changed (the OAM bytes and the game state are the same; the replay of `recordings/arena.txt` has the same per-frame state hashes before and after, so it was not re-recorded):
| Change | Saves in the worst shoot pass | File |
|---|---|---|
| `pt_touching_hazard` (the hazard test of `pt_hazard_damage`: the C function and the `col_hazard_box` scan) in assembler: the row is found once per row, the column range once; the same result and the same `col_hb_*` bytes (checked on 8,315 Player positions in three Rooms, hazards made of the ladder and wall Metatiles) | about 960 (1,627 to 670; 19 when the Player is invincible) | `collide.s` (fixed bank, TESTCODE, under `-D ARENA`; `col_hazard_box` is not in the arena ROM), `playtest.c` |
| `call_bank` for the arena: A kept in `tmp3` instead of on the stack, X untouched, the two bank switches written in place | about 70 per call, about 560 in the pass | `mmc3.s` (`.ifdef ARENA`) |
| `pickup_frame` fills the unused pickup entries with an offset in X and no per-entry recomputation; `grapple_draw` hides its 8 entries with 8 stores | about 75 (pickup), 20 | `pickup_a.s`, `arena_draw_a.s` |
| the Enemy x of `cat_enemies` made with the borrow kept | about 5 per Enemy | `oam_build.s` |
Measured (max of the frame, NMI to `frame_end`; over 29,780 in brackets): shoot 29,277 (0 of 301; was 32,486), cap 21,092 (0; was 22,422), proj8 27,660 (0; was 28,756), swing_cap 24,615 (0; 24,552), wchg_cap 22,196 (0; 23,578), grapple_cap 20,682 (0; 22,244), room_range_far 21,456 (0; 23,287). Margin of the shoot frame: 503 cycles. The frames of the `load` tag (Room loads, outside the limit) are 31,580 at most. Size: code bank 6 7,719 bytes (7,935 after part F1: `pt_touching_hazard` is in the fixed bank, `ARENA_FIXED_CODE_BYTES` +192 for it, the fixed tables keep 1,233 bytes free), RAM and zero page unchanged. The arena ROM pin moved (06367764 to 4de85b37); no other ROM changed.
Next options if the margin is needed (not done): the `enemy_frame` loop (`phys`, `srow` and `scol` reread the same Metatile row for every Enemy: a cache of the row pointer, about 150 per Enemy), `hit_slot` (the target loop of `proj_update`, about 300 by keeping the target boxes of the frame), `eproj_update` (the first-update `PIXAXIS` test, about 200).
### The arena frame after part F2 (the Swing, the pickups, the rings and the explosion in the builder)
Same test (`test_arena_cycles.py`, frame = NMI to `frame_end`; 18 tests, 22 seconds). `oam_build` now draws all six categories of the arena: the Swing as one more entity of the Player projectiles and weapons category (`swing_draw` keeps the Swing's state and leaves the Melee_Hitbox in `ob_swing`; the Tiles are `swing_emit`), the pickups of the Room (`pickup_frame` keeps the collection and leaves the address and number of the Room's records in `ob_pickups`), the Grapple_Point rings (read from the Room blob) and the explosion (read from the `blast_t` that `tour_run` passes to `oam_build`) as effects. The old draws are gone: the Swing's tile loop, `grapple_draw`, the pickup draw and fill, and the explosion's draw and `ex_hide`. Every Tile that is off the screen takes no entry (the old draws kept a hidden entry), the entries are compact behind the Player's region, and the flicker state covers all six categories (R30.11, R30.12).
| Arena frame | Part F1b | Part F2 (max, over 29,780) |
|---|---|---|
| cap (cellar, 4 Enemies, idle) | 21,092 | 20,906 (0) |
| shoot (cellar, rapid_fire, the Enemies shooting) | 29,277 | 29,105 (0 of 301); margin 675 |
| proj8 | 27,660 | 27,491 (0) |
| swing_cap, wchg_cap, grapple_cap | 24,615, 22,196, 20,682 | 24,805, 22,012, 20,496 (0) |
| room_range_far (the dearest Room) | 21,456 | 21,471 (0) |
| pickup frame, swing, grapple (empty pool) | | 11,546, 16,686, 15,157 (0) |
Routines in the dearest shoot pass: `oam_build` 4,445 (4,362 before: 83 more for the Swing check, the pickup count, the ring count and the blast check of a pass that draws none of them), `pickup_frame` 379 (633: it no longer reads the Camera or writes the entries), `swing_draw` 31, `grapple_draw` is gone. Not in the 18 frames, measured separately in Mesen (run of `arena_sprites.lua` route C, every category forced busy at every build: 4 Enemies, 8 projectiles, a Swing of 6 Tiles, 3 pickups, the Room's 2 rings, an explosion): `oam_build` 10,285 to 11,937 (median 10,968; the NMI inside is counted in the maximum); an explosion pass in the yard (empty pool, `arena_blast.lua`): 10,559 to 12,654 for the frame, NMI to `frame_end`. The explosion costs about 2,200 in the builder (8 elements, about 130 each, the set-up 250) against about 1,000 in `explode_frame` before; `explode_frame` itself now only follows the projectile.
Size: code bank 6 7,887 bytes (7,719 after F1b; 305 free), code bank 2 7,298 (7,568: the explosion's draw is out; 894 free), code bank 0 7,730 (unchanged), fixed code +7 (the reset of the new state); `ex_r` (12 bytes) moved to the fixed tables so that bank 6 can read it. RAM: BSS +12 bytes (`ob_swing` 6, `ob_pickups` 3, the flicker arrays of the Pickups and effects 3; the arrays start one byte below their first entry, so category 2 costs no byte) and zero page +4 (the `blast_t` pointer, 2; `ob_act` is 10 bytes for the Swing, 2). Free after this part: 8 bytes of RAM (BSS and TESTBSS end at $0777, the region ends at $077F), 0 of zero page ($02 to $FF are all in use, TESTZP included). The arena ROM pin moved (4de85b37 to 373d3a52); no other ROM changed.
Sprite_Budget of the arena (`arena/config/physics.yaml`): the rows are the real use now, sum 41 of 64: player 6, player_projectiles 10 (4 shots and the Swing's 6 Tiles), enemies 8, enemy_projectiles 4 (the R27.2 check does not allow less than 4 slots x 1 Sprite), drops_items 3, effects 10 (2 rings and the 8 Sprites of the explosion). The per-scanline analysis (R30.18) is not changed by these rows: it already took the budget caps and the figures are limited by the weapons and the Enemies (see the part F2 report).
### The OAM builder with the Bosses and drops and Items categories (task 13.3 part E2, the boss sprite ROM)
`boss_sprites` (`build --boss-sprites`: the `--hud --boss-probe` code base, `-D BOSS_SPRITES`) draws the Bosses (category 2: the Boss and every Boss_Part, the Animation by Lifecycle_State, the mirror by `boss_reserve[BRS_DIR]`) and the drops and Items (category 5: the whole frame 0 of the Item's Sprite_Definition, the blink of `item_a.s`) with `oam_build`. The loop is `tour_run`: `boss_frame`, `item_frame` (which writes no OAM entry here), then `oam_build`. Measured by `test_sprites_boss_items.py::test_the_cycle_cost_of_one_build_with_a_boss_and_items` (from the `jsr` return address to the return, interrupts taken out, 40 frames per case, counters `(7 k) mod 256`; the Player is the 6 Sprites of `hero`; the first build after the boot fills the definition slots):

| `oam_build` call | Cycles (min to max) | Entries written |
|---|---|---|
| Player only | 1,620 to 2,306 | 6 |
| Player and the warden (`foe`, 6 Sprites, walking: the Animation lookup and step) | 2,628 to 4,042 | 12 |
| Player, a Segmented Boss of 3 parts (`giant`, 12 Sprites) and 4 Items (the gem, 3 hearts: 4 Sprites, the budget) | 4,484 to 5,646 | 22 |
| the same with the Boss facing left | 4,520 to 5,682 | 22 |

Reading the rows: the warden adds 1,000 to 1,700 cycles to the Player-only call (6 Sprites with a two-frame Animation), and the 3 parts and 4 Items add about 1,600 to 1,900 more than the warden (16 Sprites, no Animation state: `giant` has one frame). The Bosses and drops and Items budgets add up to 16 entries, with the Player 8 at most 24 entries, so the 13,800 of the full plain builder (`test_sprites_builder.py`, 62 entries) does not occur in this ROM. The figures are with every builder variable where the sprite demo has it (zero page 108 bytes: `sl` and the hot variables); the arena's fast paths (`-D ARENA`) are not in this build.
Size: code bank 4 7,728 bytes (the builder is 2,099 of them; 464 free); fixed bank: `oam_flicker_reset` 32 bytes of CODE, 16 of RODATA, the tables `sprite_budget_table` 8 and `boss_sprite_table` 2, and `item_blink` (2 bytes) moves from code bank 6 to the fixed bank in this ROM only so that the builder can read it (`BOSS_SPRITES_FIXED_DELTA` -48: the reserved code area is 48 bytes smaller than the `--hud --boss-probe` ROM's; the fixed bank use is 8,164 of 8,192). RAM: BSS 54 bytes for the builder (flicker counter, Animation states of the Player and the Boss, the 7 flicker starts, the Items list); free after this part: 46 bytes of RAM (BSS and TESTBSS end at $0751) and 39 of zero page (TESTZP ends at $D8). The ROM's pin is f696ebf8; no other ROM changed.
### Sound events (task 13.4 part C, the sound demo ROM `--sound`)
`build --sound` (the sound demo project: the tour code base, `-D SOUND_EVENTS`) adds `engine/src/sound.inc` to the assembly unit of `audio.s`: `sound_event`, `sound_jingle`, `sound_music`, `sound_stop` and `sound_frame` for the main loop (they only write request bytes), and `sound_nmi`, which `audio_nmi` calls after the music and effect requests and before `famistudio_update`. No other ROM contains any of it (every ROM keeps its pin).
| Item | Figure | Measured by |
|---|---|---|
| `sound_nmi` (jingle count, priority test and start of the two stream requests) | 39 to 62 cycles a tick (3,557 for sound code plus update against 3,518 for the update alone, worst tick of the song) | `test_the_tick_with_the_events_and_the_low_health_loop_is_under_the_dr9_limit` |
| Worst tick, sound code plus `famistudio_update`, with the 12 events in rotation on stream 0 and the low-health loop on stream 1 | canyon (Theme) 3,557 (3,518 for the update alone); jingles intro 1,750, item 1,945, ability 1,750. DR9 limit 3,700: **143 under** for the song | same, `scene dr9` of `test_harness/lua/sound_events.lua` (the IRQ of the split can land inside, as in the arena measurement) |
| `sound_frame` (the low-health test, two 8 by 8 multiplies, once a frame in the main loop) | about 260 cycles while Health is not 0; 12 when `AUDIO_LOW_HEALTH_EFFECT` is absent | (est., counted from the code: 2 x about 110 + the compare) |
| `sound_event`, `sound_jingle`, `sound_music` | under 60 cycles each (est.) | |
| Fixed bank `$E000` (STARTUP + LOWCODE + AUDIO) | 7,225 bytes in the tour, **7,706** in the sound ROM (+481: the code 394, the tables 87), of 8,186: **480 free** | `test_sound_build.py` |
| RAM | +20 bytes of BSS (snd_req 2, snd_rpri 2, snd_pri 2, snd_jreq 1, snd_jt 2, snd_area 1, snd_low 1, snd_lt 1, sound_max_health 1, multiply temporaries 7) and +3 of TESTBSS (the test hooks of `tour.c`); DATA + BSS + TESTBSS 935 of 1,152 (**217 free**); zero page unchanged | same |
| Code bank 4 (`tour.c`: `tour_sound`) | 4,792 to 4,843 bytes (+51), of 8,192 | same |
| Music bank 5 | 503 bytes (one song, three jingles, 13 effects), 7,689 free | |
### Sound hooks in the boss sprite ROM (task 13.4 part D2, `--boss-sprites`, `-D SOUND_EVENTS -D SOUND_JINGLES`)
The hooks are `SOUND_EVENT(AEV_*)` calls at the source sites: `item_apply` (Item collection, extra life, Ability acquisition, and the Item's jingle from `item_jingle` through `sound_jingle`, `item_sound` in `item.c`), `boss_defeat` (`boss.c`) and `blocked_sound` (`item.c`, `-D GATES`). Each call only writes request bytes (`sound_event`, fixed bank); the NMI carries them out. Without `-D SOUND_EVENTS` the macro is `((void)0)`: every other ROM keeps its pin (`test_boss_sprites_build.py`).
| Item | Figure | Measured by |
|---|---|---|
| Worst tick, sound code plus `famistudio_update`, with the five events in rotation on stream 0 | Theme 3,476 (3,438 for the update alone), jingles intro 1,412, item 2,055, ability 1,749. DR9 limit 3,700: **224 under** | `test_the_tick_with_these_effects_and_the_jingles_is_under_the_dr9_limit` (`test_harness/tests/test_sound_items.py`, scene dr9 of `sound_events.lua`) |
| Fixed bank `$E000` (AUDIO segment) | 2,216 to 2,586 bytes (+370); STARTUP + LOWCODE + AUDIO 7,595 of 8,186 (**591 free**) | `build/.../boss_sprites-bosssprites.map` |
| Code banks | bank 0 3,287 to 3,362 (+75, the hooks of `weapon.s`, `physics.s`, `grapple.s`), bank 4 7,728 to 7,787 (+59), bank 6 5,520 to 5,626 (+106); fixed `GDFIX + CODE + RODATA + TESTCODE + TESTRODATA` 8,122 to 8,134 of 8,192 | same |
| RAM | BSS 795 to 815 (+20), TESTBSS 307 to 310 (+3); DATA + BSS + TESTBSS 1,106 to 1,129 of 1,152 (**23 free**); zero page unchanged (215) | same |
| Music bank 5 | 210 to 408 bytes (4 tracks, 5 effects) | same |
| ROM pin | `f696ebf8` to `ea6ef74a` | `test_boss_sprites_build.py` |
| `-D GATES` in this ROM | does not fit: the fixed bank overflows by 430 bytes and RAM by 18 bytes (cause not analysed: the gate code of collide.s, physics.s and stream.s), so the locked Door sound is checked by compiling `item.c` with both macros (`test_sound_items_build.py`) | trial link, not kept |

## Game_Hooks (task 13.6 part D)
Measured in Mesen 2.1.1 with `hook_demo --hooks` (the `--hud --boss-probe` base, nine events registered; `test_harness/tests/test_hooks.py`, `test_hook_overrun.py`). Only a `-D HOOKS` ROM has any of these costs; every other ROM compiles the call sites to nothing and is unchanged.

| What | Cost | Limit | Test / source |
|---|---|---|---|
| One unregistered `HOOK_FIRE` site, C (`lda hook_mask`, `ldx #0`, `and #bit`, taken `beq`) | 11 cycles, 9 bytes | 29,780 (frame) | part C1 report, read from `obj/tour.s` |
| One unregistered site in assembly (`HOOK_ASM`, event bit test only) | 9 cycles, 7 bytes | same | part C1 report |
| A registered `frame_update` site, whole cost (argument pushes, `call_bank`, the `hook_call` switch and `hook_frame_update`) | 527 cycles a frame (10,928 vs 10,401 mean main-loop cycles over 387 frames; the hook function alone 187 mean, 372 max) | same | part C1 report |
| `hook_frame_update` entry to return, worst of 137 calls | 372 cycles | same | `test_hook_overrun.py::test_the_normal_demo_build_does_not_overrun` |
| `hook_slow_frame` (the overrun test hook, a counted loop) entry to return, worst | 192,732 cycles, an NMI or more inside it; 19 lag frames in 150 | 29,780: reported by function name by `harness.hook_overrun.hook_overruns` (R8.9) | `test_hook_overrun.py::test_an_overrunning_frame_update_hook_is_reported_by_its_function_name` |
| Transition first and last frame with a real hook call | measured in the game ROM in task 14.1: see "Game ROM (task 14.1)" below (a `room_exit` and a `room_enter` call add 770 cycles to the frame that makes the call) | same | `test_game_rom.py::test_the_transition_scroll_frames_with_room_hooks_never_lag` |

## Environments (task 13A.10, the `key_world` project with `--flow`, `-D ENV`)
| Item | Figure | Measured by |
|---|---|---|
| `env_frame` (code bank 7, once a PLAY frame from `flow_frame`), entry to the next `wait_frame` (an upper bound: it includes the banked call and the rest of `flow_frame`), calls with an NMI or the split IRQ inside left out | a quiet frame about 640 cycles; a drain loss 767; a palette set queued (27 bytes and 3 entry heads straight into `ppu_buf`) 3,356, the worst. Limit of the test 4,000 | `test_environment.py::test_env_frame_stays_inside_its_cycle_row` |
| The same palette write through three `ppu_queue` calls (the first version) | about 8,300 cycles more (3,460 for each 12 byte entry): not used | same test, before the change |
| PPU buffer | 36 bytes (3 entries) on the frame the set changes; nothing is queued when fewer than 36 bytes are free, and the next frame tries again | `env.c` `write_set` |
| Code bank 7 | 1,992 bytes in `checkpoint_world --flow`, 2,613 in `key_world --flow` (+621, `env.c`) of 8,192; code bank 6 (`flow.c`: the call) 8,171 to 8,186 (+15, **6 free**) | `build/.../key_world-flow.map` |
| RAM | 10 bytes of zero page (`env_t`, `env_loads`, `env_pal` and the copy loop); BSS and TESTBSS unchanged (1,148 of 1,152) | `test_key_items.py::test_the_key_world_rom_is_reproducible_pinned_and_fits` |
## Game ROM (task 14.1, `nesbuild build <project> --game`)
Measured in Mesen 2.1.1 (NTSC) by `test_harness/tests/test_game_rom.py` (the projects game_hooks and game_env; Lua `test_harness/lua/game_hooks.lua`, `game_env.lua`). The ROM has the HUD, the OAM builder, the Sound_Engine and the Boss code, so its transition frames cost more than the figures of task 9.4 (a probe ROM with none of them). "Main loop frame" is `frame_begin` to `frame_end`, an NMI that lands inside it (a lagging frame) included; the loop has 23,980 cycles by the table of the tour above, and a frame that ends before the next NMI is not a lag frame.
| What | Cycles | Notes |
|---|---|---|
| Transition_Scroll start to hub, first frame (exit hook, `transition_begin`, first step), main loop frame | 21,984 with `room_exit` registered; 21,214 with it unregistered | +770 for the hook (`hook_call` 570 worst, with the hook function 423 inside it; the rest is the banked call) |
| Transition_Scroll hub to start, first frame | 22,573 with the hook; 21,803 without | +770 |
| Scroll frames (a column queued), worst of 124 | 14,235 | not changed by the hooks |
| Last frame (arrival) into Room start (no Boss), main loop frame | 22,783 with `room_enter` registered on that frame (as measured in part D); 22,016 without. Since the hook moved to the next pass, the arrival frame is the 22,016 and the next pass carries the 767 | +767 |
| Last frame into Room hub (the Boss Room: `boss_room_load`, title card, Boss music), main loop frame | 27,352, no lag; over the 23,980 main-loop line (carried to task 15 with the entry wave move) | The Boss Room arrival costs about 5,300 cycles more than a Room without a Boss. With the `room_enter` call on this frame it was 29,376 and lagged, so the game ROM fires `room_enter` at the start of the next main-loop pass, before any game logic (`rules.c` `tf_enter`, `game.c`); the other ROMs keep the call on the arrival frame |
| `transition_frame` call (bank 2 function, entry to return, the banked call's return half outside), first call / last call | 19,332 and 19,874 / 22,229 (Boss Room) and 17,948; without the room hooks 18,562 and 19,104 / 21,462 and 17,181 | the same +770 and +767 |
| `env_frame` (code bank 7, `game_play` calls it once at the end of a gameplay frame), entry to return | quiet frame 413 mean, 485 worst; a drain loss 676 | `test_env_frame_cycles_in_the_game_rom_stay_inside_the_row_of_the_cpu_budget`; limits 540 and 750. The 11 bytes of `env.c` state are ordinary RAM in this ROM (no zero page left), and a frame that writes a dark palette set is not in the route (the key_world row above has it: 3,356) |
| `enemy_defeated` of an Enemy and of the Boss (combat.s, bank 0) | `hook_call` 570 worst with the hook function 434 inside | once at the killing hit |

### Second sound stream in the game ROM (task 15 part B5, `-D SOUND_JINGLES`)
Measured in Mesen 2.1.1 (NTSC) on the Reference_Game's game ROM (`--game`) with `test_harness/measure_slice_walk.py` (walks of 900 frames), `test_harness/lag_dust_scroll.py --weapons rapid` (300 frames) and the `game_hooks` route of `test_game_rom.py`. "Before" is the same project with the Engine of part B2.
| What | Cycles | Notes |
|---|---|---|
| `sound_nmi` with nothing to do (the common NMI) | 7 + `rts`, as before | `snd_any` (1 byte) is set by every request and recomputed at the end of `sound_nmi`; a jingle or a request costs the full path |
| Worst NMI with music, slice walks (street, stream, desert, mine_tunnel, well, Boss fight) | 6,537 to 6,543 (6,527 to 6,534 before; 6,533 in part A) | +10 at most: the stream 1 and jingle checks run only when `snd_any` is set |
| `sound_frame` (code bank 6, once a pass of play from `flow_frame`, only when audio.yaml has `low_health`) | 509 worst (a Health change below the threshold: two 8 x 8 multiplies and the stream 1 request), 42 mean, about 32 when Health and maximum Health are unchanged | `test_game_jingles.py` low run; a project without `low_health` has no call |
| Worst frame of the walks | street 28,802 (28,760 before), stream 27,672 (27,634), well 27,573 (27,532), desert 23,883, mine_tunnel 25,891, Boss fight 24,453; no lag frame | +about 40: the cached `sound_frame` call |
| Worst frame with rapid_fire (scrolling, shots live) | street 28,897 (28,845 before), stream 28,513 (28,482 before; 28,441 in part A); no pass over 29,780 | 883 cycles left in the worst |
| Boss Room arrival of `game_hooks` (no `low_health`) | 27,463 (27,464 before) | the first version, without `snd_any` and with the call in every project, ran 28,759: the NMI landed inside the frame |

## Tile_Animation tick (task 13A.13 part B)
`anim_tick` (`rload.c`, fixed bank, 46 bytes, once per main-loop pass before `wait_frame`: `tour_run` (the tour, arena, `--hud`, `--sprites` and later ROMs), the `--playtest` main loop and `flow_demo` of the `--flow` ROMs; gameplay, Transition_Scroll and Fade_Transition passes alike). **Counted from the machine code of the tour ROM** (`build/tour-tour/tour-tour.lbl`, `anim_tick` at $C6C9) in part B, then **measured in part C2** in the `anim_demo` ROM (`--anim-tiles`, 933 frames, Harbor and Forge animated): 613 passes at 37 cycles, 75 steps at 69 and 41 paused passes at 19, every call exactly the counted figure (a Lua hook from the entry of `anim_tick` to the instruction after the `jsr`, plus the 6 cycles of the `jsr`; no call had a page crossing or an interrupt inside). The whole frame with the Player standing (no transition, `frame_begin` to `frame_end`): 12,458 cycles on a pass without a step (278 of 304 frames) and 12,490 on a step frame (12,490 on 15 of 18, 12,635 on 3), which is the 32 cycles more of the counted 69 - 37; no frame lags after the boot (`test_tile_animation.py::test_no_frame_lags_and_the_tick_costs_the_counted_cycles`). Each figure includes the 6 cycles of the `jsr` and the 6 of the `rts`; +1 for each table read that crosses a page.
| Path | Cycles |
|---|---|
| Paused (`ph_paused` set) | 19 |
| Timer not yet at 0 (most passes; also an Area without animation on 255 of 256 passes) | 37 |
| The frame steps (every `frame_time` passes; an Area without animation every 256 passes, rewriting the same R1) | 69, with or without the wrap to frame 0 |
| `set_area_banks` (once per Room load) | +8 in the ROMs with the tick (a second `asl a`, no `clc`, the reload of `anim_timer` from `frame_time`: 4 + 4); +0 in the others (the `asl a` replaces the `clc`) |
| RAM | 1 byte (`anim_timer`, BSS of `rload.c`); the frame index is not stored, it is (`area_r1` - R0 - 2) / 2 |
## Task 15 tracked rows
Measured on the Reference_Game's game ROM (`--game`; details: `docs/maintainer-notes/task-15/15-measurements.md`, decisions: `docs/spec-proposals/group-15.md` heading D). Design 3.4 is not edited; these figures are the tracked ones.
| Row | Planning | Measured worst | Fits the frame |
|---|---|---|---|
| Camera and Doorway/Door triggers | 700 | 2,100 (Camera 1,000 without the build, triggers 1,350) | yes |
| Input, one corrupted read | 460 | 609 (610 tracked; 1,231 if the controller never settles) | yes |
| NMI with music | 5,800 | 6,543 | yes |
| HUD pass, weapon change | 800 | 693 after 15.B3 (835 before); Boss bar 1,249 and icon grant 1,239 are one-frame costs | yes |
| Worst whole frame with combat (rapid_fire, 3 shots) | 29,780 | 28,897 | yes, no lag |
| Open gate column and row | 150 | 4,054 and 3,257 after 15.B1 (10,754 and 13,916 before) | yes |
| Door arrival, worst pass | 29,780 | 24,543 after 15.B1 | yes |
| `item_frame`, `gate_update`, `env_frame` | 150, 150, 4,000 | about 550 an entry, 464 to 950, 3,553 | yes |
## The mage game budgets (task 28.10)
Measured on the `--game` ROM of the budget fixture Game_Project `mage_budget` (Mana with 8 spells and the `mana_bar`, levitate, a dark Room, 4 Studies with Desks, a Horizontal and a Vertical scrolling Room, each with a Patrol and a Sine_Flyer, shots on screen). Runs of 7,400 loaded frames a Room kind; every input is a function of the frame count. Details: `docs/maintainer-notes/task-28/28.10-plan.md`. These limits replace the starting values of D18 (`docs/spec-proposals/mage-game-engine-features.md`); the mage game (task 29.5) is optimized against them.
| Item | Limit | Measured worst | Task | Measured by |
|---|---|---|---|---|
| Lag frames in the worst-case runs | 0 (the first frame of a boot excepted) | 0 | 28.10 | `test_mage_budget.py::test_the_worst_case_walks_have_no_lag_frame_and_stay_in_the_budgets` (field, climb, cellar), `test_the_desk_menu_save_and_teleport_run_has_no_lag_frame_and_stays_in_the_budgets` |
| Spare cycles on the worst frame (29,780 less the worst frame) | at least 1,500 | 3,930 (Vertical), 6,404 (Horizontal), 10,392 (dark Room), 4,589 (Desk menu, SAVE, TELEPORT) | 28.10 | same |
| Worst NMI | at most 6,600 | 5,349 | 28.10 | same |
| Generic PPU entries at an NMI while a column or row scrolls | at most 40 units | 16 | 28.10 | same, `test_the_scrolling_walks_queue_generic_entries_while_the_stream_is_pending` |
| Generic PPU entries at any NMI (a Desk menu redraw, no scroll beside it) | at most 80 units (the flush limit) | 45 | 28.10 | `test_the_desk_menu_save_and_teleport_run...` |
| The whole `mana_bar` redraw in `hud_update` | no lag on the frame it lands on; the 800 cycle HUD row is a planning figure | 870 to 912 cycles; the smallest spare of the frames it lands on is 8,320 | 28.10 | `test_the_routes_cast_change_mana_and_redraw_the_whole_mana_bar` |
| `physics_step` while levitating | no limit of its own | 1,797 worst while hovering (2,934 worst without) | 28.10 | the same runs (table in the plan) |
Other `hud_update` calls reach 923 (Horizontal) and 946 (Vertical) cycles. They are not the whole bar and land on frames with at least 9,880 spare, so the spare budget covers them and no row of their own is set.
