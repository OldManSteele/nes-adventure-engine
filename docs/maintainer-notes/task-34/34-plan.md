# Task 34 plan: crumbling floors
Status: plan only, no code changed. Format copied from `docs/maintainer-notes/task-33/33-plan.md`. Decisions C1 to C7 and the spec text of R67: `docs/spec-proposals/crumbling-floors.md`.
## What the reads showed
| Finding | Where |
|---|---|
| Weak walls change a Metatile at run time, in the collision and the Nametable together, through the override path | R63; `engine/src/weak_a.s`; `engine/src/item.c` `gate_fill`; `stream.s` `gate_patch_b` |
| The Room override list: 4 regions a Room, 28 bytes of RAM | R6.33; Limit_Report "Room override list" |
| Dynamic Metatiles (task 19.1) are not built; crumbling uses the override path instead and does not wait for 19.1 | `tasks.md` 19.1 |
| The Mage `--game` ROM is at its RAM floor: 12 bytes free, asserted by the tests | `build_tool/tests/test_mage_build.py` 53 to 57 |
## Plan
1. **34.1** The spec text applied after the user's approval; the RAM source (an overlay or task 28.3) decided with the user; the per-Room limit; the code bank (from task 32); the cycle cost (one test of the Metatile under the feet a frame, the slots only while they run).
2. **34.2** Build_Tool: `metatiles.py` reads `crumble`; the Config_Errors; the crumble table and the per-Room index; `audio_events.py` adds the two events.
3. **34.3** Engine: the start test after `physics_step`, the slot timers, the stage and fall redraw through the override path, the Room entry reset, the streaming rule. No `-D` flag.
4. **34.4** Mage: the crack art (`games/mage_art/make_mage_art.py`), a platform over a pit, the sounds; tests and screenshots; the Mesen command.
5. **34.5** Group check.
## Tests and pins
- **New:** host tests of every Config_Error of R67.6 with the exact text and a passing fixture at each limit; the harness tests of the 34.3 Verify line.
- **Move on purpose:** every `--game` pin once (the code is always linked), the Mage pins again in 34.4 (content).
- **Must hold:** every ROM that is not `--game`.
## Decisions
C1 to C7 of the proposal and the spec text of R67, approved by the user (2027-01). The RAM source is for 34.1.
## Not done here
Any code, any spec edit, any ROM build.
