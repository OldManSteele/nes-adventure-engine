# Task 11.1 decisions (2026-12-09, all questions of the plan taken as recommended)
1. All questions of section 6 of `docs/maintainer-notes/task-11/11.1-plan.md` are decided as the plan recommends.
2. The title card is per Boss. Each Boss has 4 bytes of "card seen" bits, one bit per Defeated_Flag index, with a cap of 32 Bosses. `boss_seen` is the card-active byte only.
3. There are 4 audio hook bytes (`boss_mu_req`, `boss_mu_seq`, `boss_mu_song`, `boss_victory_seq`). Task 13.4 fills them.
4. Until task 11.2 the Boss has a stand-in hitbox of 32 by 32 pixels.
5. The flag bit `BF_SWUNG` is 0x02.
6. Text, music and sound indexes follow the rules of `bosses.py`; 0xFF means none.
7. A new project `boss_world` tests Bosses through transitions.
8. The project `hud_boss` is a plain copy of the HUD project with a Boss bar.
9. Open items moved to tasks: 11.2 (hitbox, Hit_Reaction), 11.3 (Flag_Bitfield, reward Item), 12.4 (Area music after death), 13.4 (audio hooks), 13.5 (title card text), 17.5 (Segmented bar value and maximum).
## PROPOSED edit to `.kiro/specs/nes-adventure-engine/ram-budget.md` (approved by the user, applied)
Check of the baseline: line 46 says "1073 of 1280 bytes allocated, leaving 207". The `limits.py` plan total is 1576 with reserve 278 (`test_limit_report.py` line 46). The two count different things (general RAM only against zero page and general RAM with the stack page rule), so the line 46 figures are changed only by the 8 bytes that task 11.1 adds to general RAM. Of the 10 bytes, 2 are zero page or counted in the plan total only, as limits.py rows list them; please confirm if you want a different split.
1. Add this row to the RAM table:
`| RAM | Boss bar and card bit 2, audio hook bytes 4, per-Boss card seen bits 4 (task 11.1, taken from the reserve) | 10 |`
2. At the General RAM line (line 46) change "1073 of 1280 bytes allocated, leaving 207" to "1081 of 1280 bytes allocated, leaving 199" (allocated plus 8, reserve minus 8).
Status: approved by the user and applied to `ram-budget.md`.
