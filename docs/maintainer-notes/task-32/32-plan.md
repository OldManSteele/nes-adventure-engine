# Task 32 plan: the bank clean-up of the `--game` ROM
Status: plan only, no code changed. Format copied from `docs/maintainer-notes/task-31/31.1-plan.md`. Decisions B1 to B8: `docs/spec-proposals/bank-cleanup-32.md`.
## What the reads showed
| Finding | Where |
|---|---|
| Bank use of the Mage `--game` ROM: 0 7,989; 2 7,919; 4 6,558; 6 8,017; 7 7,721; 8 8,020; 9 7,970; 11 3,975; 12 and 13 empty; data banks 1 673, 3 1, 5 1,575, 10 5,418 | `build/mage-game/mage-game.map` (Modules list) |
| Code banks are the `$8000` banks; `GAME_CODE_BANKS = (8, 9)`, `PLATFORM_CODE_BANK = 11` (loaded for a Platform Enemy or `partial_fill`) | `build_tool/nesbuild/rom.py` 28 to 33, `link_config` 233 to 266 |
| Code put in the fixed bank because bank 0 was full: `STUN_FIXED_EXTRA` 192, `LADDER_FIXED_EXTRA` 104, `SPLASH_FIXED_EXTRA` 228 | `rom.py` 100 to 103 |
| Banked calls of the game loop: physics and combat (bank 0), world and transition (2), Enemies and the Boss (4), Items and gates (6), hazard and environment (7), spawn and the OAM builder (9); `call_bank` costs about 136 cycles (about 70 to 90 in the arena's trimmed version) | `engine/src/game.c` `game_play` 364 to 475; `engine/include/*.h` `wrapped-call` lines; `engine/docs/cpu-budget.md` 168, 403 |
| No bank may be over 98 percent | `build_tool/tests/test_mage_build.py` (the bank test) |
## Plan
1. **32.1 Measure.** A script over the map and `.lbl` (bank, module, size, free) and a Lua hook on `call_bank` (count and cycles per caller and callee per frame) in Room start, the Boss fight and a popup. No ROM byte changes.
2. **32.2 New code banks.** Banks 12 and 13 at `$8000` in the `--game` link config; check that the packer still places the Room data (bank 10 and the free `$A000` banks).
3. **32.3 Cold code.** Move the popup and Desk code, the save code, the flow screens and the title, the message code into banks 12 and 13; fix their `wrapped-call` banks; every code bank at 90 percent or less, 700 bytes free in the bank named for the dais code.
4. **32.4 Workarounds.** Put the stun, ladder and splash code back into a code bank, drop the `*_FIXED_EXTRA` constants that are then zero, join split modules where the room allows.
5. **32.5 Hot pairs.** Only if 32.1 measures more than about 1,000 cycles a frame in `call_bank`, and only with the user's yes.
6. **32.6 Group check.**
## Tests and pins
- **Move on purpose:** the pins of every `--game` ROM (Mage `--game`, `mage_budget`, popup_world, template `--game`, and the other `--game` fixtures that 32.1 lists), in 32.3 and 32.4.
- **Must hold:** every ROM that is not `--game` (plain, tour, playtest, rom, flow, studies, demo).
- **Limits that may change:** the fixed-bank size limits of `test_popup_build.py` and the other build tests, each with a reason in the notes; the 98 percent bank test stays.
- **No-lag checks:** `test_mage_budget.py`, `test_mage_boss_card_popup.py`, `test_popup_probe.py`, `test_message_popup.py`.
## Decisions
B1 to B8 of the proposal, approved by the user (2027-01). Open for the user after 32.1: whether 32.5 is done (B6), and whether the existing `-D` flags are later folded into always-on code (B7).
## Not done here
Any code, any ROM build.
