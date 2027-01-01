# Crumbling floors: a platform that cracks and falls away under the Player
Status: APPROVED by the user (2027-01), the decisions C1 to C7 and the spec text of R67 as written. Task 34.1 applies the spec text to `.kiro/specs`; nothing there has been edited yet. Built as task 34, after tasks 32 and 33.
The user's order: as the Player walks on a specific platform, it starts cracking, then crumbles away, and the Player falls if still on it.
The user's rule: **no switches**. No `-D CRUMBLE`, no `crumble_in_use`. The crumbling code is in every `--game` ROM; with no crumbling Metatile in the config it does nothing.
## What exists that this builds on
| Piece | What it does now | Where |
|---|---|---|
| Weak walls | Replace a Metatile at run time (the collision and the Nametable together) and queue the redraw | R63, `engine/src/weak_a.s`, `item.c` `gate_fill` |
| The Room override list | Per-Room regions whose Metatiles differ from the map (gates, hazards, weak walls); 4 a Room, 28 bytes of RAM | R6.33, design 5.3 |
| Physics | Stands on what is solid below; a Metatile that stops being solid drops the Player with the normal fall (coyote time and all) | `engine/src/physics.s` |
| Dynamic Metatiles (task 19.1, not started) | Twin entries and re-stream on change, in the plan for gates and Arena_Hazard | `tasks.md` 19.1 |
## Decisions (recommended; the user may change any of them)
- **C1. Config.** A Metatile entry may have `crumble: {stages: [<Metatile>, ...], frames: <n>, gone: <Metatile>}`: `stages` are the cracking looks, shown one after the other (1 to 3), `frames` the time from the first touch to the fall (default 30, half a second; 8 to 255), `gone` the Metatile it becomes (default the Room's empty Metatile, non-solid). Each stage shows for `frames` divided by the number of stages plus one.
- **C2. What starts it.** The Player standing on it (grounded, the Metatile under the Player_Hitbox's feet). Enemies, projectiles and frozen Enemies do not start it. Once started it does not stop, even if the Player steps off.
- **C3. One Metatile or the whole platform.** Each Metatile crumbles on its own, from the first touch of that Metatile. A row of crumbling Metatiles falls away step by step as the Player walks along it. (Alternative: a region crumbles as one piece; not recommended: it needs regions in the map.)
- **C4. It comes back.** The platform is whole again when the Room is entered again (not saved), so a fall never locks the way. No respawn while the Player stays in the Room. (Alternative: comes back after a time; adds a timer per Metatile.)
- **C5. At most 4 at once.** At most 4 Metatiles crumbling at the same time (a slot is a position and a timer: about 3 bytes each, 12 bytes); a 5th touch waits until a slot frees. A gone Metatile needs no slot: the Room's override state keeps it gone until the Room is left.
- **C6. Sound and look.** A `crumble` sound event at the first crack and a `crumble_fall` at the fall (optional, as the other game events). No falling debris Sprites in the first version.
- **C7. No switch.** The code is in every `--game` ROM; every `--game` pin moves once when it goes in.
## Risks found in the reads
- **RAM.** The Mage `--game` ROM is at its RAM floor (12 bytes free, `test_mage_build.py`). The 12 bytes of C5 must come from an overlay (a buffer idle while the Player plays) or from task 28.3 (work RAM in the battery RAM). 34.1 measures and decides with the user.
- **The gone Metatiles of a Room.** Keeping them gone until the Room is left needs a per-Room record of which Metatiles fell (a bit per crumbling Metatile of the Room). 34.1 sizes it against the override list (4 regions, 28 bytes) and may set a limit of crumbling Metatiles per Room (a Config_Error).
- **Vertical Rooms and streaming.** A Metatile that changes while off screen must come back as `gone` when streamed in again; the weak wall path (`gate_patch_b`, `stream.s`) does this for override regions, so crumbling uses the same path.
## Requirements and design text (old to new)
| File and item | Old | New |
|---|---|---|
| R67 (new), `requirements/09-mage-game-features.md` | none | **Requirement 67: Crumbling floors.** 1. THE Game_Config SHALL accept on a Metatile the optional `crumble` entry with `stages` (1 to 3 Metatile names), `frames` (8 to 255, default 30) and `gone` (a Metatile name, default the empty Metatile). 2. WHEN the Player is grounded on a crumbling Metatile that is whole, THE Engine SHALL start its crumble: show each stage in turn, and after `frames` frames replace it with `gone` in the collision and the Nametable together. 3. A started crumble SHALL run to the end whether or not the Player stays on it; only the Player starts one. 4. AT most 4 crumbles SHALL run at once; a touch while 4 run SHALL start when a slot frees. 5. WHEN a Room is entered, every crumbling Metatile of it SHALL be whole. 6. IF a name in `crumble` does not exist, `gone` is solid, or a Room has more crumbling Metatiles than the per-Room limit of the design, THEN THE Build_Tool SHALL emit a Config_Error naming the file, the field path and the limit. 7. THE `--game` ROM SHALL contain the crumbling code whether or not the config uses it (no compile-time switch). |
| R46 (audio events) | the event list | adds `crumble` and `crumble_fall` (optional) |
| glossary | none | **Crumbling_Metatile**: a Metatile that cracks when the Player stands on it and becomes `gone` a fixed time later, until the Room is entered again. |
| design 5.30 (new) | none | The crumble slots, the per-Room gone bits, the stage timing, the collision and Nametable change through the override path, the streaming rule, the RAM source. |
## Tasks (proposed, task 34 after task 33)
| Task | What |
|---|---|
| 34.1 | The spec text applied (after approval); the plan: the reads, the RAM source for the slots and the gone bits, the per-Room limit, the bank, the cycle cost |
| 34.2 | Build_Tool: the `crumble` entry, the Config_Errors of R67.6, the tables, the two sound events |
| 34.3 | Engine: the start test, the stages, the fall, the gone state through the override path, the Room entry reset; always in the `--game` ROM |
| 34.4 | The Mage: crumbling Metatile art (2 crack stages), a platform over a pit in a Mage Room, the sounds; the Mesen command |
| 34.5 | Group check |
