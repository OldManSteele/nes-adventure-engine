# Sort of the dust, arena and tour test files (task 29 trim)

Status: A done on the user's approval (B kept, `test_arena_cycles` kept). Moved, not deleted, to `unused/tests/`: 11 files from `test_harness/tests` and 5 from `build_tool/tests`. `test_tour_session` stays because `test_tour_audio` imports it. `test_dust_rooms_game` and `test_dust_and_iron_passages` were only named in comments of kept tests, so they moved. Lua scripts, recordings and projects stay in place. Collection: 4,674 tests, no errors. Minutes come from junit-15a3.xml (setup time included). The sort reads each file's first docstring and the projects it names. I did not read every test, so the "feature" column is a judgement the user can overrule.

## A. Retire: the test checks an old ROM, a recording of it or a measurement (about 11.5 min)

| File | Min | Why it is old-ROM only |
|---|---|---|
| test_dust_scroll_lag_measure | 2.8 | A measurement on dust_and_iron; it asserts nothing about the lag |
| test_dust_arrivals_game | 1.2 | Arrival cost of dust_and_iron's own Doorways |
| test_dust_combined_game | 0.5 | One scenario of the slice ROM |
| test_dust_sprites_full_game | 0.3 | A recording of the slice ROM |
| test_dust_and_iron_song_limits | 0.4 | Song limits of dust_and_iron's tracks |
| test_dust_and_iron_rom, test_dust_and_iron_build, test_dust_and_iron_passages, test_dust_sprite_cache_slots | 0.5 | Smoke and layout tests of the slice |
| test_dust_rooms_game, test_dust_boss_game, test_check_slice | 0.5 | The slice's own Rooms, Bandit Chief and R50.3 check |
| test_arena_session | 1.1 | Recorded session of the arena ROM |
| test_arena_fight | 1.3 | 5-minute scripted fight in the arena ROM |
| test_arena_cycles | 0.4 | Lag allowance of the arena ROM (task 10.8 still carries this; see note 2) |
| test_tour_session | 0.6 | Recorded session of the tour ROM |
| test_random_tour_session, test_random_tour | 1.9 | Recordings of tour_r1 to tour_r3 |

## B. Features that only dust_and_iron or the arena can run today (about 9 min)

These test a feature in a ROM that is going away. Retiring them leaves the feature untested until a fixture exists. Proposal: keep them running, on the old project, until the mage game covers the same feature (the user decides per row).

| File | Min | Feature | Other ROM that could carry it |
|---|---|---|---|
| test_dust_grey_game | 1.1 | Palette around an Item pickup | `popup_world`, `mage` (it already has Items) |
| test_message_popup_dust | 0.9 | Item and Ability popups with real messages | `mage` |
| test_dust_hazard_game | 0.8 | Hazards and the Bottomless_Pit in the game ROM | none; needs a fixture |
| test_dust_items_game | 0.6 | Belt, water, weapons | `drift_demo` for the belt; the rest none |
| test_dust_save_game | 0.6 | Save and Continue in the game ROM | `checkpoint_world` covers part |
| test_game_jingles, test_game_hud, test_game_hud_weapon, test_game_blast | 0.9 | Jingles, the HUD band, weapon change, explosion in a game ROM | `template` for the HUD |
| test_dust_gate_game, test_dust_win_game, test_dust_enemy_oam_game | 0.3 | Ability gate in bank 8, win text, mirrored Enemies | none; need a fixture |
| test_arena_audio, test_sound_arena | 2.4 | Music and sound events in combat | `sound_demo`, `flow_sound` |
| the other 13 `test_arena_*` files | about 1.2 | Draw, pickups, shots, rope, blast, HUD of the combat code | `combat_world` partly |

## C. Keep: the tour is a code base other demos use

`test_tour_boot`, `test_tour_loop`, `test_tour_build`, `test_tour_hazard`, `test_tour_audio`, `test_viewer_tour` and `test_viewer_rom` test the tour loop, which the sprite, HUD, sound, message and slide demos are built on. Keep the `games/tour` project. Only its recording (A) goes.

## Notes

1. The real saving of step 1 is about 11.5 min, not the 21 min of the family totals. Another 9 min (B) moves only when a fixture replaces the dust_and_iron or arena ROM.
2. `test_arena_cycles` carries the lag allowance of the combat code (the 10.8 notes). Retiring it ends the check that the cap Room does not lag. Keep it if the user wants that check, which costs 0.4 min.
3. `test_game_screens` keeps `dust_and_iron` while any B row remains.
4. After A, the full run is about 104 min. With the long tests (step 2) only at 29.6, it is about 56 min.

## Decisions for the user

1. Approve A (retire the 11.5 min).
2. For B, choose: (i) keep all, (ii) build one small fixture (hazards, gate, win, Enemy mirroring) and then retire the rest, (iii) retire all and accept the gap.
3. Keep or retire `test_arena_cycles`.
