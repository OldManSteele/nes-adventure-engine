# Task 12 technical notes: Title, lives and Checkpoints
Plain guide: [../../task-guides/task-12/README.md](../../task-guides/task-12/README.md)
Status: tasks 12.2, 12.4 and 12.5 are done (12.1 and 12.3 were removed with the game saves). Pins: no existing ROM changed in 12.4 (16 ROM hashes before and after, see [12.4-flow.md](12.4-flow.md)); `checkpoint_world-flow` builds to cf08b33d (no pin test).
## What this task is for
Task 12 adds the title screen, the lives and the Checkpoints. Task 12.2 adds the Checkpoint placement, its Room blob section and Config_Errors, and the Engine rule that a Room with a Checkpoint sets the Respawn_Location. Task 12.4 adds the title screen, the Story_Scroll, the Ready_Screen, the lives, the death sequence, Game Over and Continue.
## The sub-tasks
| Sub-task | Result | Guide |
|---|---|---|
| 12.2 | Checkpoint section in the Room blob, R44.31 Config_Errors, `checkpoint_load`, respawn tests | [12.2-checkpoints.md](12.2-checkpoints.md) |
| 12.4 | Part A: flow module, Ready_Screen, Game Over and Continue, `--flow` option, config constants and texts. Part B: title, Story_Scroll (`flow_title.c`, story lines in data bank 1), the free-running `--flow` ROM, `START_ROOM`, `START_X`, `START_Y`, the `>` glyph | [12.4-flow.md](12.4-flow.md) |
| 12.5 | 61 tests of 12.2 and 12.4 run together, requirements read against the tests, carried items checked; no bug, no engine change | [12.5-group-check.md](12.5-group-check.md) |
## Maintainer notes
- Plans: [12.2](../../maintainer-notes/task-12/12.2-plan.md), [12.4](../../maintainer-notes/task-12/12.4-plan.md), [12.5](../../maintainer-notes/task-12/12.5-plan.md).
- Decisions: `docs/spec-proposals/checkpoints-12-2.md`, `docs/spec-proposals/flow-12-4.md`.
## Run all task 12 tests
```
.venv/bin/python -m pytest -q --timeout=300 build_tool/tests/test_checkpoints.py test_harness/tests/test_checkpoint.py build_tool/tests/test_flow_build.py test_harness/tests/test_flow.py
```
## What is still open
Each item is carried to the named task.
- 13.4: play the flow's music requests (`MU_TITLE`, `MU_READY`, `MU_OVER`, `MU_DEATH`) in a ROM with the Sound_Engine (the `--flow` ROM only requests them).
- The part B items of 12.4 (title, Story_Scroll, idle time, the ROM that boots to the title, START from the title, the music not restarted, a New Game from the title, the Starting_State place, the `>` glyph, bank space) are covered: see [12.4-flow.md](12.4-flow.md).
## Long tests for the user's full run
See the notes of 12.2 and [12.4](12.4-flow.md): the full run covers `test_checkpoint.py`, `test_flow.py`, `test_flow_build.py`, `test_fade.py`, `test_item.py`, `test_rules.py`, the transition and tour tests and the build pin tests.
