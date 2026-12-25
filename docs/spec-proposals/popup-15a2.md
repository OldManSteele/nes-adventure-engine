# Ability message popup (task 15A.2): decisions
Every point below is decided in the task. No requirement, design, design/*.md or milestones.md text was edited. Point 1 follows the amendment in `docs/spec-proposals/popup-border-15a.md`.
## Decided
1. **Border Tiles.** The border uses Tiles 120 to 125. Tiles 126 and 127 are the HUD stripes (spec amended, see the amendment in `popup-border-15a.md`).
2. **Link and options.** The game ROM links the popup from content (`popup_in_use`). `-D POPUP` is no longer a game option. `-D POPUP_PROBE` keeps the SELECT control for the probe.
3. **RAM.** Option B, overlays: the draw and hold variables lie on `stream_buf`, the close variables on the `show()` variables of `message.c`. Option A (soft stack 128 to 80) is rejected: `dust_and_iron` peaks at 75 with a required margin of 17, the smallest passing stack is 92 and frees 36, not 48. `dust_and_iron` has 1 byte of RAM free afterwards.
4. **Frozen time.** A fixed total of 184 frames. R39.4 states no duration; the old tests allowed 204 and 210.
5. **Idle NMI cost.** `split_nmi` POPUP version with `POP_CLOSE = 2`: 142 cycles idle, equal to a ROM without the popup.
6. **Bank 7 size bounds.** The bounds in `test_popup_build.py` are re-baselined to 3,500 and 1,700 because `popup_ability` is new code. This is a size bound, not a behaviour test.
7. **Stack depth.** `ability_message` in `item.c` calls `popup_ability` directly: 43 of the 64 bytes of the hardware stack.
8. **Boss title cards.** Held to 26 Tiles in any ROM that links the popup. Task 15A.3 draws them.
9. **Right edge.** The 33rd box cell and the 9th Attribute_Table byte past the right edge are not restored: no pixel shows them.
