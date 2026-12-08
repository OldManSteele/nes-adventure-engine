# Task 10.2 decisions (2026-12-07, approved by the user: "implement your recommendations")
1. The damage function reads the Enemy_Pool and `enemy_table` directly; no mirror. The 10.1 stand-in targets are replaced by pool Enemies in the tests.
2. Boss_Slot: 10.2 connects the pool only and reserves target index `MAX_ACTIVE_ENEMIES` and the `TF_BOSS` seam; task 11.1 has the bullet to connect the slot.
3. Spawning lasts 1 frame; dying lasts the Enemy's `dying frames` (the death Animation's length, 16 if none); hits and contact are ignored in both (R31.12).
4. No new Engine RAM or zero page: the pool is the 120-byte row; cc65 temporaries and the software stack are used. The test ROM shares `cp_map` with `mt_pal_ram` (combat build only); `COMBAT_FIXED_CODE_BYTES` was raised by 512 for the probe code.
5. At most 2 live homing projectiles: the attack gate refuses a press that would exceed it (no Ammo spent); Config_Error when one shot pattern holds more than 2 homing projectiles. Written into R23.34.
6. Contact damage in active, stunned and knocked_back only.
7. Test Archetype NONE (index 0) until 10.3; the Archetype index in `enemy_table` is the schema position plus 1.
8. Knockback frames are clamped to 255 by the table builder; Config_Error added to task 16.3.
9. The 608 bytes of combat tables moved to the fixed bank (`FIXTBL`).
10. Cycles: the Enemy_Pool (5 entries) and projectile rows are tracked, not taken from the reserve (design 3.4 note); the full-frame check and the 3-projectile fallback are a task 15 bullet. The cycle ceilings of `test_combat.py` were reset to the new measurements (old and new values in `docs/maintainer-notes/task-10/10.2-tables.md`). Off-screen Enemies are not skipped.
11. Walking Enemies' horizontal velocity goes into Archetype_State in task 10.3 (bullet added).
