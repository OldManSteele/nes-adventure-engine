# Task 10 technical notes: Combat, Enemies and spawning
Plain guide: [../../task-guides/task-10/README.md](../../task-guides/task-10/README.md)

Status: tasks 10.1 to 10.8 and the fix list 10.8a are done. Task 10 is complete; the arena pin is `c95266db` (engine fix list item 15, Spawn_Grace; was `80e27ea8`, item 14 with its follow-up and the arrival safety of the arena placements). The combat probe pin is `dbe44f22` (was `a06b0eb0`) and the combat world pin `cf07fc7e` (was `a5a516c6`).

## What this task is for
Before task 10 the Player could move through Rooms but could not fight. Task 10 adds weapons for the Player, Enemies that move, shoot and hurt the Player, and the rules for when Enemies appear and disappear. The arena demo of task 10.7 is the playable ROM: `.venv/bin/python -m nesbuild build games/arena --arena` (ROM `build/arena-arena/arena-arena.nes`; open it with `tools/mesen/darwin-arm64/Mesen.app/Contents/MacOS/Mesen --doNotSaveSettings <rom>`). The other tests drive test ROMs (`.venv/bin/python -m nesbuild build games/combat_probe --combat-probe`).

## How the parts fit
- Weapons and projectiles (10.1) hit Enemies through one shared damage function.
- The Enemy_Pool and the hit and contact rules (10.2) make Enemies exist, get hurt and hurt the Player.
- Archetypes (10.3) give an Enemy its behaviour: Patrol, Shooter or Sine_Flyer.
- Placements and the Spawn_Queue (10.4) decide when an Enemy from a Room's map becomes a live Enemy in the pool.
- The grapple (10.6) reads Grapple_Points from the Room blob and pulls the Player to a landing position in the GRAPPLING state.
- The arena (10.7) links the tour loop and the combat code into one playable ROM with six Rooms, pickups, stand-in drawing, a weapon field in the status line and Mars as music.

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
| Spawn_Grace | The frames after a new Enemy first comes on screen in which it starts no attack and fires no shot (default 25). |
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
| 10.7 | The playable arena demo: `--arena` link, pickups, drawing, weapon field, six Rooms, Mars, recorded session | [10.7-arena-demo.md](10.7-arena-demo.md) |
| 10.8a | The engine fix list from the arena play-test (items 1 to 15): shots, Enemies on planks, pickup letters, grapple rings and reach, Swing drawing, pause, sound effects, the shot-pattern gate, the dynamite, off-screen spawns with the entry wave in the Room load, the Enemy shots cleared on a Room load and the Spawn_Grace of a new Enemy | [10.8a-engine-fix-list.md](10.8a-engine-fix-list.md) |
| 10.8 | Group check: spawn scan, despawn, Enemy projectile cap 4, assembler Enemy update and draws, the 18,000-frame fight, arena cap 4 | [10.8-group-check.md](10.8-group-check.md) |

## Maintainer notes
- Plans: [10.1](../../maintainer-notes/task-10/10.1-plan.md), [10.2](../../maintainer-notes/task-10/10.2-plan.md), [10.3](../../maintainer-notes/task-10/10.3-plan.md), [10.4](../../maintainer-notes/task-10/10.4-plan.md), [10.5](../../maintainer-notes/task-10/10.5-plan.md), [10.6](../../maintainer-notes/task-10/10.6-plan.md) (handoff: [10.6-handoff.md](../../maintainer-notes/task-10/10.6-handoff.md)), [10.7](../../maintainer-notes/task-10/10.7-plan.md), [10.8](../../maintainer-notes/task-10/10.8-plan.md) (handoff: [10.8-handoff.md](../../maintainer-notes/task-10/10.8-handoff.md)).
- Measurements: [10.2-tables.md](../../maintainer-notes/task-10/10.2-tables.md).
- Decisions: `docs/spec-proposals/combat-10-1.md`, `combat-10-2.md`, `combat-10-3.md`, `combat-10-4.md`, `combat-10-5.md`, `combat-10-6.md`, `combat-10-7.md`.
- Enemy life stages: `engine/docs/lifecycle.md`. Player states including GRAPPLING: `engine/docs/player-states.md`.

## Run all task 10 tests
```
.venv/bin/python -m pytest -q --timeout=300 test_harness/tests/test_enemy.py test_harness/tests/test_enemy_shooter.py test_harness/tests/test_enemy_proj.py test_harness/tests/test_spawn.py test_harness/tests/test_despawn.py test_harness/tests/test_enemy_random.py build_tool/tests/test_enemies.py build_tool/tests/test_placements.py build_tool/tests/test_weapons.py build_tool/tests/test_combat_build.py build_tool/tests/test_limit_report.py build_tool/tests/test_combat_world_build.py test_harness/tests/test_combat_world_probe.py test_harness/tests/test_transition_enemies.py test_harness/tests/test_transition_freeze.py test_harness/tests/test_grapple.py test_harness/tests/test_player_state.py build_tool/tests/test_grapple_points.py build_tool/tests/test_reach.py
```
Run `test_harness/tests/test_combat.py` separately, in chunks with `-k`. Run `test_harness/tests/test_player_damage.py -k grappling` for the two damage tests of 10.6.

## What is still open
- Task 15: the spawn scan against the 800 row of design 3.4 (wide steady 1,146), the arena-only `weapon.s` `row_ptr` and `proj.s` homing count moved into every combat ROM, and the remaining cellar lag allowance (decision 38).
- The engine default Max_Active_Enemies is 4 (decision 40; was 5).
- 17.1, 17.2, 17.7: the Turret, the melee attack and `enemy_grace_over` in the public header read the Spawn_Grace counter `enemy_grace[i]` (decision 42; the Shooter reads it since 10.8a item 15).
- 7.4: the general Placed_Item blob section; the arena's `pickups.txt` table is a stand-in.
- 11.4: the real Ability pickup; the arena grants the Ability when a Special_Item is collected.
- 12 and 13.3: the real HUD_Band and the real Sprites replace the arena's weapon field and boxes.
- 11.1: connect the Boss_Slot to the damage function.
- 13.1: Weapon_Meter draw methods of the arena. 13.3: OAM builder methods of the arena.
- 13.3: skip Enemy shots when sprites run short, the flicker counter and the real Enemies sprite budget.
- 15: measure the full frame with combat, and fill the Limit_Report "ROM size and banks" line.
- 16.1: add Ability_Gates and Placed_Items to the reachability analysis of `reach.py` and wire it into the build report.
- 16.3: Config_Errors for a Knockback over 255 frames and for a shared projectile.
