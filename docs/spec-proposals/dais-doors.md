# Dais doors: a spell cast on a dais unlocks a door for good
Status: APPROVED by the user (2027-01), the decisions D1 to D8 and the spec text of R66 as written. Task 33.1 applies the spec text to `.kiro/specs`; nothing there has been edited yet. Built as task 33, after the bank clean-up of task 32.
The user's order: the lightning spell can unlock special doors. If the Player stands on a dais on the same screen as the door (not necessarily next to it) and casts, the door is unlocked permanently.
The user's rule for this feature and every later one: **no switches**. No `-D DAIS`, no `dais_in_use`, no other compile-time flag chosen from the config. The dais code is in every `--game` ROM; the config decides what it does (no dais: an empty table, and the code does nothing).
## What exists that this builds on
| Piece | What it does now | Where |
|---|---|---|
| Ability_Gate | A Door or Doorway guarded by a gate stays locked until the Player holds the gate's Ability; a locked Door plays the blocked sound (R11.25) | `item.c` `gate_update`, `gate_blocked`; R10.11, R10.25 |
| Weak wall flags | A weak region is a gate override region with Ability id 16 + k; its bit rides the Ability_Mask, so the Save_Record keeps it (16 flags for the whole game) | `build_tool/nesbuild/weak.py` (`MAX_WEAK = 16`), `weak_a.s`, `item.c` `gate_fill`; R63 |
| The lightning strike | A ranged Weapon with `stuns` and a `burst` projectile centered on the mage | R64, design 5.27 |
## Decisions (recommended; the user may change any of them)
- **D1. Config.** A dais is an object in the Room's Tiled map (a rectangle) with the properties `opens` (the name of an Ability_Gate object in the same Room) and `by` (the name of a Weapon; default: the Weapon whose projectile `stuns`, the lightning strike). The gate named by `opens` has no Ability of its own: its lock is the dais's flag.
- **D2. Trigger.** On the frame the Weapon named in `by` fires (the cast is paid, Mana as usual), if the Player is grounded and the horizontal center of the Player_Hitbox lies inside the dais rectangle, the dais's flag is set. The strike's stun and effect happen as usual. A cast off the dais, in the air or with another Weapon does nothing to the door.
- **D3. Same screen.** The dais and its door must be in the same Room and inside one Playfield-wide window (16 Metatiles wide in a Horizontal Room, one Playfield high in a Vertical one), so the Player sees the door open. A Config_Error otherwise.
- **D4. The unlock.** The gate opens at once (the existing gate redraw: the door's Metatiles change as a weak wall's do), and the event `dais_unlock` plays a sound (a new sound event in `audio.yaml`). Optional `lit_to` on the dais: a Metatile name the dais's Metatiles change to when its flag is set, so a used dais looks used.
- **D5. Permanent.** The flag is a bit of the Ability_Mask, like a weak wall's, so a Room change keeps the door open and the Save_Record keeps it (saved at a Desk, the Mage's only save point, R59.5). The dais flags and the weak wall flags share the 16 bits; more than 16 in all is a Config_Error.
- **D6. Not for Boss seals.** A dais may not open a gate that seals a Boss Room (R32.2): a Config_Error.
- **D7. No switches.** The dais code is linked in every `--game` ROM. With no dais in the config the dais table has 0 entries. Every `--game` ROM pin moves once when the code goes in; other ROMs keep their bytes.
- **D8. Mana and soft-locks.** The cast costs its usual Mana (5 for the lightning strike). The Mage's play-test Mana (255, 1 a frame back) hides this; the release tuning (29.5) must keep a dais reachable with Mana to cast. Noted in 29.5, not a rule of the Engine.
## Requirements and design text (old to new)
| File and item | Old | New |
|---|---|---|
| R66 (new), `requirements/09-mage-game-features.md` | none | **Requirement 66: Dais doors.** 1. THE Game_Config SHALL accept in a Tiled_Map a dais object (a rectangle) with `opens` (an Ability_Gate object of the same Room) and optional `by` (a Weapon name; default the Weapon whose projectile `stuns`) and optional `lit_to` (a Metatile name). 2. WHEN the Weapon named in `by` fires while the Player is grounded and the horizontal center of the Player_Hitbox lies inside the dais rectangle, THE Engine SHALL set the dais's Saved_Flag, open the gate named in `opens` (update the Nametable as for a weak wall), change the dais's Metatiles to `lit_to` if given, and play the `dais_unlock` sound. 3. WHILE a dais's Saved_Flag is set, THE Engine SHALL load the Room with the gate open and the dais as `lit_to`. 4. THE Save_Record SHALL hold every dais's Saved_Flag, and a Continue SHALL restore them. 5. IF `opens` or `by` or `lit_to` names something that does not exist, the dais and its gate are not inside one Playfield-wide window, the gate seals a Boss Room, or the dais and weak wall flags together exceed 16, THEN THE Build_Tool SHALL emit a Config_Error naming the file, the field path and the limit. 6. THE `--game` ROM SHALL contain the dais code whether or not the config uses it (no compile-time switch); with no dais the dais table is empty. |
| R46 (audio events) | the event list | adds `dais_unlock` (optional, as the other game events) |
| glossary, `requirements/00-introduction-and-glossary.md` | none | **Dais**: a region of a Room that opens one Ability_Gate of the same screen for good when the Player casts the named Weapon while standing on it. |
| design 5.29 (new), `design/04-combat-enemies-bosses.md` or `05-progression-saves-presentation.md` | none | The dais table (per Room: rectangle, gate index, Weapon id, flag bit, `lit_to`), the test in the cast path, the flag as Ability id 16 + k shared with the weak walls, the gate redraw, the load rule. |
## Tasks (proposed, task 33 after task 32)
| Task | What |
|---|---|
| 33.1 | The spec text applied (after the user approves this file); the plan with the reads, the bank the code goes to (from task 32), the RAM and cycle cost |
| 33.2 | Build_Tool: the dais objects, the Config_Errors of R66.5, the table, the `dais_unlock` event; host tests with the exact error texts |
| 33.3 | Engine: the trigger, the flag, the gate and dais redraw, the Room load rule; always in the `--game` ROM |
| 33.4 | The Mage: a dais Metatile and its `lit_to`, a door that only a dais opens, the sound; harness tests; the Mesen command |
| 33.5 | Group check |
