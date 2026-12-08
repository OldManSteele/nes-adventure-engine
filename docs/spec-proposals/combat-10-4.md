# Task 10.4 decisions (2026-12-08, approved by the user: "start", implement recommendations)
1. At most 255 Enemy_Placements per Room (placement index 0xFF is for Minions, design 5.6); R29.27's 256 is read as 255 (Config_Error naming the Room above 255; spec text of R29.27 to be amended by the user's next spec pass, tracked here).
2. Placement entry: definition index u8, x u16, y u16 (5 bytes), sorted by x (horizontal Rooms) or y (vertical). No facing byte.
3. The scan window (`sp_lo`, `sp_hi`) takes 2 bytes of the reserve; the Spawn_Queue row is 14 bytes plus armed bytes sized by the Build_Tool from the largest Room. The plan reserve is now 205, exactly the target (0 to spare); limits.py has a "Spawn scan window" row of 2 and the two golden Limit_Reports were updated.
4. Arrival does not bypass Max_Spawns_Per_Frame: Enemies appear one per frame, nearest first (distance 0 inside the view, else the larger axis, ties by placement index).
5. A queued placement stays disarmed until it spawns; leaving the Despawn_Margin drops and re-arms it (R29.19).
6. A per-Enemy sprite count (enemy_param_table byte 7) and a stub Enemies budget of 8 (`ENEMY_SPRITE_BUDGET_STUB`) until task 13.3.
7. Enemy_Random: 16-bit xorshift (7, 9, 8), reseed per R27.9 on room load; Random_Seed stub 1 until 10.7.
8. Spawn code in code bank 2 for the combat build (bank 4 was full).
9. Open items moved to tasks: 10.5 (Transition_Scroll loads), 10.7 (main loop calls, seed, bank re-check), 10.8 (spawn scan cycles), 13.3 (flicker counter, real budget).
