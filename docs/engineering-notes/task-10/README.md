# Task 10 technical notes: Combat, Enemies and spawning
Plain guide: [../../task-guides/task-10/README.md](../../task-guides/task-10/README.md)

Status: tasks 10.1 to 10.6 are done. Tasks 10.7 and 10.8 are still to come. This page is completed at 10.8.

## What this task is for
Before task 10 the Player could move through Rooms but could not fight. Task 10 adds weapons for the Player, Enemies that move, shoot and hurt the Player, and the rules for when Enemies appear and disappear. There is no playable ROM for it yet. The arena demo of task 10.7 will be the first. Until then the tests drive a test ROM (`.venv/bin/python -m nesbuild build games/combat_probe --combat-probe`).

## How the parts fit
- Weapons and projectiles (10.1) hit Enemies through one shared damage function.
- The Enemy_Pool and the hit and contact rules (10.2) make Enemies exist, get hurt and hurt the Player.
- Archetypes (10.3) give an Enemy its behaviour: Patrol, Shooter or Sine_Flyer.
- Placements and the Spawn_Queue (10.4) decide when an Enemy from a Room's map becomes a live Enemy in the pool.
- The grapple (10.6) reads Grapple_Points from the Room blob and pulls the Player to a landing position in the GRAPPLING state.

## Glossary
| Term | Plain meaning |
|---|---|
| Enemy_Pool | The fixed list of 5 entries that holds the live Enemies. |
| Lifecycle_State | The stage of an Enemy: despawned, spawning, active, stunned, knocked back or dying. |
| Hit_Reaction | What an Enemy does when hit and still alive: stun, Knockback, both or nothing. |
| Knockback | A push away from the hit. |
| Armor | A level an Enemy has. A weapon whose piercing level is lower does no damage. |
| Archetype | A ready-made behaviour for an Enemy. |
| Enemy_Weapon | The weapon a Shooter fires. |
| Placement | A spot in a Room map where an Enemy may appear. |
| Spawn_Queue | The waiting list of placements that are close enough to spawn. |
| Spawn_Margin, Despawn_Margin | The distances at which an Enemy appears and disappears. |
| Enemy_Random | The random number source used by Enemies. |
| Grapple_Point | A hook in a Room map with a landing position and an Ability. |
| GRAPPLING | The Player state during the pull of the grapple. |

## The sub-tasks
| Sub-task | Result | Guide |
|---|---|---|
| 10.1 | Weapons, projectiles, Swings, aiming, Ammo_Warning | [10.1-weapons.md](10.1-weapons.md) |
| 10.2 | Enemies in the world, hits and contact damage | [10.2-enemies.md](10.2-enemies.md) |
| 10.3 | Patrol, Shooter, Sine_Flyer and Enemy shots | [10.3-archetypes.md](10.3-archetypes.md) |
| 10.4 | Enemies appear and disappear, Enemy_Random | [10.4-spawning.md](10.4-spawning.md) |
| 10.5 | Tests for combat and spawning, the combined test ROM | [10.5-tests.md](10.5-tests.md) |
| 10.6 | The grapple: utility row data, Grapple_Points, GRAPPLING state, reachability | [10.6-grapple.md](10.6-grapple.md) |

## Maintainer notes
- Plans: [10.1](../../maintainer-notes/task-10/10.1-plan.md), [10.2](../../maintainer-notes/task-10/10.2-plan.md), [10.3](../../maintainer-notes/task-10/10.3-plan.md), [10.4](../../maintainer-notes/task-10/10.4-plan.md), [10.5](../../maintainer-notes/task-10/10.5-plan.md), [10.6](../../maintainer-notes/task-10/10.6-plan.md) (handoff: [10.6-handoff.md](../../maintainer-notes/task-10/10.6-handoff.md)).
- Measurements: [10.2-tables.md](../../maintainer-notes/task-10/10.2-tables.md).
- Decisions: `docs/spec-proposals/combat-10-1.md`, `combat-10-2.md`, `combat-10-3.md`, `combat-10-4.md`, `combat-10-5.md`, `combat-10-6.md`.
- Enemy life stages: `engine/docs/lifecycle.md`. Player states including GRAPPLING: `engine/docs/player-states.md`.

## Run all task 10 tests
```
.venv/bin/python -m pytest -q --timeout=300 test_harness/tests/test_enemy.py test_harness/tests/test_enemy_shooter.py test_harness/tests/test_enemy_proj.py test_harness/tests/test_spawn.py test_harness/tests/test_despawn.py test_harness/tests/test_enemy_random.py build_tool/tests/test_enemies.py build_tool/tests/test_placements.py build_tool/tests/test_weapons.py build_tool/tests/test_combat_build.py build_tool/tests/test_limit_report.py build_tool/tests/test_combat_world_build.py test_harness/tests/test_combat_world_probe.py test_harness/tests/test_transition_enemies.py test_harness/tests/test_transition_freeze.py test_harness/tests/test_grapple.py test_harness/tests/test_player_state.py build_tool/tests/test_grapple_points.py build_tool/tests/test_reach.py
```
Run `test_harness/tests/test_combat.py` separately, in chunks with `-k`. Run `test_harness/tests/test_player_damage.py -k grappling` for the two damage tests of 10.6.

## What is still open
- 10.7: the playable arena demo, the main loop calls, the real Random_Seed and a check of the code bank room. The arena's Lasso and Grapple_Points use the data and the probe of 10.6; bank 0 and bank 4 of the combat build have 17 and 13 bytes free, so new code goes elsewhere.
- 10.8: the group check, and the cycle figures that are over budget (spawn scan, idle Shooters, Patrol, Sine_Flyers, Enemy shots, and the grapple press frame at 3,600 to 6,200 extra cycles).
- 11.1: connect the Boss_Slot to the damage function.
- 13.3: skip Enemy shots when sprites run short, the flicker counter and the real Enemies sprite budget.
- 15: measure the full frame with combat, and fill the Limit_Report "ROM size and banks" line.
- 16.1: add Ability_Gates and Placed_Items to the reachability analysis of `reach.py` and wire it into the build report.
- 16.3: Config_Errors for a Knockback over 255 frames and for a shared projectile.
