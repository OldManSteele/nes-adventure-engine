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
Every `run_rom` run now measures the main-loop cycles of each frame (from `frame_begin` to the next `frame_end`, interrupts inside it included), the true low-water mark of the hardware stack and the peak of the cc65 software stack, and fails at a lag frame, more than 29,780 cycles in a frame, or less than 17 bytes of margin on either stack (details in `docs/task-guides/task-04/4.2-cycle-and-stack-limits.md`). These figures come from the 1,500-frame random-plan runs of the spike (seed 2):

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
| Banked call through `_call_bank`, wrapper only | 136 (75 to the callee, 61 back) | `_call_bank` 43, `mmc3_set_r6` 15, once | 5 | `docs/task-guides/task-05/measure_call_bank.py` |
| Banked call including the call site | about 156 | 13 to 14 per call site (3 for a direct `jsr`) | 5 | same |

DR5 calls each subsystem once per frame: five to seven banked calls cost 780 to 1,090 cycles (2.6 to 3.7 percent of a frame), taken from the 700 cycles that design 3.4 leaves unassigned and from the 10 percent reserve, which must be re-checked after Milestone 2. The wrapper pushes 3 bytes of hardware stack and the nested `jsr` 2 more, about 7 bytes over the caller's depth.

## Real songs (task 5)

Two songs of a CC0 pack (Mercury and Mars), reduced to the 2A03 channels, played for a full loop in copies of the Engine with the features each needs. Measured by `test_harness/tests/test_audio_real_song.py` (Mesen 2.1.1, NTSC). Cycles of `famistudio_update`:

| Song | Music alone: min / mean / max | Two effects: max | Worst tick | Per-song limit (3,700) |
|---|---|---|---|---|
| Mars, no DPCM | 755 / 1,140 / 3,335 | 3,532 | pattern starts | accepted |
| Mercury, no DPCM | 717 / 1,300 / 4,007 | 4,412 | pattern 5, row 0 (frame 1,729 of the loop) | refused |
| Mars, DPCM (not supported) | 755 / 1,144 / 3,491 | 3,773 | pattern starts | refused as DPCM |
| Mercury, DPCM (not supported) | 720 / 1,339 / 4,386 | 4,794 | pattern starts | refused as DPCM |

The worst ticks are pattern starts, where every channel reads its stream and loads its instrument. The plan of 3,700 cycles (design 3.4, DR9) stays. A song whose worst tick, with the game's effect streams busy, is over 3,700 cycles is refused, naming the song, track, pattern and row (`test_harness/harness/song_limit.py`). The worst whole NMI of the accepted song (Mars) is 5,448 to 5,692 cycles, leaving at least 24,088 of the frame; Mercury's is 7,252 with DPCM (22,528 left). With DPCM playing, the DMC's sample fetches delay the split IRQ's timed writes by up to 5 dots on 1 to 16 of about 370 frames; DPCM is therefore refused (design.md section 11 item 15).
