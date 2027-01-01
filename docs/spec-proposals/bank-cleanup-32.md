# Bank clean-up of the `--game` ROM (task 32)
Status: APPROVED by the user (2027-01), the decisions B1 to B8 as written; no spec text changes (the bank layout is design 3.1 and `build_tool/nesbuild/rom.py`, not a requirement). Nothing in `.kiro/specs` has been edited.
The user's order: clean up the banks before more Mage content and before the dais doors (task 33). The user's rule: **no switches** for new features; a feature the config calls for is in the ROM.
## What the reads showed (Mage `--game` map, `build/mage-game/mage-game.map`)
| Bank | Used of 8,192 | What lives there |
|---|---|---|
| 0 | 7,989 | `physics`, `combat`, `proj`, `weapon` |
| 1 ($A000) | 673 | flow and menu rows (data) |
| 2 | 7,919 | `transition`, `fade`, `world`, `rules`, `flow_screen` |
| 3 ($A000) | 1 | empty |
| 4 | 6,558 | `enemy_a`, `boss`, `enemy` |
| 5 ($A000) | 1,575 | audio data |
| 6 | 8,017 | `item`, `flow`, `item_a`, `boss_a`, `ladder_a`, part of `stream` |
| 7 | 7,721 | `popup`, `save`, `hazard_a`, `popup_a`, `flow_menu`, part of `game`, `splash_a`, `boss_a`, message text |
| 8 | 8,020 | `hud_a`, `game`, `flow_title`, part of `stream`, `weak_a`, `explode_a` |
| 9 | 7,970 | `oam_build`, `spawn`, `grapple`, `arena_draw_a` |
| 10 ($A000) | 5,418 | game data: the Room blobs and tables |
| 11 | 3,975 | `eproj`, `hud_fill_a`, `platform_a`, `freeze_a`, part of `enemy_a` and `enemy` |
| 12, 13 ($A000) | 0 | empty (defined in the link config) |
| fixed $C000 to $FFFF | about 14 KB | `stream` (4.2 KB), `split`, `frame`, `mmc3`, `crt0`, `collide`, the audio engine, the fixed tables, and code moved there because bank 0 was full (`*_FIXED_EXTRA` in `rom.py`) |
Banks 0, 2, 6, 8 and 9 are at 96 to 98 percent (the test limit is 98 percent). Several modules are split over banks (`game`, `stream`, `boss_a`, `enemy_a`, `combat`). The game loop makes about 12 to 15 banked calls a frame (about 136 cycles each through `call_bank`, cpu-budget.md), an estimate until 32.1 counts them.
## Decisions (recommended)
- **B1. Scope.** Only the `--game` ROM is laid out again. The plain, tour, playtest, probe and demo ROMs keep their bytes.
- **B2. Fill target.** At most 90 percent per code bank after the clean-up (the 98 percent test stays as the hard ceiling); at least 700 bytes free in the bank the dais code goes to (task 33).
- **B3. More code banks, same ROM size.** Banks 12 and 13 become `$8000` code banks of the `--game` ROM, as bank 11 did. The ROM stays 128 KB PRG; Room data stays in bank 10 and the free `$A000` banks (3, and 5 beside the audio).
- **B4. Cold code moves first.** Code that runs on a press or an event, not every frame (the popup and Desk, the save, the flow screens and the title, the message code), goes to the new banks.
- **B5. Undo the space workarounds** where the room allows: the code put in the fixed bank by `STUN_FIXED_EXTRA`, `LADDER_FIXED_EXTRA` and `SPLASH_FIXED_EXTRA` goes back to a code bank; one module per bank where possible.
- **B6. Hot pairs only if measured.** Callers and callees are put in one bank only if 32.1 shows more than about 1,000 cycles a frame in `call_bank`.
- **B7. No new switches.** Task 32 adds no `-D` flag. The existing flags (`PLATFORM`, `STUDIES`, `SPLASH`, `STUN`, `WEAK`, and the others) stay as they are in this task; folding them into always-on code is a separate decision for the user once the room exists.
- **B8. Pins.** Every `--game` ROM pin moves in 32.3 and 32.4, on purpose; each is re-pinned one by one with the old prefix in the comment.
