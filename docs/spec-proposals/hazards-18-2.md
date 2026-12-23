# Proposal: hazards and the Bottomless_Pit of task 18.2
Status: BUILT in task 18.2. No requirement, design or milestone text has changed. Each point can be reversed.
## 1. Not folded into the Physics_Step
The task text asked to fold the 8.7 hazard test into the Physics_Step's own scan. This was not done. The Physics_Step scans only the edges it moves into, so it misses a Player who stands in spikes when invincibility ends. Bank 0 has 197 bytes free in `game_hooks`. `damage_player` must run between steps. `hazard_frame` (bank 7, `hazard_a.s`) runs once a gameplay frame after the Physics_Step instead.
## 2. R10.24 waits for task 16.7
The hazard support Config_Error of R10.24 is not emitted by the Build_Tool yet. It is task 16.7.
## 3. `hz_rooms` is built from the static map
`hazard_generated.h` flags a Room when its static Metatile_Map holds a hazard Metatile. A dynamic hazard (an Arena_Hazard or an override) must flag its Room. Bullets were added to tasks 17.4 and 19.1.
## 4. Room size
The fast divide by 16 assumes a Room of at most 4,096 pixels on each axis.
## 5. Game ROM only
`hazard.c` and `hazard_a.s` are linked under `--game`. The 8.7 stand-in test `pt_hazard_damage` stays. `hazard_generated.h` is written for every project and included by `hazard.c` only.
## Decided
- Point 1, a deviation from the 18.2 task text (the fold), was approved by the user ("go with all recommendations").
