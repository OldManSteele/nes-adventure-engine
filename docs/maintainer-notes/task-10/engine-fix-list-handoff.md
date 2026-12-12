# Engine fix list handoff: how to continue in a new session
Status: items 1 to 13 are built and their targeted tests pass; nothing is committed yet. Items 8 to 12, the figures and the tests are in `10.8a-plan.md` (task 10.8a in tasks.md); decisions 33 (built) and 34, 35 (waiting for the user) are at the end of `docs/spec-proposals/combat-10-7.md`. The user gives the fix items one at a time while play-testing the arena ROM (`nesbuild build games/arena --arena`). Read this file first, then `.kiro/steering/working-rules.md`, then decisions 31 and 32 at the end of `docs/spec-proposals/combat-10-7.md`.

## How the user works on this list
- The user names one change at a time ("my first decision", "next", "2 things in that room"); each becomes the next item. Do it, run the directly affected tests, rebuild the arena ROM, and give the run command:
  `cd /Users/jeff.steele/nes-adventure-engine && tools/mesen/darwin-arm64/Mesen.app/Contents/MacOS/Mesen --doNotSaveSettings build/arena-arena/arena-arena.nes`
- Check visible changes yourself before reporting: a headless Mesen screenshot (`emu.takeScreenshot()` in a Lua driver, see `build/spear_probe.py`, `build/grapple_probe.py`) and the OAM bytes. Item 1 looked right in tests but was invisible on screen; the tests did not check the tile.
- When the request is ambiguous, ask short numbered questions with a recommended default (item 7 went that way); when a fix needs a test allowance, offer options (item 6: the user chose to carry the lag case to task 10.8).
- The fix list is task 10.8a in tasks.md, with its guide, engineering notes and plan (10.8a-*.md).

## The items (all uncommitted)
| Item | What | Main files |
|---|---|---|
| 1 | Projectiles 2 by 2 px in the arena: the `spark` hitbox 2 by 2 at offset 3, 3; the sprite pattern table is still the stand-in bank 4 (task 13.3 draws from the sprite_table), so the arena draws every projectile with a dot Tile $05 | `make_arena.py` (SPARK_HITBOX_*), `chr.s` (`.ifdef ARENA`), `proj.s` (PROJ_STANDIN_TILE), `test_arena_shots.py` (checks the tile), tasks.md 13.3 bullet |
| 2 | Sine_Flyer flies its own way, turns at both Room ends (and at a solid Metatile with the Solid_Collision_Flag), never follows the Player; starts toward the Player's side | `enemy_a.s` `enemy_sine_h`, `enemy.c`, R25.11 and R(01) archetype line, design 04 Sine_Flyer row, `test_enemy.py` (bounce model), `arena_record.lua` (range segment) |
| 3 | Grounded Enemies stand on one-way platforms: land when the box crosses the platform top, pass going up, a platform supports a Patrol's foot | `enemy_a.s` (SOLIDY kinds, `scolp`, crossing test in `solid_y`), R24.23 (new), `test_enemy.py` (model `support`, platform tests, planks in P13), cycle ceilings and `docs/maintainer-notes/task-10/10.2-tables.md` |
| 4 | Tower zapper on the plank of row 23; spear 24 by 4 at offset 8, -2 (the middle of the Player), drawn with the bar Tile $06 for a Melee_Hitbox of height 4 or less | `make_arena.py` (TOWER placement, SPEAR_HITBOX_*), `chr.s`, `arena_draw_a.s` (`swing_tiles`) |
| 5 | wisp_pair removed from the arena; every pickup shows its weapon's first letter (R B S W D P L F), white on a green box, from the HUD font | `make_arena.py` (WISP_PAIR_LINE), `pickups.py` (8 byte records, `letter_tile`, `letter_chr`), `build.py` (data/pickup_letters.bin), `chr.s` (Tiles $41 to $5A), `pickup.c`, `pickup_a.s`, `test_arena_pickups.py`, `test_arena_build.py`, session test (fourth lag case removed) |
| 6 | Grapple_Points drawn as a white ring (Tile $07) in OAM 48 to 55; the Transition_Scroll carries 8 to 55 | `arena_draw_a.s` `grapple_draw` (early exit without points: 215 cycles, 1,031 in the lasso Room), `tour.c`, `chr.s`, new `test_arena_grapple_draw.py` and `lua/arena_grapple_draw.lua`; decision 31 (sixth lag case: `range` with a live Enemy and an Enemy shot, carried to 10.8, allowed in `test_arena_session.py`) |
| 7 | Grapple to the point: reach 16 px in x from the hitbox centre (GP_REACH_X, vertical still the 64 range); a point must be the top corner of a ledge end (Build_Tool error); the landing is computed (hitbox centred on the point, bottom on its y, half over the drop); `landing_x`/`landing_y` refused | `grapple.s`, `rooms.py` (`grapple_landing`, `_ledge_edge_problem`), `reach.py`, `make_arena.py` (lasso Room: L2 at columns 10 to 12, points (112, 128) and (160, 80), flare at 184, 72), `games/combat_world/maps/grapple.json` (rebuilt; wall col 0 ends at row 7), `test_grapple_points.py` (rewritten), `test_grapple.py`, `test_combat_world_probe.py` (GP), `test_arena_rooms.py`, `test_arena_session.py`, R23.39, R39.14, glossary, design 04, decision 32 |

Also fixed on the way: `test_spawn.py` read the arena's ENEMY_SPRITE_BUDGET_STUB (10) instead of 8; `test_layout.py` failed on a `games/` path in a `pickup.c` comment (both failures came from fix pass H1, before this list). `arena_cycles.lua`: enemy shots cleared before the cellar Door, and the Door is pressed with a fresh UP.

## Pins now (first 8 hex digits)
arena 364b77e4, combat_probe 5fe593da, combat_world 209e36d0 (items 8 to 13). Unchanged: world probe 140272e9, template 08296de4, PLAYTEST f5005ae9, spike f726ceb1, demo 9931acd9, view-only fixture 3adf3414, tour and the random tours. Every pin comment in the test files names the item that changed it.

## Things learned (save the next session time)
- The arena's sprites use CHR bank 4 (the stand-in bank of `chr.s`, PLAYTEST branch), not the Shared_Sprite_Bank: a Tile must exist there. Arena-only Tiles: $05 dot, $06 bar, $07 ring, $41 to $5A letters.
- `test_harness/recordings/arena.txt` is an open-loop replay: re-record it (`.venv/bin/python test_harness/record_arena.py`, about 35 s; `--debug --upto N --out FILE` to see one segment) after any change of Enemy behaviour, weapons, Rooms or cycles. If marks go missing, fix the route in `test_harness/lua/arena_record.lua`, never the test.
- The session test's lag allowance is a user decision (decisions 22, 27, 29, 31); a new lag frame outside it needs the user, not a wider allowance.
- The arena RAM floor is 8 free bytes and bank 6 must stay under 7,366: new arena state goes in locals of `tour_run` (it never returns), not in static variables.
- cc65 emits data words at the start of a function that uses `goto` labels (seen in `explode.c`): the CPU runs them as BRKs, which enter the split IRQ handler and move the scroll. Do not use `goto` in Engine C.
- Code bank 4 is nearly full (about 200 bytes were free before item 2); write new Enemy code in assembler (`enemy_a.s`).
- The Lua step runner of `arena_shots.lua` runs a step's function after its wait and then waits for its condition; copy it exactly.
- Run the emulator tests one file at a time with `timeout 290` and `--timeout=280`; one combined run hung once.
- Scratch probes live in `build/` (not in the repository): `shot_probe.py`, `chr_find.py`, `variant_probe.py`, `tower_probe.py`, `cycles_probe.py`, `spear_probe.py`, `wisp_probe.py`, `pickup_probe.py`, `grapple_probe.py`, `variants/`, and copies of replaced files (`*.before`, `*.bak`).

## Open for the user (raise these, nothing else)
1. Decision 34: the cellar grapple press lag (`grapple_c5`). Recommended: carry to 10.8 with a narrow allowance.
2. Decision 35: the R23.3 and R23.39 text.
3. One commit for items 1 to 13 (decided), after the user's full run. Stage files by name; each git command needs the user's yes.
4. The scratch files in `build/` are deleted after the commit (decided).
