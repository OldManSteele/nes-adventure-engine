# Task 13 technical notes: Presentation
Plain guide: [../../task-guides/task-13/README.md](../../task-guides/task-13/README.md)
Status: tasks 13.1, 13.3 to 13.9 are done (13.2 was removed). Pins: see the note of each sub-task; 13.9 moved none.
## What this task is for
Task 13 adds the HUD, the OAM builder with the Sprite_Budget, the sound events and jingles, the character map and text sets, the nine hooks, the overscan ROM check and the CHR banks of each Area. Task 13.9 runs the group together and records all presentation features in one run.
## The sub-tasks
| Sub-task | Result | Guide |
|---|---|---|
| 13.1 | HUD data and checks, Health bar, Weapon_Meter, flash, icons, message line | [13.1-hud.md](13.1-hud.md) |
| 13.3 | OAM builder, Sprite_Budget, `--sprites` and `--boss-sprites` ROMs | [13.3-sprites.md](13.3-sprites.md) |
| 13.4 | Sound events, priorities, jingles, low-health sound, `--sound` and `--flow-sound` | [13.4-audio.md](13.4-audio.md) |
| 13.5 | `charmap.yaml`, `strings` and `hud_messages`, `--message` ROM | [13.5-text.md](13.5-text.md) |
| 13.6 | `hooks.yaml`, nine events, `--hooks` ROM | [13.6-hooks.md](13.6-hooks.md) |
| 13.7 | Overscan ROM (task 5 ROM already did it), command, checklist | [13.7-overscan-rom.md](13.7-overscan-rom.md) |
| 13.8 | CHR banks of each Area, `area_chr_table`, changed under a black screen | [13.8-chr-banks.md](13.8-chr-banks.md) |
| 13.9 | 715 tests of the group, a 3,600 frame recording on `--boss-sprites` with zero lag (worst frame 18,220 of 29,780), three stale Lua files fixed; 22 of 62 Sprite entries, carried to task 15 | [13.9-group-check.md](13.9-group-check.md) |
## Maintainer notes
- Plans: [13.1](../../maintainer-notes/task-13/13.1-plan.md), [13.3](../../maintainer-notes/task-13/13.3-plan.md), [13.4](../../maintainer-notes/task-13/13.4-plan.md), [13.5](../../maintainer-notes/task-13/13.5-plan.md), [13.6](../../maintainer-notes/task-13/13.6-plan.md), [13.8](../../maintainer-notes/task-13/13.8-plan.md), [13.9](../../maintainer-notes/task-13/13.9-plan.md).
- Decisions: `docs/maintainer-notes/task-13/` (`hud-13-1.md`, `sprites-13-3.md`, `audio-13-4.md`, `text-13-5.md`, `hooks-13-6.md`, `chr-13-8.md`) and `docs/spec-proposals/group-13-9.md`.
## Run the new 13.9 test
```
.venv/bin/python -m pytest -q --timeout=600 test_harness/tests/test_group_presentation.py
```
## What is still open
Each item is carried to the named task.
- Task 15: run the 13.9 recording again with every Sprite category at its Sprite_Budget row (62 of 64) once the real game loop has the HUD, a Boss and music. `test_group_presentation.py` is the model.
- Task 15: the cycle rows carried from 13.1, 13.3 and 13.4 (HUD 807 / 821 / 859 against 800, music tick 6,279 against 5,800, full frame with combat). See the notes of those sub-tasks.
- Task 14.1: the real game loop items carried from 13.x (see tasks.md).
## Long tests for the user's full run
13.9 adds no long test. The full run covers `test_horizontal_room.py`, `test_vertical_room.py`, `test_soak.py` and `test_determinism.py::test_p5`, each run by the user. See [13.9](13.9-group-check.md) for the command (name 13-9).
