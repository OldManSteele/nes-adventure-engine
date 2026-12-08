# Task 8 technical notes: collision and Player movement
Plain guide: [../../task-guides/task-08/README.md](../../task-guides/task-08/README.md)

## What this task is for

Task 8 makes the Player a thing that moves in the world. Before it, the Engine could draw and scroll Rooms. After it, a Player with a hitbox stands on the floor, walks, jumps, lands on platforms, drops through them, bumps ceilings, takes damage with Knockback and invincibility, and follows a table of states. All of it is tested in the emulator, and a playable stand-in demo lets you feel it on the screen and on the cartridge (R9.12, R15, R16, R17, R18.1, R19.1 to R19.4, R22; design 5.2, 5.4, 5.15).

What it does not do: no Enemies, weapons, Items, saves, music, Camera or Room changes, no ladders, water or Crawl, and no real sprite drawing (the Player in the demo is a plain box). Those come in tasks 9 to 19.

## Glossary

| Term | Plain meaning |
|---|---|
| **Metatile** | A 16 by 16 pixel block of the Room map. Each Metatile has a collision type: empty, solid, platform, hazard, ladder, water. |
| **Collision_System** | The Engine code that answers "what Metatile is at this pixel?" and uses the answer to stop the Player. |
| **Physics_Step** | The routine that runs once per frame for the Player: read the buttons, move sideways, resolve collisions, move vertically, resolve collisions, update the state. |
| **Player_Hitbox** | The rectangle of the Player that collides. Its size comes from the Player's Sprite_Definition. |
| **Full_Jump, Tap_Jump** | The jump with the button held, and the jump with a quick tap. With the template values: 38.25 and 20.25 pixels. |
| **Drop_Through** | Down plus jump on a platform: the Player falls through it. |
| **Coyote_Time, Jump_Buffer** | Short windows (4 frames in the template) that make jumping forgiving: a jump just after walking off a ledge still works, and a jump pressed just before landing still happens. |
| **Player_State** | One byte that says what the Player is doing: GROUNDED, AIRBORNE, CRAWLING, CLIMBING, SWIMMING, KNOCKED_BACK, DEAD, FROZEN, IN_TRANSITION. A table says which changes are allowed. |
| **Knockback, invincibility frames** | After a hit the Player is pushed away for some frames and cannot be hurt again for some frames (R19.4: the second is not shorter than the first). |
| **PLAYTEST** | The build option for the playable stand-in demo of 8.7. |
| **Property (P7, P8, P9, P12, P21)** | A rule that must hold for all inputs, tested over many random sequences: jump heights match the model (P7), jump timing rules (P8), no tunnelling and bounded motion (P9), legal state moves only (P12), and replays give equal results (P21). |
| **Cycle budget** | One frame is 29,780 CPU cycles. Design 3.4 gives each part of the game a number of cycles. |

## The parts

| Sub-task | Result | Guide |
|---|---|---|
| 8.1 | The assembly Metatile lookup and its C interface. `initlib` removed from `crt0.s`. | [8.1-metatile-lookup.md](8.1-metatile-lookup.md) |
| 8.2 | The Physics_Step: horizontal and vertical move and resolve, solid and platform rules, Drop_Through, corner landing, clamps. | [8.2-physics-step.md](8.2-physics-step.md) |
| 8.3 | Ground and air movement, jumping, Coyote_Time, Jump_Buffer, the landing frame. | [8.3-movement-and-jump-timing.md](8.3-movement-and-jump-timing.md) |
| 8.4 | The Player state machine, its transition table, pause, and the controller read that repeats until two reads agree. | [8.4-player-state-machine.md](8.4-player-state-machine.md) |
| 8.5 | Extra airborne jumps, damage with Knockback, invincibility, death at zero Health. | [8.5-extra-jumps-damage-and-knockback.md](8.5-extra-jumps-damage-and-knockback.md) |
| 8.6 | The tests of the movement and collision properties P7, P8, P9 and P12 together. | [8.6-movement-and-collision-properties.md](8.6-movement-and-collision-properties.md) |
| 8.7 | The playable stand-in demo in the template's hub Room (`--playtest`). | [8.7-playable-demo.md](8.7-playable-demo.md) |
| 8.8 | Group check: full run, replays twice, cycle budget. | [8.8-group-check.md](8.8-group-check.md) |

Reference files outside this folder: [cpu-budget.md](../../../engine/docs/cpu-budget.md) (all measured cycles), [asm-routines.md](../../../engine/docs/asm-routines.md) (the routines), [player-states.md](../../../engine/docs/player-states.md) (the state table).

## How the parts fit together

Each frame of the demo runs this, and the real game loop of task 12 will run the same core:

```
read the controller            (8.4: two reads that agree)
hazard contact -> damage_player (8.5, called BEFORE the step; the demo's own scan, replaced in 18.2)
physics_step(buttons)
    state machine dispatch     (8.4)
    sideways: approach the target speed, move, resolve against the Metatiles   (8.2, 8.3)
    jump start: ground jump, Coyote_Time, Jump_Buffer, extra jump              (8.3, 8.5)
    vertical: Gravity, move, resolve (landing, platforms, ceilings)            (8.2, 8.3)
    counters: invincibility, Knockback, landing frame                          (8.3, 8.5)
every "what is at this pixel?" asks the Metatile lookup                        (8.1)
draw the box, update the status line  (demo code only; real versions 13.3 and 13.1)
```

The Build_Tool side: the Player's hitbox comes from its Sprite_Definition in `sprite_table` (found through `PLAYER_SPRITE` in `config_generated.h`), and the physics values come from `physics.yaml` through the Physics_Report of task 7.1.

Where the code lives: the Physics_Step and `damage_player` are in code bank 0 and called through one banked call per frame (DR5, about 156 cycles). The Metatile lookup is in the fixed bank. Figures from the guides: Engine RAM for movement is 33 bytes of physics RAM and 25 of Player state (inside their plan rows, reserve unchanged at 205 required); bank 0 uses 2,154 of 8,192 bytes; the fixed bank of the view-only ROM has 48 bytes free; the PLAYTEST ROM has 197 bytes free in its fixed bank, which is larger by design (8.7).

## What the group check showed (task 8.8)

* Full run: 2116 passed, 0 failed, 0 errors, 0 skipped, 0 xfailed, exit 0, spike ROM hash `c6d7b9c0...` unchanged in that run (it is `f726ceb1...` since the NMI fix of task 9.1).
* The only stored movement recording (`playtest_hub.txt`) replays twice with equal state hashes on all 1,255 frames. The seeded random sequences of the movement tests had no replay test; one was added in `test_movement_properties.py`.
* Cycles: Input 457 of 460 (3 spare), Player physics 3,026 of 3,240 (214 spare), the playtest frame 17,873 of 23,980. Three demo-only parts are over their rows (box drawing, status line, hazard scan); the table and their owners are in [8.8-group-check.md](8.8-group-check.md).

## How to run everything

Build and play the demo (Mesen):
```
cd /Users/jeff.steele/nes-adventure-engine
.venv/bin/python -m nesbuild build games/template --playtest
tools/mesen/darwin-arm64/Mesen.app/Contents/MacOS/Mesen --doNotSaveSettings build/template-playtest/template-playtest.nes
```
Everdrive N8 Pro (mapper 4): copy the same file to the SD card.
```
cp build/template-playtest/template-playtest.nes /Volumes/EVERDRIVE/
diskutil eject /Volumes/EVERDRIVE
```
Controls: d-pad walks, A jumps (hold for the full jump), Down plus A drops through a platform, START pauses, SELECT stands you up after death, B and Up do nothing. What to try in the Room is in [8.7-playable-demo.md](8.7-playable-demo.md).

Quick tests of this task (a few minutes, not the full suite):
```
.venv/bin/python -m pytest -q --timeout=280 --no-cov -p no:cacheprovider test_harness/tests/test_metatile_lookup.py test_harness/tests/test_player_state.py test_harness/tests/test_player_damage.py test_harness/tests/test_movement_properties.py build_tool/tests/test_playtest_build.py test_harness/tests/test_playtest.py
```
`test_physics_step.py` takes about 2 minutes by itself. The full run (about 1 hour) writes a log under `build/ci-logs/`; its command is in [8.8-group-check.md](8.8-group-check.md).

## Open items and not verified

Collected from the guides 8.1 to 8.8 and from `tasks.md`. "Decided" means the guide or `tasks.md` records an answer. "Open" means it waits for a decision or for the named task. The owner is the task whose text already covers it, or "none named" where `tasks.md` names no task.

### Decided

| Item | Where from | Answer |
|---|---|---|
| Input cycle row | 8.4 | Decided by the user: the controller read stays as built (two reads), Input is 460 cycles and Player physics 3,240 (design 3.4 and `cpu-budget.md` changed). |
| The 16 bit Y position wraps after a long fall out of the bottom of a Room (2,055 steps at a fall of 16, 8,199 at the template's 4.0) | 8.6 finding 1, 8.2 | Decided by the user: option (a), no clamp in the Engine. Task 18.2 makes the Bottomless_Pit kill the Player within a few frames, and its Verify line has the test. |
| `invincibility_frames` value in the template | 8.7 | Decided by the user: 60 (the largest Knockback duration the Schema accepts, so R19.4 holds). |
| Rule for two extra jump Abilities | 8.5 | Decided by the user: `ph_xmax` is the sum of the counts, `ph_xvel` the highest velocity, a sum above 4 is a Config_Error. Built in 16.6. |
| Where the Player_Hitbox comes from | 8.2, 8.7 | Done in 8.7: the Build_Tool writes `PLAYER_SPRITE`, the Engine copies the four bytes from `sprite_table`. The Crawl hitbox change belongs to 18.1. |
| Silent-spec choices of 8.3 (loss step of Coyote_Time, remembered press and Drop_Through, and others) | 8.3 | Applied to the spec (R16.9 to R16.12, R16.14, design 5.15) according to the guide. |
| RAM plan rows for the lookup (30 bytes) and for 8.5 (2 bytes) | 8.1, 8.5 | Done; total and reserve unchanged. |
| Jump height text of task 8.7 | 8.7 | Fixed: `tasks.md` now says 38.25 and 20.25 pixels. |
| Space in the fixed bank | 8.1, 8.2 | Settled by DR5: the Physics_Step is in bank 0; the PLAYTEST build reserves a larger fixed bank (8.7). |
| `damage_player` called before the step | 8.5, 8.7 | The demo does it (a hit gives exactly N invincible steps). The frame loop of task 12 must do the same or add 1 to the configured value; not recorded as a decision for task 12. |

### Open, with the owner

| # | Item | Where from | Owner |
|---|---|---|---|
| 1 | `invincibility_frames`: Schema default and range, the R19.4 check (Knockback not longer than invincibility), `CFG_INVINCIBILITY_FRAMES` always emitted. Until then the Engine uses 0 when the field is missing. | 8.5 item 4, 8.7 | Task 16.6 |
| 2 | Extra jump values `ph_xmax` and `ph_xvel`: the Build_Tool emits them from `abilities.yaml`; the code that gains and loses Abilities fills the RAM. | 8.5 item 2 | Task 16.6 (emit); the code that gains and loses Abilities: none named |
| 3 | Bottomless_Pit, hazard Knockback source, drowning. The hazard scan of the demo (about 2,000 cycles a frame in C) folded into the Physics_Step scan. | 8.2, 8.5 item 8, 8.7 item 5 | Task 18.2 |
| 4 | Static check that a hazard Metatile has a solid Metatile below it. | 8.7 | Task 16.7 |
| 5 | The hazard test of the demo knows only the 16 by 13 hub Room. | 8.7 item 6 | Task 9.1 (Camera and larger Rooms), then 18.2 |
| 6 | Ladders and the ladder refill of extra jumps, Ladder_Top as a platform, water Gravity, swimming, and the Breath_Timer RAM (3 to 5 bytes that do not fit the 33-byte physics row: needs a transfer or a plan change, a decision for the user). | 8.2 item 6, 8.5 items 1 and 8, 8.6 item 5 | Task 18.3 |
| 7 | Crawl: the hitbox switch, stand-up check, `CRAWLING` leaving by itself, wall grab and wall leap. | 8.2, 8.4 items 3 and 7 | Task 18.1 |
| 8 | The override list (design 5.3) in the Physics_Step. | 8.2 item 6 | Task 17.4 |
| 9 | The Player_State table gets GRAPPLING; P12 must run again over the new table (`player_states.py`). P12 also still has to be rerun when crawl, ladder and water movement exist (three of its nine states have no movement yet). | 8.6 item 3 | Task 10.6 (GRAPPLING); tasks 17 to 19 (the movement) |
| 10 | B (attack) and SELECT (weapon cycle) do nothing. | 8.4 item 5 | Task 10 (combat) |
| 11 | Pause: the Physics_Step honors it, but the main loop that holds Enemies, projectiles and timers, keeps HUD and music and shows the pause text does not exist. `ph_paused` is the flag it reads. The test of all of R22.13 belongs there. | 8.4 item 4 | None named (the frame loop of the game) |
| 12 | The "Player damaged" hook event, the death path of R40.2 (animation, lives, respawn), the Health bar. | 8.5 item 8 | Tasks 13.6, 12.4 and 13.1 |
| 13 | Real sprite drawing and the real HUD replace the demo's box and status line (both over their cycle rows). The status line has no minus sign because the template font has none (a glyph would change the view-only ROM's HUD bank). Where the HUD_Message_Line sits (row 3 is left free) is your decision once a real HUD is visible. | 8.7 items 3 and 4, 8.8 | Tasks 13.3 and 13.1 |
| 14 | `damage_player` through the banked call with arguments from Enemy code. The demo runs it through the banked call from C; no Enemy caller exists yet. | 8.5 item 9 | Task 10 (first Enemy caller) |
| 15 | Re-measure cycles of the full frame (Enemies, OAM, HUD, hooks) against design 3.4. The Input row has 3 spare cycles and its corrupted-read case (609) is over the row. | 8.4, 8.8 | Task 15 (slice gate, "Re-measure RAM and cycles") |
| 16 | The ROM hashes pinned in `test_playtest_build.py` (spike `f726ceb1...`, demo `9931acd9...`, view-only fixture `b1d61ab1...`; earlier values are in the History of [8.7-playable-demo.md](8.7-playable-demo.md)) must be updated by any later task that changes the Engine on purpose. Decided. | 8.7 item 9 | Every later task that changes Engine code |

### Waiting for you (the user's own testing, not tracked, and decisions that no task takes)

| # | Question | Where from |
|---|---|---|
| A | Play the demo ROM in Mesen and on the cartridge (walking, jump heights, platforms, flicker, Knockback strength): the user's own testing, not tracked. | 8.7 items 1 and 10 |
| B | Whether the removal of `initlib` (task 8.1) needs a new hardware run of the demo ROM: the user's own testing, not tracked. | 8.1 item 1 |
| C | Silent-spec choices of 8.4 (blocked moves such as CRAWLING to AIRBORNE; DEAD only to GROUNDED; IN_TRANSITION to GROUNDED or CLIMBING; FROZEN rules) and of 8.5 (center of an odd-width hitbox; a hit does not clear Coyote_Time or Jump_Buffer; damage 0 does nothing; extra jump needs a press of the step itself; extra jumps refill by standing). Each is data or one line; none changes a requirement. | 8.4 item 2, 8.5 item 7 |
| D | (Decided) A Knockback duration of 0 applies no Knockback: Health and invincibility only, no velocity, no standing flag change, no state request. | 8.5 item 5 |
| E | Should the Python model (`physics.py` `PlayerModel`) also model Coyote_Time, Jump_Buffer and the landing counter? Today P8 checks them against the rules written in the test file. | 8.3 item 4 |
| F | Design text proposals not yet confirmed: a 13-entry row pointer table built at Room load instead of a zero-page table (design 5.2); Mercury's worst tick is 4,403, not 4,412 (DR9 and the task 5 README quote the old number); design 3.4 estimate wording. | 8.1 items 4 and 7 |
| G | The Breath_Timer RAM (see open item 6): move bytes between plan rows or change the plan. | 8.5 item 1 |

### Not verified

* **Hardware.** The cartridge and television runs are the user's own testing, not tracked. The DMC read fault is modelled in the emulator by flipping one bit of one read, not by a real DMC sample fetch (8.4 item 6).
* **GitHub Actions** deselects the emulator tests: decided, Actions runs the host tests and the movement tests run in `scripts/ci.sh` on the user's machine.
* **The worst step is a measured bound, not a proof.** The worst combined path (a landing step that also ends Knockback) was estimated at about 2,930 cycles and not measured as one step (8.5 item 10).
* **Not covered by tests:** a Room of width 256 in the movement probe (its buffer holds 256 bytes; the tests use widths 16 and 19, which cover both lookup paths); the heights of extra airborne jumps against the Physics_Report (checked by speed); P7 in mixed play is an upper bound, because a jump cut short by a ceiling or a state change is not followed past the cut.
* **The movement tests' random sequences** are not stored recordings. One replay-twice test of them was added in task 8.8 and has run alone only; the next full run is the first to include it.
