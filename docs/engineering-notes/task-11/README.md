# Task 11 technical notes: Bosses
Plain guide: [../../task-guides/task-11/README.md](../../task-guides/task-11/README.md)
Status: tasks 11.1 to 11.6 are done. Pins at the end of task 11 (first 8 hex digits): `boss_probe` 748cdf6c, `hud_boss` 33083564, `boss_world` a0dcbb37. `gate_world` (9c19b60c) and `hud_item` (ae6dd92f) have no pin test. Unchanged: combat 2267333b, combat world 4d1ef704, arena 5b5fc78e, viewer 6d33a727. Older pins are in the notes of each sub-task and are stated there as the pins at the end of that sub-task.
## What this task is for
Task 11 adds Bosses. Task 11.1 builds the frame: Boss_Slot, Boss_Vulnerable_Flag, title card, exit sealing, defeat sequence and Boss bar. Task 11.2 adds the Phase_Runner Boss_Archetype, the Boss hitbox and the Hit_Reaction. Task 11.3 adds Items, Enemy Drops, Drop_Eviction, Placed_Items and the Boss reward. Task 11.4 adds the Ability_Mask pickup and the Ability_Gate. Task 11.5 adds property tests for flags, rewards and drops. Task 11.6 checks a whole Boss fight, with items and flags.
## The sub-tasks
| Sub-task | Result | Guide |
|---|---|---|
| 11.1 | Boss_Slot, Boss_Vulnerable_Flag, title card, seal, defeat sequence, Boss bar | [11.1-boss.md](11.1-boss.md) |
| 11.2 | Phase_Runner: phases, building-block attacks, hitbox, Hit_Reaction | [11.2-phase-runner.md](11.2-phase-runner.md) |
| 11.3 | Items, Drops, Drop_Eviction, Placed_Items, reward persistence | [11.3-items.md](11.3-items.md) |
| 11.4 | Ability pickup, Ability_Gate: twin Metatiles, override list, gate state, gate picture | [11.4-abilities.md](11.4-abilities.md) |
| 11.5 | Random-sequence tests of flags, rewards and drops | [11.5-tests.md](11.5-tests.md) |
| 11.6 | Group check: scripted Boss fight, flags after each step | [11.6-group-check.md](11.6-group-check.md) |
## Maintainer notes
- Plans: [11.1](../../maintainer-notes/task-11/11.1-plan.md), [11.2](../../maintainer-notes/task-11/11.2-plan.md), [11.3](../../maintainer-notes/task-11/11.3-plan.md), [11.4](../../maintainer-notes/task-11/11.4-plan.md), [11.5](../../maintainer-notes/task-11/11.5-plan.md), [11.6](../../maintainer-notes/task-11/11.6-plan.md).
- Decisions: `docs/spec-proposals/boss-11-1.md`, `docs/spec-proposals/boss-11-2.md`, `docs/spec-proposals/items-11-3.md`, `docs/spec-proposals/abilities-11-4.md`.
## Run all task 11 tests
```
.venv/bin/python -m pytest -q --timeout=300 test_harness/tests/test_boss.py test_harness/tests/test_boss_phase.py test_harness/tests/test_item.py build_tool/tests/test_items.py build_tool/tests/test_placed_items.py build_tool/tests/test_boss_phases.py build_tool/tests/test_boss_room.py test_harness/tests/test_hud_boss.py test_harness/tests/test_hud_boss_bar.py test_harness/tests/test_transition_boss.py build_tool/tests/test_abilities.py test_harness/tests/test_gate.py test_harness/tests/test_gate_world.py test_harness/tests/test_gate_picture.py test_harness/tests/test_hud_item.py test_harness/tests/test_item_properties.py test_harness/tests/test_boss_group.py build_tool/tests/test_boss_build.py build_tool/tests/test_limit_report.py
```
## What is still open
Each item is carried to the named task.
- 12.4: the real Player takes `player_health_max` and `lives`; the Area music after the death.
- 13.4: the audio hooks, `ability_jingle`, the pickup jingle and the blocked sound (`blocked_sound`).
- 13.5: the title card text and the acquisition message (`ability_message`).
- 14.1: the game loop calls; `gate_blocked` on `TR_LOCKED` and the `locked_door` message.
- 14.2: retire the arena `pickup.c`.
- 15: the `item_frame` cycle cost (1,714 cycles with 2 live entries), gate cycle measurements, a vertical-Room gate test and one scenario with the fight and real transitions.
- 17.3: the other building blocks (Turret, Hopper, Dropper, Sine_Flyer, Patrol) in a Phase_Runner phase.
- 17.4: Enemies and projectiles read the override list; a per-gate replacement.
- 17.5: the value and maximum of the Segmented bar.
## Long tests for the user's full run
The full run covers every changed or added file of task 11: `test_boss.py`, `test_boss_phase.py`, `test_boss_group.py`, `test_item.py`, `test_item_properties.py`, `test_gate*.py`, `test_hud_boss.py`, `test_hud_item.py`, `test_transition_boss.py`, `test_combat.py`, `test_enemy.py`, `test_spawn.py`, and the `build_tool` tests for Bosses, Items, Abilities and the limit report. `collide.s`, `physics.s` and `world.s` changed, so the two 50-sequence tests `test_horizontal_room.py` and `test_vertical_room.py` (about 18 to 21 minutes each) and the two soaks in `test_soak.py` must be in the run. Task 11 added no new long test.

## Full run result (task 11)
Log: `build/ci-logs/ci-task11.log`. 3,395 passed, 2 failed, 1 h 13 min. Both failures were fixed afterwards and re-run alone: `test_layout.py::test_engine_does_not_reference_game_projects` (three engine comments named `games/`; reworded) and `test_weapons.py::test_the_combat_tables_are_not_in_the_tables_of_an_existing_build` (the expected list lacked `ability_table`). No engine behavior changed.
