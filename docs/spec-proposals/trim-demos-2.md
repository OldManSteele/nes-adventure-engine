# Proposal: stop supporting more old ROMs that another ROM already covers (task 29 trim, second pass)
Status: APPROVED by the user (2026-12: "retire redundant roms/tests and fix the rest"; "dust and iron is outdated too") and DONE in task 30.7 (notes docs/engineering-notes/task-30/30.7-migration.md). Retired to `unused/`: arena, dust_and_iron, hud_demo, hud_item, message_demo, sound_demo, hook_demo, boss_sprites. Kept against this proposal: anim_demo (the only ROM test of Tile_Animation), sprite_demo (the OAM builder core), slide_demo (the slide, which the mage uses), boss_world, tour_r1 to tour_r3 (the random tours of the working rules). No boss_game fixture: the Boss tests run on copies of games/game_hooks until the mage game has a Boss (task 29.4). Follows `trim-demos-29.md` and `trim-demos-29-sort.md` (part A done: 16 test files moved to `unused/tests/`).
## Overview
- The user's order (2026-12): do not run or support ROMs that are redundant; dust_and_iron is outdated.
- The first pass retired old-ROM tests only. Every project folder in `games/` is still there, and so are the tests that check features on those ROMs.
- This pass sorts every ROM kind (the `build` option) and every project by one question: does another ROM that stays already run the same feature?
- Measured (`junit-15a3.xml`, the last full run, 115.7 minutes in all): the test files that use only the projects in the Retire table add up to about 11 minutes, about 13 with `slide_demo`'s. The full-run time is mostly the five long tests of the spike ROM and the Engine (about 48 minutes) and `test_drift` (10 minutes); see "What does not shrink".
- The Engine keeps every build option (`-D ARENA`, the tour loop, `--hud` and the others). Only the projects, their tests, generators and recordings move to `unused/`.
## How a ROM is judged
A ROM stays when it (a) is a game the user plays or ships (`mage`, `template`, `mage_budget`), (b) is the only ROM that runs a feature the mage game or the Engine needs, or (c) is a probe ROM that reads and writes Engine RAM for unit tests (`combat_probe`, `boss_probe`, the world probe), which the game ROM cannot do. A ROM goes when every feature it runs is also run by a ROM that stays.
The game ROM (`--game`) is the flow ROM with the HUD, the combat world, the Bosses, Items, Ability gates, saves, the OAM builder, the sound events and jingles and the message popups. That is why the staged presentation ROMs are the first candidates.
## Retire (a project and the tests that use only it move to `unused/`)
| Project (ROM) | Files that use only it | Min | Covered by | Gap to close first |
|---|---|---|---|---|
| `dust_and_iron` (`--game`) | 13 (`test_dust_*_game`, `test_game_blast`, `test_game_hud_weapon`, `test_game_jingles`, `test_message_popup_dust`, `test_stun_boss`, `test_boss_sounds`, `test_hazard_rooms`) | 3.8 | `mage` and `template` (HUD, weapon change, blast, hazards, saves, mirrored Enemies, messages) | A game ROM with a Boss: the stun of a Boss, the Boss sounds, the win condition (`win: {boss}`), item and Ability jingles, an Ability gate in bank 8, belts and water. Proposed: one small new fixture `boss_game` (a copy of `template` with one Boss, a win, two jingles, a gate), as `fireball_world` and `freeze_world` were made. The pin of `dust_and_iron` in `test_saves_build.py` and its entry in `test_game_screens.py` go with it. |
| `arena` (`--arena`) | 16 (`test_arena_*`, `test_sound_arena`, `test_sprites_arena`) | 4.1 | `mage` and `template` (HUD, pickups, Enemies, shots, sound events, OAM builder); `sound_demo` (all 12 events) | The grapple and rope drawing (`test_arena_rope`, `test_arena_grapple_draw`), the melee swing drawing (`test_arena_fast_draw`), the dynamite (`test_arena_blast`) and Temporary_Weapons: no ROM that stays has a grapple or a melee Main_Weapon except `combat_world` (`test_grapple`). Proposed: move those few checks to `combat_world`, or retire them if you do not want the grapple and melee features supported. `drift_demo` is a copy of the arena and uses its code base: the Engine option `--arena` stays. |
| `hud_demo`, `hud_item` (`--hud`) | 5 + 0 (`test_hud_boot`, `test_hud_flash_icons`, `test_hud_meter`, `test_hud_name_health`, `test_hud_session`) | 0.8 | `template --game` and `mage` (`test_game_hud`, the mage HUD) | `test_hud_flash_icons` checks the Canteen, which the mage game removed: retire it. The Weapon_Meter (`test_hud_meter`) is run by `mage` (Mana bar, spell bar). |
| `sprite_demo`, `anim_demo` (`--sprites`, `--anim-tiles`) | 3 + 0 | 0.3 | The OAM builder runs in every game ROM; Tile animation runs in `mage` (`test_tile_animation_rom`) | `test_sprites_builder` (the builder core, R30.x) needs a ROM: move to `template --game`. |
| `boss_sprites` (`--boss-sprites`) | 4 (`test_sound_items`, `test_sound_items_build`, `test_group_presentation`, `test_sprites_boss_items`) | 0.8 | `boss_game` (sound hooks of Items, Abilities, Boss defeat; Boss and drop Sprites) | Needs `boss_game` first. |
| `message_demo` (`--message`) | 2 (`test_message_door`, `test_message_screen`) | 0.2 | `mage` and `boss_game` (Ability messages, popups) | The locked Door and the Message_Screen text: the mage has no locked Door yet; `boss_game` gets one. |
| `sound_demo` (`--sound`) | 1 (`test_sound_events`) | 0.3 | `mage` (`test_mage_sounds`) and `boss_game` for the events that the mage game has no use for (grapple, melee) | Grapple and melee events: only the arena and `sound_demo` run them. Keep `sound_demo` if you want those events supported. |
| `hook_demo` (`--hooks`) | 2 (`test_hooks`, `test_hook_overrun`) | 0.4 | `game_hooks` (a game ROM with Game_Hooks) | `test_hooks` checks the call sites in the tour, flow and physics code: run it on `game_hooks`. |
| `tour_r1`, `tour_r2`, `tour_r3` (`--tour`) | 1 (`test_tour_hazard`) | 0.1 | `tour` (the same code base) | Your call: they are the random tours that the working rules name as playable ROMs for Mesen. |
| `slide_demo` (`--sprites`) | 0 (6 shared files) | about 1.9 (`test_slide_demo`) | `drift_slide_demo` is a copy of `slide_demo` plus two belts | Run the slide tests on `drift_slide_demo` only. |
| `boss_world` (`--combat-world --boss-probe`) | 0 (7 shared files) | n/a | `boss_probe` (the same code base, probe ROM) and `combat_world` | Check the 7 shared files for a feature that only `boss_world` has. |
## Keep
- Game ROMs: `mage`, `template`, `mage_budget` and the small feature fixtures that exist in `games/`: `mana_world`, `study_world`, `unlit_world`, `gate_vworld`, `popup_world`, `game_areas`, `game_env`, `game_hooks`, `flow_sound`, `key_world`, `checkpoint_world`, `gate_world`. The fixtures that a generator writes at test time (`fireball_world`, `freeze_world`, `splash_world`, `weak_world`) are not folders of `games/` and are not touched.
- Probe ROMs: `combat_probe`, `boss_probe`, `combat_world`, the world probe, `hud_boss` (the Boss bar; move its one test to `boss_game` if you prefer).
- The tour (`tour`) and the playtest ROM of the template hub, and the spike and viewer ROMs (hardware checklist).
- The belts and slides: `drift_demo` (needs the arena code base), `drift_slide_demo`. The mage game uses both (user decision, `trim-demos-29.md`).
## What does not shrink
- `test_soak` (17.5 min), `test_vertical_room` (11.7), `test_horizontal_room` (10.7) and `test_determinism` (8.0) belong to the spike ROM and the Engine. A change of when they run is step 2 of `trim-demos-29.md`: not decided.
- `test_drift` (10.2 min) is one 8.4 minute random-play test of belts on `drift_demo` (the arena code base) and 1.4 minutes of its repeat. It does not go with the arena project. Proposed: move the random play to the mage ROM once the mage has belts, or run it only at 29.6.
- The real saving of this pass is about 9 to 12 minutes (the feature tests that stay and the new `boss_game` cost the rest), and fewer ROMs to rebuild and re-pin after every Engine change. The per-file minutes come from the last full run and will be re-read in the sort.
## Cost
- One new fixture, `boss_game`, built before dust_and_iron, `boss_sprites` and `message_demo` go.
- `test_game_screens.py` `GAME_PROJECTS`, the project lists of `test_determinism` and `test_layout`, the pins files and the pins in `test_saves_build.py` change.
- Feature checks that no ROM that stays can run (the grapple, the melee swing, the dynamite, Game_Hook call sites in the tour) are listed for your decision, not dropped.
- If an Engine build option breaks later (`--arena`, `--hud`, `--sound`), no test notices unless the feature tests above cover it. This was accepted for the arena and the tour in the first pass.
## Work if approved
1. Per file sort of the shared test files (the 7 of dust_and_iron, the 11 of the arena, the 8 each of `hud_demo` and `sprite_demo`, the 7 of `boss_world`, the 6 of `slide_demo`): file, minutes, ROM that keeps it, what moves. The user gets the list before anything moves.
2. Build `boss_game` and move the dust_and_iron, `boss_sprites` and `message_demo` tests that need a Boss, a win or a jingle onto it.
3. Move the retired projects, their generators and recordings, and the tests that use only them, to `unused/` (not deleted).
4. Update `GAME_PROJECTS`, the project lists, the pins; note the retirement in the Verify lines of the finished tasks (a note, not a rewrite).
## Decisions for the user
1. Retire `dust_and_iron` and build the small `boss_game` in its place?
2. Retire the arena project, and keep or drop the grapple, melee swing and dynamite checks?
3. Keep `sound_demo` for the grapple and melee events, or drop those events' tests?
4. Retire `tour_r1` to `tour_r3` (they are the random tours named in the working rules), or keep one?
5. The hud, sprite, anim, boss_sprites, message, hook demos and `slide_demo`: retire as listed?
