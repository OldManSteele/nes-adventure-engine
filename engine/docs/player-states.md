# Player states (tasks 8.4 and 8.5)

The Player runs as a state machine driven by one State_Byte (R22.1, design 5.4). This file is the developer guide of R22.3: the Player_State set, the State_Transition_Table with every Blocked_Transition and its condition, the Player_State_Flags and the controller mapping. The code is in `engine/src/physics.s` (`ph_trans`, `ph_mask`, `request_state`, the step); the same table, written a second time, is in `test_harness/harness/player_states.py`. `test_harness/tests/test_player_state.py` makes the ROM, that file and this guide agree.

## The Player_State set (R22.2)

`ph_state` holds the number. A state is never a timer or a flag (R22.5): Coyote_Time, Jump_Buffer, Drop_Through, the Knockback timer qualify the states, and the attacking qualifier is a flag.

| Value | State | Meaning | Physics_Step runs | Task that makes the Player enter it |
|---|---|---|---|---|
| 0 | GROUNDED | Stands on a solid or platform Metatile. Power-on value. | yes | 8.4 (from AIRBORNE on landing) |
| 1 | AIRBORNE | No ground support: jumping or falling. | yes | 8.4 (from GROUNDED when support is lost) |
| 2 | RESERVED_2 | Reserved (the crawl state was removed). Nothing enters or leaves it. | no | none |
| 3 | CLIMBING | On a ladder (R20). | yes | task 17 to 19 (ladders) |
| 4 | RESERVED_4 | Reserved (the swim state was removed). Nothing enters or leaves it. | no | none |
| 5 | KNOCKED_BACK | The Player_Knockback timer runs (R19). | yes | 8.5 (`damage_player`, on a hit that leaves Health above 0, when the Knockback duration is above 0; with a duration of 0 there is no Knockback and no request) |
| 6 | DEAD | Health reached zero. | no | 8.5 (`damage_player`, when Health reaches 0); the death path itself (R40.2) is task 12 |
| 7 | FROZEN | Item fanfare, Boss title card (R22.8). | no | the Item and Boss tasks |
| 8 | IN_TRANSITION | A Room_Transition is in progress (R14). | no | task 9 |
| 9 | GRAPPLING | The pull of the grapple (R23.39): input and gravity are ignored, the pull velocity moves the Player in a straight line. | yes (the pull only) | task 10.6 (`grapple.s`, from GROUNDED or AIRBORNE) |

Task 10.6 added GRAPPLING as value 9 and the 10 by 10 matrix (`ST_COUNT` is 10). The table was built for that: each row is 16 bits wide, so a new state is a new row, a new bit in the rows that may enter it and a new entry of `ph_mask`; `ST_COUNT` rises by one. Detailed sub-states (idle, walking, landing) are animation values derived from the state, the flags and the counters, not State_Bytes (design 5.4). The landing animation is on while `ph_land` is above 0.

## The State_Transition_Table (R22.3, R22.4)

Row = the state the Player is in, column = the state that is asked for. `Y` the move is allowed, `-` it is a Blocked_Transition (the state stays), `=` the same state: not a transition, `request_state` answers 0 and changes nothing.

| from \ to | GROUNDED | AIRBORNE | RESERVED_2 | CLIMBING | RESERVED_4 | KNOCKED_BACK | DEAD | FROZEN | IN_TRANSITION | GRAPPLING |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **GROUNDED** | = | Y | - | Y | - | Y | Y | Y | Y | Y |
| **AIRBORNE** | Y | = | - | Y | - | Y | Y | Y | Y | Y |
| **RESERVED_2** | - | - | = | - | - | - | - | - | - | - |
| **CLIMBING** | Y | Y | - | = | - | Y | Y | Y | Y | - |
| **RESERVED_4** | - | - | - | - | = | - | - | - | - | - |
| **KNOCKED_BACK** | Y | Y | - | - | - | = | Y | Y | Y | - |
| **DEAD** | Y | - | - | - | - | - | = | - | - | - |
| **FROZEN** | Y | Y | - | Y | - | Y | - | = | - | - |
| **IN_TRANSITION** | Y | Y | - | Y | - | - | - | - | = | - |
| **GRAPPLING** | Y | - | - | - | - | - | Y | Y | Y | = |
### The Blocked_Transitions and their conditions (R22.4)

| From | To | Blocking condition |
|---|---|---|
| GROUNDED | RESERVED_2, RESERVED_4 | Reserved state number: crawl and water were removed. |
| AIRBORNE | RESERVED_2, RESERVED_4 | Reserved state number: crawl and water were removed. |
| RESERVED_2 | GROUNDED, AIRBORNE, CLIMBING, RESERVED_4, KNOCKED_BACK, DEAD, FROZEN, IN_TRANSITION, GRAPPLING | Reserved state number: crawl and water were removed. |
| CLIMBING | RESERVED_2, RESERVED_4 | Reserved state number: crawl and water were removed. |
| CLIMBING | GRAPPLING | The grapple starts only from GROUNDED or AIRBORNE (decision 7 of task 10.6). |
| RESERVED_4 | GROUNDED, AIRBORNE, RESERVED_2, CLIMBING, KNOCKED_BACK, DEAD, FROZEN, IN_TRANSITION, GRAPPLING | Reserved state number: crawl and water were removed. |
| KNOCKED_BACK | RESERVED_2, RESERVED_4 | Reserved state number: crawl and water were removed. |
| KNOCKED_BACK | CLIMBING | Input-driven moves are blocked while knocked back (R19.3, R22.4). |
| KNOCKED_BACK | GRAPPLING | The grapple starts only from GROUNDED or AIRBORNE (decision 7 of task 10.6). |
| DEAD | AIRBORNE | The only way out of dead is the respawn, which stands the Player on its feet (R14.23). |
| DEAD | RESERVED_2, RESERVED_4 | Reserved state number: crawl and water were removed. |
| DEAD | CLIMBING | Input-driven moves are blocked while dead (R22.4). |
| DEAD | KNOCKED_BACK | No damage to a dead Player. |
| DEAD | FROZEN | A dead Player picks nothing up. |
| DEAD | IN_TRANSITION | The respawn is a Direct_Load, not a Room_Transition (R40.2). |
| DEAD | GRAPPLING | A dead Player does not grapple. |
| FROZEN | RESERVED_2, RESERVED_4 | Reserved state number: crawl and water were removed. |
| FROZEN | DEAD, GRAPPLING | Nothing happens to a frozen Player (R22.9). |
| FROZEN | IN_TRANSITION | No Doorway while frozen (R22.9). |
| IN_TRANSITION | RESERVED_2, RESERVED_4 | Reserved state number: crawl and water were removed. |
| IN_TRANSITION | KNOCKED_BACK, DEAD | No damage in a Room_Transition (R14.5). |
| IN_TRANSITION | FROZEN | No Item pick-up in a Room_Transition (R14.3). |
| IN_TRANSITION | GRAPPLING | No input in a Room_Transition (R14.2). |
| GRAPPLING | AIRBORNE | The pull ends on the ground: arrival stands the Player (R23.39). |
| GRAPPLING | RESERVED_2, RESERVED_4 | Reserved state number: crawl and water were removed. |
| GRAPPLING | CLIMBING | The pull ignores input (R23.39). |
| GRAPPLING | KNOCKED_BACK | Damage while grappling lowers Health with no Knockback and no state change (decision 7 of task 10.6). |
Blocking conditions that depend on the world, not on the pair of states. The matrix says the move may happen; the code that asks for it checks the condition and does not ask when it is not met:

| Move | Condition | Checked by |
|---|---|---|
| GROUNDED to CLIMBING | The up button with the hitbox centre inside a ladder column, or down on a Ladder_Top (R20.2, R20.3). | the ladder code (task 17 to 19) |
| IN_TRANSITION to AIRBORNE | Only at the end of a Transition_Scroll that the Player began AIRBORNE; the velocity is kept, so the jump arc goes on (R14.23). A Fade_Transition and a Direct_Load stand the Player. | `arrive` in rules.c (task 9.4) |
| any to KNOCKED_BACK or DEAD (by damage) | Invincibility frames are not active (R19.2, R19.7); the Player is not DEAD, FROZEN or IN_TRANSITION (R14.5, R22.9). The pit, which ignores invincibility, comes with task 18.2 (R19.9). | `damage_player` (8.5), built and tested |

Input that a state ignores is not a transition but is part of the table of R22.4. `ph_mask` holds the buttons that each state lets through to the Physics_Step:

| State | Buttons let through | Ignored | Rule |
|---|---|---|---|
| GROUNDED, AIRBORNE | all | none | |
| RESERVED_2, RESERVED_4 | none | every button; no step runs in a reserved state | |
| CLIMBING | all but Left, Right and B | horizontal movement and the attack | R20.4, R22.4 |
| KNOCKED_BACK | B, Select, Start | the directions and A; the horizontal velocity is the Knockback's and input does not change it (Gravity and collision go on); no press is remembered, and a button held through the end is not a new press | R19.3, R22.4 |
| DEAD, FROZEN, IN_TRANSITION | none | every button; the step does not run | R22.9, R14.2, R14.3 |
| GRAPPLING | none | every button; the step runs, but only to add the pull velocity | R23.39 |

What the table does not say: Up, B and Select have no effect in the Physics_Step in any state (R22.12). B starts the attack and Select cycles the Weapon in the code of task 10, which reads the buttons itself and uses the same masks (the attack is blocked while climbing).

## Requests, and how a transition happens (R22.6, R22.7)

- `request_state(new)` looks the move up in the table. Allowed: the state changes, the answer is 1. Blocked, the same state, or `new` not a state: nothing changes, the answer is 0. The move to FROZEN keeps the state it left in `ph_resume`; the code that ends the freeze asks for `ph_resume` (R22.10).
- The Physics_Step makes at most one request of its own, in its state update, after the movement: GROUNDED asks for AIRBORNE when `PH_STANDING` is clear, AIRBORNE asks for GROUNDED when it is set, and KNOCKED_BACK asks for GROUNDED (when `PH_STANDING` is set) or AIRBORNE in the step in which the Knockback timer reaches 0 (`PH_EV_KBEND`, task 8.5, R19.3). Every other state changes only on a request from outside the step. A Player put in KNOCKED_BACK by `request_state` alone, with the timer at 0, stays there until the next request; `damage_player` always loads the timer first. A request from outside is made between steps (damage, a pick-up, a Doorway); code that adds a request inside the step must make sure that no path makes two (P12 counts them).
- The dispatch on the State_Byte is a chain of comparisons in the assembly (the equivalent of the C `switch` of R31.18): no table of function addresses and no indirect jump is used to dispatch a state.
- GRAPPLING (task 10.6): the step does no input, ground check, jump, Coyote_Time, Gravity or Metatile test; it adds `ph_vx` and `ph_vy` to the position (a straight line, decision 5), clears `ph_ev`, and the counters (invincibility, Knockback timer) still run down. `grapple.s` (task 10.6 part C2) sets the velocity and `ph_kb` (the steps to arrival) and `ph_gp_index` (the Grapple_Point) when the pull starts, and snaps the Player to the landing and asks for GROUNDED at the end. The step itself counts `ph_kb` down, as it does in every state, and asks for no state in GRAPPLING. `damage_player` in GRAPPLING lowers Health and starts invincibility, and does nothing else (no velocity, flag, timer or state change). `triggers_test` (world.s) skips the Doorway test in GRAPPLING, so a Doorway reached during the pull is ignored until it ends.
- A step in DEAD, FROZEN or IN_TRANSITION, while paused and in the frame of a Start press does nothing to the Player except that it records the buttons (`ph_prev`), so that a button held through the freeze or the pause is not a new press. `ph_ev` keeps the events of the last real step.

## Player_State_Flags (R22.1)

`ph_flags` is the byte beside the State_Byte.

| Bit | Name | Meaning | Set by |
|---|---|---|---|
| 0 | `PH_STANDING` | Ground support under the hitbox. | the Physics_Step |
| 1 | `PH_FACING_LEFT` | The Player faces left. | the Physics_Step |
| 2 | `PH_ATTACKING` | The attacking qualifier (R22.5). Reserved. | task 10 |
| 3 | `PH_INVINCIBLE` | Invincibility frames run (R19.2): set exactly while `ph_inv` is above 0. | `damage_player` sets it; the Physics_Step clears it when `ph_inv` reaches 0 (8.5) |

## Controller mapping and pause (R22.12, R22.13)

| Button | Does | Where |
|---|---|---|
| A | jump (new press), jump height by holding | Physics_Step |
| B | attack | task 10 |
| Select | equips the next Weapon | task 10 |
| Start | pauses and resumes | Physics_Step (below) |
| Up | nothing yet (ladders, task 17 to 19) | |
| Down | with A on a platform: Drop_Through; later: ladder | Physics_Step |
| Left, Right | move | Physics_Step |

The controller is read with `pad_read_stable()`: it reads the eight bits again until two consecutive reads are equal, which is the standard cure for a DMC sample fetch that repeats a read of `$4016`. At most 8 reads are made; if none match the last one is used.

Pause: a new press of Start in normal play (any state that runs the Physics_Step, not while paused) sets `ph_paused`; no Physics_Step runs in that frame or after it. A second new press clears `ph_paused`; the first Physics_Step is in the following frame. A held Start does not toggle. Start does nothing in DEAD, FROZEN and IN_TRANSITION (R14.7). While `ph_paused` is 1 the Physics_Step changes nothing, so the Player's position, velocity and timers stay. The rest of R22.13 (no Enemy, Boss, projectile or gameplay timer updates; HUD visible; music plays; the pause text shows) belongs to the main loop, which reads `ph_paused`; it is not built yet.

## The slide state (`-D SLIDE`, task 13A.9)
A ROM whose project has an Ability with the effect `slide` is built with `-D SLIDE` and has one more state, value 10, SLIDING (R18.12 to R18.16, R22.2; `ST_COUNT` 11). Every other ROM has the 10 states above, and the matrix above (which `test_player_state.py` checks against the template ROM) is that set. The tests of the slide state are in `test_harness/tests/test_slide.py`; the decisions in `docs/spec-proposals/slide-13a9.md`.
| Value | State | Meaning | Physics_Step runs | Entered by |
|---|---|---|---|---|
| 10 | SLIDING | The slide: the slide speed toward the facing side, the Player_Hitbox 12 pixels tall with the bottom of the standing one (`ph_sby`, `ph_sbh` keep the standing values). | yes | the step itself, from GROUNDED (`ph_slide_start`) |
Moves with SLIDING (the rest of each row and column is `-`):
| Move | Allowed | Rule |
|---|---|---|
| GROUNDED to SLIDING | yes | Down, exactly one of Left and Right, a new B press, standing, not attacking, `ph_slide_ok` set (R18.12, R18.15). |
| FROZEN to SLIDING | yes | The end of a freeze resumes the slide (R22.10). |
| SLIDING to GROUNDED, AIRBORNE | yes | The state update, only where the standing hitbox fits: GROUNDED when the timer has run out and the Player stands, AIRBORNE when it left the ground (R18.14, R18.15). |
| SLIDING to KNOCKED_BACK | yes | `damage_player`, only where the standing hitbox fits; under a low ceiling a hit gives no Knockback (R18.12, decision 7). |
| SLIDING to DEAD, FROZEN, IN_TRANSITION | yes | Death, a freeze, a Room_Transition. |
| AIRBORNE, CLIMBING, KNOCKED_BACK, DEAD, IN_TRANSITION, GRAPPLING, the reserved states to SLIDING | no | The slide while airborne, climbing or knocked back (R18.15); a dead, frozen or transitioning Player does nothing; the grapple is not a slide. |
| SLIDING to CLIMBING, GRAPPLING | no | No climbing in a slide (R18.15); the grapple starts only from GROUNDED or AIRBORNE. |
Blocked inputs: `ph_mask` lets everything but A and Up through in SLIDING (no jump and no Drop_Through in a slide). The attack while sliding is blocked by `wpn_try_fire` (WF_NONE in SLIDING), as the attack while climbing is; the slide while attacking is blocked by `ph_slide_start` (`PH_ATTACKING`). Every move out of SLIDING except to FROZEN gives the standing hitbox back inside `request_state`.
## Adding a state

1. `ST_COUNT` and a new `ST_*` number in `physics.s`, `PH_ST_*` and `PH_ST_COUNT` in `physics.h`, a name in `state_names` of `playtest.c`.
2. One `.word` row at the end of `ph_trans`, a bit in the rows that may enter it, one `.byte` in `ph_mask` (two `.assert` lines fail the build if a table has the wrong length).
3. A case in the two chains of the step if the state needs a different step or a state update of its own.
4. The same in `test_harness/harness/player_states.py` and in the two tables above.
