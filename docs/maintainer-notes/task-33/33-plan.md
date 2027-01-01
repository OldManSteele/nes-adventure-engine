# Task 33 plan: dais doors
Status: plan only, no code changed. Format copied from `docs/maintainer-notes/task-31/31.1-plan.md`. Decisions D1 to D8 and the spec text of R66: `docs/spec-proposals/dais-doors.md`.
## What the reads showed
| Finding | Where |
|---|---|
| A locked Door or Doorway is an Ability_Gate; a locked Door plays the blocked sound | R10.11, R10.25; `engine/src/item.c` `gate_update`, `gate_blocked` |
| Weak walls: a gate override region with Ability id 16 + k; its bit is in the Ability_Mask and the Save_Record; at most 16 in the game | `build_tool/nesbuild/weak.py` (`MAX_WEAK = 16`, R63.5); `engine/src/weak_a.s`; `item.c` `gate_fill` |
| The lightning strike is a ranged Weapon with `stuns` and a `burst` projectile centered on the mage; the game loop sees the cast as `combat_frame(...) == WF_SHOT` | R64, design 5.27; `engine/src/game.c` 429 to 442 |
| The Mage's weak Metatile is `cracked` (`by: fireball`); its regions in the maps use some of the 16 flags (33.1 counts them: the flags left are the room for daises) | `games/mage/config/metatiles.yaml` 14 |
## Plan
1. **33.1** The spec text applied after the user's approval; a detailed plan with the reads of the gate and weak code, the bank for the dais code (at least 700 bytes free after 32.3), the RAM (none expected: the flags ride the Ability_Mask) and the cycle cost (one test per cast frame, none on other frames).
2. **33.2** Build_Tool: `rooms.py` / `tiledload.py` read the dais objects; a new `dais.py` checks R66.5 and writes the table; the gate named in `opens` gets Ability id 16 + k; `audio_events.py` adds `dais_unlock`.
3. **33.3** Engine: the test in the cast path (grounded, center in the rectangle, the Weapon id), the flag, the gate redraw as for a weak wall, `lit_to`, the sound; the Room load rule. No `-D` flag.
4. **33.4** Mage: the dais art (`games/mage_art/make_mage_art.py`), a Room with a dais and its door, the sound; tests and screenshots; the Mesen command.
5. **33.5** Group check.
## Tests and pins
- **New:** host tests of every Config_Error of R66.5 with the exact text and a passing fixture at each limit; harness tests of the unlock, the misses (off the dais, in the air, another Weapon), the door after a Room change, a save and a Continue, the blocked sound before, no lag frame.
- **Move on purpose:** every `--game` pin once (the dais code is always linked), the Mage pins again in 33.4 (content).
- **Must hold:** every ROM that is not `--game`.
## Decisions
D1 to D8 of the proposal and the spec text of R66, approved by the user (2027-01).
## Not done here
Any code, any spec edit, any ROM build.
