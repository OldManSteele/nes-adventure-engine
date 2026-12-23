# Proposal: the Reference_Game slice of task 14.2 (`games/dust_and_iron`)
Status: BUILT in task 14.2. The user asked the orchestrator to take its own recommendations. No requirement, design or milestone text has changed. Each point can be reversed.
## 1. The slice project
`games/dust_and_iron`, built with `nesbuild build games/dust_and_iron --game`: one Area (Frontier Town) and 12 Rooms (street, store, stream, square, well, cache, desert, mine_entrance, mine_tunnel, powder, lockbox, boss). Pictures and maps are written by `build_tool/scripts/make_dust_and_iron.py` (byte-for-byte test). Environments are per Room (the map property `environment`), so one Area holds the desert drain and the dark mine.
## 2. Content
Abilities: Dynamite and Lasso (weapon unlocks), Canteen, Lantern and Red_Key (key items). Enemies: Patrol, Shooter, Sine_Flyer and an Armor_Level 2 Patrol that only the armor-piercing ammo hurts. Boss: the Bandit Chief. Weapons: pocketknife, Bowie knife (upgrade Item), lasso, dynamite_blast, rapid_fire, buckshot, armor_piercing_ammo. Double_Jump and Slide are not in the slice.
## 3. The arena's `pickup.c` is kept
The carried bullet of 11.3 asked to retire the arena's own pickups. The arena is a pinned probe ROM that many tests use; replacing its pickups would move its pin and rewrite those tests, and the game ROM already uses the general Items. `make_arena.py` is unchanged, so the arena pin does not move.
## 4. Engine changes (game ROM only, no other ROM moved)
- `item.c`: the Ability message and jingle are built under `GATES` or `GAME` (an Ability without a gate shows its message). The template and `games/game_env` now show the Canteen message; two `game_env` tests were adapted without loosening.
- `stream.s`, `item.c`: `_gate_redraw` moved to bank 8 under `GAME` (bank 0 overflowed by 105 bytes with two Ability_Gates).
- `item.c`: under `GAME`, `gate_update`, `ov_clear` and `gate_fill` use static variables and `item_room_load` skips the refill when the gate list already holds the Room. The New Game load of a gate Room went from 35,830 to 21,273 cycles.
## 5. Sprite cache slots (content rule)
`oam_build.s` caches Sprite_Definitions in 4 slots by (index in the sorted names) and 3. Two definitions of one Room in the same slot reload every pass (about 3,500 cycles). The slice names its sprites so that no Room has a collision (`test_dust_sprite_cache_slots.py`). Sprite definitions `vulture`/`muzzle` were chosen by a script. The Rattlesnake uses the vulture sprite.
## 6. Arrivals by content
Every Transition_Scroll arrival is at least 1,000 cycles under 29,780. Gate Rooms (`desert`, `mine_tunnel`, `boss`) are entered by Doors (Fade_Transition), and Items sit in Rooms entered by a Door where possible. Margins that are small: `mine_tunnel` by Door 29,738 and 29,760 (a black screen, no lag).
## 7. The H10 hardware item
`test_harness/hardware/checklist.md` has H10b for the slice ROM (the state, the Boss). The user runs it. The emulator tests cover the same values (`test_dust_save_game.py`).
## Decided
- Point 3 (the arena keeps its pickups, a deviation from the 11.3 bullet) was approved after task 14.2 ("go with all recommendations").
- The game ROM is tight (bank 2 has 8 bytes free, and a `hooks.c` copy of the slice fails to link, bank 2 over by 18 bytes); the options are the task 15 bullets.
- The play-test follow-ups after 14.2 (the knife, the title first, the HUD in gameplay only, the doors, the Boss box and music, the win condition, the colours, the features the game ROM refuses) are in docs/task-guides/task-14/14.2-slice.md; their decisions are in docs/spec-proposals/win-condition.md.
