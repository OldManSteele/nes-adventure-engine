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
| `stream_flush` (NMI writes one column to the PPU) | 701 max | part of the vblank limit | 2.4 | same |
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
| `stream_flush` for a row | 707 max | part of the vblank limit (a column: 701) | same |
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
music bank at `$A000`, run the requests of the main loop, `famistudio_update`, restore R7 and the select value). It runs on every frame, lag frames included, with IRQs masked.
All figures are cycles measured by the harness in `test_harness/tests/test_audio.py` (Mesen 2.1.1, NTSC).

| Item | Cycles | Limit | Measured by |
|---|---|---|---|
| `famistudio_update`, music alone, over the 10-second run | 1095 min, 1213 mean, 2613 max (the max is the tick where all four channels start a note, tick 240 of the loop) | design 3.4 plans 2800 for the update (raised from 2000, DR9): the worst tick of 2613 is **187 under the plan** | `test_the_sound_update_cycles_with_and_without_an_effect` |
| `famistudio_update` with an effect playing | +96 to +272 per effect and tick; 2805 max with two effects (one per stream) at the worst tick, **5 over the plan of 2800** | as above | `timing[...-two-effects]` in `test_audio.py` |
| The whole sound call (`nmi_audio_call` to `nmi_audio_done`: bank save, map, check, requests, update, tick count, restore) | 2754 max, 2946 with two effects. The bank handling and the mailbox cost 141 cycles | part of the NMI total below | same |
| PPU work of the NMI (OAM DMA, flush, registers, `split_nmi`), unchanged by the sound update | 2003 max with a Streaming column and a full generic queue (horizontal Room), 2010 with a row, a second split and a full generic queue (vertical Room) | 2273 (vblank) | `test_the_ppu_work_ends_inside_vblank_before_the_sound_update` |
| The whole NMI (first instruction to the `rti`), worst case: Streaming and a full generic queue, music alone | 4798 (horizontal), 4804 (vertical). Without the sound update: 2065 and 2072 | 5872 (the split IRQ is due that many cycles after the NMI starts) | `test_nmi_with_sound_ends_before_the_split_irq...` |
| The whole NMI with two effects at the worst tick | 4991 (horizontal), 4996 (vertical) | 5872 | same |
| Margin from the end of the NMI to the split IRQ, at the worst frame | 1071 cycles (music alone), 877 cycles (two effects) | at least 400 (the test limit) | same |
| Hardware stack, whole NMI including the sound engine | 20 bytes | 64 (design 3.2) | same |
| Split write window (first write, dots) | 260 to 279 in the Rooms (task 2.3: 259 to 270 in the wait loop; without the sound update the same Room run gives 260 to 276); legal 248 to 284 | the PPU scroll check of task 2.6 passes on every frame | same |

The split IRQ is due on scanline 30, dot 260 of the PPU, 5872 to 5875 cycles after the NMI starts (the NMI starts at the first cycle of vblank). The NMI ends with
IRQs masked, so an NMI that ran past that point would delay the split and the HUD would scroll with the Playfield; the test measures the dot where each NMI ends.
The earlier figure of 1970 cycles for a column plus a full generic queue (task 2.4) was measured before task 2.5 added the second-split set-up to `split_nmi`; the same
case now measures 2003.

Cost to the main loop: the NMI takes about 1350 more cycles per frame than before on an average frame (1213 mean update plus 141 for the bank handling, 4.5 percent of 29,780) and up to 2754 at the worst tick (9.2 percent). Design 3.4 now plans 2,800 cycles for the update (DR9) and leaves 1,600 cycles unassigned. The worst tick of 2,613 is within the plan; the 2,805 with two effects is 5 cycles over it. The sound update is the reason the NMI will become the longest thing in a frame when later tasks add HUD updates and
palette fades to the NMI; the margin to the split IRQ is 877 to 1071 cycles now.
