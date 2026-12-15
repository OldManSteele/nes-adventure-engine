# Task 11.4 decisions (2026-12-11, all questions of the plan taken as recommended)
1. All questions of section 6 of `docs/maintainer-notes/task-11/11.4-plan.md` are decided as the plan recommends.
2. Q1: `ability_message(id)` and `ability_jingle(id)` are empty stubs called from `item_apply`. Task 13.5 draws the acquisition message and task 13.4 plays the jingle. Bullets are carried to both tasks.
3. Q2: the gate Metatiles use twin Metatile entries with the dynamic bit. The twin is the original, the replacement is Metatile 0 (empty). The picture is re-streamed when a gate changes.
4. Q3: the override list is generic and filled with gates only. The Arena_Hazard part stays with its task.
5. Q4: the gate byte of a Doorway and a Door is the index in the gates section (0 to 3).
6. Q5: the arena `pickup.c` is untouched and keeps its stand-in grant and its pin.
7. Q6: `games/boss_probe` is extended. `games/gate_world` and `games/hud_item` are new projects.
8. Q7: a new game clears the Ability_Mask under `GATES`, not under `ITEMS`, so the ITEMS pins stay.
9. Worker decisions:
   - A Placed_Item guard is named by its Item name. Every Placed_Item of that name in the Room is guarded.
   - The ability message id is the position of the key among the sorted `text.yaml` strings. 0xFF means none.
   - The `message` property of a gate is validated but not stored.
   - The ability effect byte is `weapon_unlock` 0, `extra_jump` 1, custom 0xFF.
   - A Doorway or Door guarded by two gates is a Config_Error.
   - An open gate becomes Metatile 0.
   - An open gate adds about 5,000 cycles to a column build.
   - `cp_proj` in `combat_probe.c` shrinks from 32 to 8 entries under `GATES` (boss_probe) to make room for the 28-byte list.
10. Carried to later tasks:
   - 13.4: `ability_jingle` and the blocked sound.
   - 13.5: `ability_message`.
   - 14.1: `gate_blocked` on `TR_LOCKED`, the `locked_door` message, the per-frame calls.
   - 15: cycle measurements and a vertical-Room gate test.
   - 17.4: Enemies and projectiles read the override list; a per-gate replacement.
## Edit to `.kiro/specs/nes-adventure-engine/ram-budget.md`
Check: the "Room override list" row (line 37, 28 bytes) already exists in `ram-budget.md` and in `limits.py` (line 60, same name and size), so `ov_list` is counted and the Limit_Report needs no change. `tr_gates` is one of the 7 trigger-state bytes in the Room state row (line 26), so it is counted too. The plan total stays and `test_limit_report.py` needs no change.
Edit: none required. Optional, one sentence at the end of line 37: "task 11.4 built it as `ov_list` in `collide.s` under `-D GATES` (entries of 7 bytes: x, y, w, h in Metatiles, replacement index, Ability id, drawn state)". `limits.py` is not edited.
Status: applied (the optional sentence was added to the Room override list row of `ram-budget.md`).
Pins: the ROM pins named in the 11.4 notes are those at the end of 11.4. Items state moved from zero page to ordinary RAM at the end of 11.4 (the Items row is 108 bytes of ordinary RAM and 4 zero-page bytes; the `mt_pal_ram` test array has 128 entries under ITEMS; the plan total is 1644 and the reserve 210).
