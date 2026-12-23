# Grey screen after an Item pickup (task 15 part B6)
Report: "there's an item I loot in the far room that turns the screen grey" (play-testing the slice in Mesen). Every point below is Decided (the user said: no decisions for the user).
## What the headless runs showed
`test_harness/lua/dust_grey.lua` read $3F00 to $3F1F, the PPUMASK shadow (`ppu_mask`), `ph_state` and `env_pal` on every frame for 420 frames after the Player was put next to each Item, with and without the key item (Canteen for the desert, Lantern for the mine Rooms), and took screenshots.
| Item / Room | Result |
|---|---|
| lantern, dynamite (desert), canteen (square), lasso_item (powder) | black message screen for 180 frames, then the Area palette again; same as before. No grey. |
| bowie_upgrade, one_up, heart, health_upgrade, dynamite_box (no message) | palette unchanged. No grey. |
| red_key, mine_entrance, with the Lantern | dimmed set, message, lit set: the intended change. No grey. |
| red_key, mine_entrance, **without** the Lantern | dimmed set before; after the message the **lit** Area palette on $3F00 to $3F0B while $3F10 to $3F1F stayed dimmed, and `env_pal` stayed 1, so the Room stayed lit until the Player left it. A real bug, not grey. |
| dynamite_box, mine_tunnel, without the Lantern | the `dim_mine` set (backdrop black, colours 12, 11, 1 and 16, 12, 1) the whole time; nothing changes at the pickup. This is the "grey": $0C and $0B are dark teal-grey and $10 is light grey. |
PPUMASK was $1E on every frame of every run (no greyscale bit 0, no emphasis bits 5 to 7). The IRQ code of 15.B5 and 15A.1 (`-D POPUP`) writes no $2001 value in these runs and is not linked to this report.
## Decided
1. **Cause.** Two defects. (a) `message.c` ends by writing the Area's lit palettes (`palette_entry(area_table...)`), and nothing told `env.c` that the dimmed set had gone, so a dark Room without the key item kept the lit background after any Ability message (the red key in `mine_entrance`). (b) The dimmed set `dim_mine` of the slice reads as grey.
2. **Fix (a), smallest change.** `engine/src/item.c`, game ROM only (`-D GAME` and `-D ENV`): `ability_message` sets `env_pal = 0` after `message_ability`, so the next `env_frame` of the same pass writes the dimmed set again. Not in `message.c`: its code bank 8 has 3 bytes free. One lit frame can show between the end of the message and the dimmed set (the last frame of the message loop); decided acceptable, because the message ends on a black-to-picture change anyway.
3. **Fix (b).** `games/dust_and_iron/config/areas.yaml` `dim_mine`: backgrounds `[18, 2, 1]`, `[2, 1, 15]`, `[18, 2, 15]`; sprites 1 to 3 `[18, 2, 1]`; the backdrop stays 15 (black); the Player's sprite palette is unchanged. NES colours 18, 2 and 1 are medium blue, dark blue and navy: dark, no colour on the grey ramp.
4. **Pins.** Only the `--game` ROM of every project changes (no pin on it). Every other ROM keeps its bytes because the new code is under `-D GAME`.
5. **Regression test.** `test_harness/tests/test_dust_grey_game.py`: the palette 60 frames after the pickup equals the palette before it for all 14 Item cases (the intended dimmed-to-lit change when the Lantern is held), no all-grey background, no greyscale or emphasis bit, and the blue tint of `dim_mine`. The red key case without the Lantern fails without the fix.
6. **A stale list.** `test_game_screens.py::test_every_project_that_builds_a_game_rom_is_checked` failed before this part because `games/popup_world` (task 15A.1) builds a game ROM and was not in `GAME_PROJECTS`. Added it; the file passes (33 tests).
7. **Open items.** None.
