# Task 11.3 decisions (all questions of the plan taken as recommended)
1. Q1: `collected_flags[32]` is a separate array with `cflag_get/set/clear_all`. `flag_get/flag_set` keep serving the Defeated_Flags.
2. Q2: the Boss section is 12 bytes: the first 6 keep their meaning, then reward Item, reward Collected_Flag, Reward_Position x and y (0xFFFF for none).
3. Q3: the arena `pickup.c` is untouched behind `-D ARENA`. It is retired in task 14.2.
4. Q4: Items draw in OAM entries 48 to 55 (the pool of 6 uses 48 to 53).
5. Q5: `games/boss_probe` is extended; no `item_probe`.
6. Q6: `player_health_max` and `lives` bytes are in the item module. The real Player takes them over in task 12.4.
7. Q7: Ability seam with 11.4: `item_apply` calls `ability_grant(id)` and the Collected_Flag is set. The Message_Screen, jingle, HUD icon and Ability_Gate belong to 11.4.
Decisions taken by the workers:
8. `item_apply` does not check `requires_ability`. The Drop roll does (R42.21). A Placed_Item or reward is created even if the Ability is held (R43.11).
9. An Item draws only the first Sprite of frame 0 of its Sprite_Definition.
10. Several Items can be collected in one frame.
11. `item_new_game` must run before the first frame, because boot RAM reads as live Items.
12. `lives` starts at 3 (`START_LIVES`; `starting_state.yaml` has no lives yet).
13. The defeat position is remembered for the last defeat Room only. Otherwise the Boss position from the blob is used.
14. A second defeat with an uncollected reward moves the reward.
Measured: `item_frame` takes 1,714 cycles with 2 live entries (plan: 150 per entry). Carried to task 15 (a bullet there is for the orchestrator to add to `tasks.md`).
## Edit to `.kiro/specs/nes-adventure-engine/ram-budget.md` (approved by the user, applied)
What the Limit_Report counts: `limits.py` line 61 has the fixed row `("Drops and Items", 44, "ram-budget.md, R6.12")` in `ENGINE_RAM`, and the RAM total (1576 with reserve 278 in `test_limit_report.py` line 46) is the sum of these rows. The golden reports `limit_report_template.txt` (line 52, total 1547) and `limit_report_valid_game.txt` (line 50, total 1572) show the row as 44. Nothing counts the real use.
Real use (read from `item.c`, `item_a.s`, corrected when applied): the pool is 10 arrays of 6 plus `item_seq` = 61 bytes, pending records 4 x 7 = 28, 7 bytes (`item_retry`, `item_room`, `item_defroom`, `item_defx` 2, `item_defy` 2), `item_a.s` scratch 10, and `player_health_max` and `lives` 2 (the HUD ROM also has `ph_max_health`; task 12.4 merges them). That is 108 bytes of general RAM. The module also uses 4 zero-page bytes (`ia_c` 2, `ia_t`, `ia_i`), counted in the Engine hot variables row (110 to 114).
1. In the RAM table (line 38) replace the row with:
Applied: the row reads `Drops and Items (108 since task 11.3, taken from the reserve with the user's approval; 44 before)` with the parts above, 108.
2. The allocated line now reads 1170 of 1280 bytes, leaving 110 (64 more than before); the zero page rows are 114 hot variables and 114 free, and `zeropage_max` is 140.
3. `limits.py` row 44 to 108 and hot variables 110 to 114. `test_limit_report.py` now expects 1644 and 210. The golden reports are regenerated: totals 1615 (template, reserve 239) and 1640 (fixture game, reserve 214). The reserve stays above 205, so no R9.26 warning.
Status: applied. These figures are those at the end of 11.3. Items state moved from zero page to ordinary RAM at the end of 11.4 (the Items row is 108 bytes of ordinary RAM and 4 zero-page bytes; the `mt_pal_ram` test array has 128 entries under ITEMS; the plan total is 1644 and the reserve 210).
