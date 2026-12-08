# Enemy lifecycle (task 10.2 part B)
Each Enemy runs two state layers (R31.1, design 5.6): the Engine owns the Lifecycle_State and the Archetype owns the Behavior_State. Both live in one byte of the Enemy_Pool entry, `enemy_state` (`engine/include/enemy.h`): the Lifecycle_State in the upper 3 bits, the Behavior_State in the lower 5 (R31.2). The code is `engine/src/enemy.c` (code bank 4, built with `-D COMBAT`); the same table, written a second time, is in `test_harness/harness/lifecycle_states.py`, and `test_harness/tests/test_enemy.py` makes the ROM (`enemy_trans`), that file and this guide agree. Bosses and Minibosses share the table (task 11).
## The Lifecycle_State set (R31.3)
| Value | State | Meaning | Archetype update | Damage | Entered by |
|---|---|---|---|---|---|
| 0 | DESPAWNED | A free entry. The power-on value (RAM is 0). | no | no | `enemy_set_state` (from any other state; defeat animation end, or the Despawn_Margin, R31.13) |
| 1 | SPAWNING | The entry was just filled. Lasts 1 frame (the next `enemy_frame` ends it). | no (R31.12) | no (R31.12) | `enemy_spawn` (R31.4) |
| 2 | ACTIVE | In play. The Behavior_State starts at 0 (R31.4). | once a frame (R31.6) | yes | the end of SPAWNING; the end of a Hit_Reaction (R31.9) |
| 3 | STUNNED | A Hit_Reaction with Stun (stun, or both: the suspension lasts the stun duration, R26.8). | no (R31.7) | yes (R26.9, R31.10) | a hit (part C) |
| 4 | KNOCKED_BACK | A Hit_Reaction of Knockback alone. | no (R31.7) | yes | a hit (part C) |
| 5 | DYING | Health reached 0: the defeat animation runs for the `dying frames` of the Enemy's `enemy_table` row (the duration of its `death` Animation, 16 frames without one). | no (R31.12) | no (R31.12) | a killing hit (part C) |
`enemy_spawn(def, x, y)` zeroes the entry (the shared bytes and the 8 Archetype_State bytes, R27.4), sets SPAWNING with the timer 1 and the Health of the Enemy's row, then calls the Archetype's init; the first `enemy_frame` afterwards sets ACTIVE. `enemy_set_state(i, state)` is the one way to change a Lifecycle_State: it answers 1 and does the move when the table below allows it, and answers 0 and changes nothing for a Blocked_Transition. Entering DYING loads the timer with the row's dying frames (at least 1) and keeps the Behavior_State; each `enemy_frame` counts it down and the last frame frees the entry (DESPAWNED). A move from SPAWNING to ACTIVE sets the Behavior_State to 0 (it is 0 already) and a move to DESPAWNED clears the whole state byte. No other move changes the Behavior_State: only an Archetype changes it, and only while the Lifecycle_State is ACTIVE (R31.6, R31.26).
## The State_Transition_Table (R31.3)
Row = the state the entry is in, column = the state that is asked for. `Y` the move is allowed, `-` it is a Blocked_Transition (the state stays), `=` the same state: not a transition, `enemy_set_state` answers 0 and changes nothing. The ROM keeps one byte per row, bit t set when the move is allowed (`enemy_trans`: 02 05 39 25 25 01).
| from \ to | DESPAWNED | SPAWNING | ACTIVE | STUNNED | KNOCKED_BACK | DYING |
|---|---|---|---|---|---|---|
| **DESPAWNED** | = | Y | - | - | - | - |
| **SPAWNING** | Y | = | Y | - | - | - |
| **ACTIVE** | Y | - | = | Y | Y | Y |
| **STUNNED** | Y | - | Y | = | - | Y |
| **KNOCKED_BACK** | Y | - | Y | - | = | Y |
| **DYING** | Y | - | - | - | - | = |
### The Blocked_Transitions and their conditions
| From | To | Blocking condition |
|---|---|---|
| DESPAWNED | ACTIVE, STUNNED, KNOCKED_BACK, DYING | A free entry holds no Enemy; only enemy_spawn fills it, and it starts spawning (R31.4). |
| SPAWNING | STUNNED, KNOCKED_BACK, DYING | No damage and so no Hit_Reaction or defeat while spawning (R31.12). |
| ACTIVE | SPAWNING | Spawning is entered only from a free entry, by enemy_spawn (R31.4). |
| STUNNED | SPAWNING | Spawning is entered only from a free entry, by enemy_spawn (R31.4). |
| STUNNED | KNOCKED_BACK | A running Hit_Reaction is not restarted or extended, and one Hit_Reaction is one state (R26.9, R31.10). |
| KNOCKED_BACK | SPAWNING | Spawning is entered only from a free entry, by enemy_spawn (R31.4). |
| KNOCKED_BACK | STUNNED | A running Hit_Reaction is not restarted or extended, and one Hit_Reaction is one state (R26.9, R31.10). |
| DYING | SPAWNING | Spawning is entered only from a free entry, by enemy_spawn (R31.4). |
| DYING | ACTIVE, STUNNED, KNOCKED_BACK | No damage while dying; the defeat animation runs to its end and the entry is then freed (R31.12, R31.13). |
## What each state does in `enemy_frame` (design 5.6, update order)
- SPAWNING and DYING: the timer only. No Archetype update, no gravity, no damage (R31.12).
- ACTIVE: the Archetype update, then gravity and collision.
- STUNNED and KNOCKED_BACK: gravity and collision, no Archetype update (R31.7); contact damage joins in task 10.2 part D.
- Gravity and the terminal fall velocity are the Enemy's own row values (R24.5, R24.21); a flying Enemy has gravity 0 in its row (R24.6). The Enemy's hitbox is the row's, facing right at origin + offset and mirrored about the origin when it faces left (R3.15); the origin is the position stored in the entry (12 bit pixel, 8 bit fraction).
- A solid Metatile stops an Enemy whose Solid_Collision_Flag is set: a falling box ends on the pixel row above the Metatile, a rising box starts on the row below it (R24.7); a box that rests with a solid pixel row right under it has vy 0 and fraction 0. Water, ladders and every other Collision_Type have no effect on an Enemy (R24.22). A position that would leave 0 to 4095 on y stays at the limit with vy 0 (the despawn test of R29 is a later task).
## The test Archetype NONE
Archetype index 0 (`ARCH_NONE`): its update does nothing, its init sets Archetype_State byte 1 to `ARCH_NONE_MARK` (0x5A), and its on-hit function counts calls in byte 0 (`enemy_on_hit`; R31.8 "once" is tested with it in part C). Until task 10.3 the stub runs for every Archetype index of the `enemy_table` row (the probe's Enemies are Patrol, Charger and so on, and none can name NONE in YAML). The built-in Archetypes of task 10.3 replace the three C switches of `enemy.c` with the generated `arch_enemy_*` dispatch.
