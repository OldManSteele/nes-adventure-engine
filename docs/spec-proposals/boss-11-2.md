# Task 11.2 decisions (2026-12-10, all questions of the plan taken as recommended)
1. All questions of section 6 of `docs/maintainer-notes/task-11/11.2-plan.md` are decided as the plan recommends.
2. The `boss_table` row is 16 bytes. The offsets are in `engine/include/boss.h`. Phase table entries are 4 bytes.
3. The Boss hitbox comes from the sprite size, with a 16 by 16 fallback. There is no new Boss field.
4. Gravity is 1 byte in 1/256 px/frame^2 and terminal fall speed is 1 byte in 1/16 px/frame. Both come from `physics.yaml`. The Boss schema gets no fields for them.
5. Hit_Reaction follows the frames rule of the Enemy conversion. The default is none. A second hit does not extend it and a killing hit starts none.
6. Boss knockback is 2 px per frame, the Enemy default. It stops at a solid Metatile or at x=0. It does not stop at a Room's right edge unless there is a wall.
7. Building blocks are Shooter only. The block runs through a scratch Enemy entry `ENEMY_COUNT` in `boss_a.s` (code bank 6). `ENEMY_SLOTS` = `ENEMY_COUNT`+1 only under `BOSS`. The edit to `enemy.h` and `enemy.c` is approved because the non-boss ROMs stay byte-identical.
8. New Config_Error: Enemies plus Shooter attack rows at most 32. Approved.
9. Turret, Hopper, Dropper, Sine_Flyer and Patrol are not supported. This is carried as a bullet to task 17.3.
10. A standing Shooter turns the Boss to face the Player.
11. More than 16 Boss definitions (`MAX_BOSS_DEFS`) is a Config_Error.
12. Open items: task 17.3 (the other building blocks); a zero-phase Boss build test cannot be written because the loader needs 1 to 8 phases.
## PROPOSED edit to `.kiro/specs/nes-adventure-engine/ram-budget.md` (approved by the user, applied)
Check of the Limit_Report: `limits.py` sizes the Enemy_Pool row as `Max_Active_Enemies` times the entry size (25), so the scratch entry is not counted. The `boss_reserve` bytes are inside the 64-byte Boss_Slot row. The plan total stays 1576 with reserve 278 and `test_limit_report.py` needs no change. The scratch entry exists only in BOSS builds, and the ram-budget.md plan describes the Reference_Game build, so the edit below is a note and a row, not a change to the plan total. `limits.py` is not edited. If you prefer that the Limit_Report counts it, that is a separate change.
1. Add this row to the RAM table:
`| RAM | Boss scratch Enemy entry (task 11.2): 17 shared plus 8 Archetype_State bytes in the `enemy.c` arrays; BOSS builds only | 25 |`
2. At the General RAM line (line 46) change "1081 of 1280 bytes allocated, leaving 199" to "1106 of 1280 bytes allocated, leaving 174", and add "task 11.2 added 25 general RAM bytes, the scratch Enemy entry of the Boss building blocks, in BOSS builds only; the Boss_Slot reserve use is 17 of 51 bytes".
Status: approved by the user and applied to `ram-budget.md`.
