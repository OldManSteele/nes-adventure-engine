# CPU budget (measured)

Figures from the emulator harness (Mesen 2.1.1, NTSC). One frame is 29780 CPU cycles, vblank 2273 cycles.
A test fails if a new figure breaches its limit. Each row names the test that measured it.

| Item | Cycles | Limit | Task | Measured by |
|---|---|---|---|---|
| NMI work including the Scroll_Split (no PPU buffer data) | 763 max | 2273 (vblank) | 2.3 | `test_scroll_split.py::test_3600_frames_hud_scroll_zero_and_playfield_equals_camera` |
| `split_nmi` alone (Camera latch, HUD scroll, CHR, IRQ setup) | 115 max | part of the vblank limit | 2.3 | same |
| IRQ handler, from its first instruction to the `rti` | 140 max | one scanline pair, see below | 2.3 | same |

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
