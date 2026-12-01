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
