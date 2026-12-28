# Proposal: stop supporting old demo ROMs to shorten the full suite (task 29)

Status: proposal, nothing changed. Needs the user's approval before any file moves (working rules: no test is removed, skipped or loosened without it).

## Overview

- The last full run (`build/ci-logs/ci-15a3.log`, junit-15a3.xml) took 115.7 minutes for 4,399 tests.
- Retiring the old ROMs of dust_and_iron, arena and tour saves at most about 21 minutes.
- The five largest items (about 48 minutes) belong to the spike ROM and the Engine, not to a demo. Only a change in when they run reduces them (step 2).

## User decisions (this revision)

- The mage game uses belts and slides: drift and slide stay, with their tests.
- No Engine feature is removed. The goal is to stop supporting old ROMs, not old features.

## Measured time by family (junit-15a3.xml)

| Family | Test files | Minutes | Projects | Plan |
|---|---|---|---|---|
| dust_and_iron | about 18 `test_dust_*` files, `test_message_popup_dust`, `test_group_presentation` | 10.4 | `dust_and_iron` | retire old-ROM tests |
| arena | 20 `test_arena_*` files, `test_sound_arena`, `test_sprites_arena` | 6.8 | `arena` | retire old-ROM tests |
| tour | `test_tour_*`, `test_random_tour_session`, `test_viewer_*` | 3.7 | `tour`, `tour_r1` to `tour_r3` | retire old-ROM tests |
| drift and slide | `test_drift` (10.2), `test_drift_build`, `test_slide*` | 11.6 | `drift_demo`, `drift_slide_demo`, `slide_demo` | keep (mage uses them) |
| Spike ROM and Engine | `test_soak` 17.5, `test_vertical_room` 11.7, `test_horizontal_room` 10.7, `test_determinism` 8.0 | 47.9 | `build_spike` | change when they run |

## Steps

1. **Retire the old ROMs of dust_and_iron, arena and tour (about 21 min at most).** Retire what checks an old ROM: pins of its bytes, whole-game recordings and their two-replay hash checks, its screenshots and its lag measurements. Keep what checks a feature.
   - Before moving anything, sort every `test_dust_*`, `test_arena_*`, `test_tour_*`, `test_random_tour_*` and `test_viewer_*` file into "old ROM" or "feature". A feature test whose only ROM is a retiring one gets a small fixture project (as `fireball_world` and `freeze_world` did), so the feature stays tested.
   - `test_dust_grey_game` also builds `popup_world`; it moves to `popup_world` or retires.
   - The real saving is less than 21 min by the feature tests that stay. The sort gives the figure.
2. **Change when the long tests run (about 48 min, no test removed).** Run the room, soak and determinism tests only at 29.6, not in each full run. Decision for the user.
3. **Cut `test_game_screens` (about 0.6 min)** as projects retire (`dust_and_iron` is in its list).
4. **Short loop during 29.x.** Run `-k "mage or mana or freeze or fireball or spell or study or levitate or unlit or gate_vworld"` with `--timeout`. No file changes.

## Keep

Everything the mage game uses and every small feature fixture: `template`, `mage`, `mage_budget`, `fireball_world`, `freeze_world`, `spell_world`, `mana_world`, `study_world`, `levitate_world`, `unlit_world`, `gate_vworld`, `popup_world`, `game_areas`, `game_env`, `game_hooks`, `flow_sound`, `drift_demo`, `drift_slide_demo`, `slide_demo`, and the `boss_*`, `combat_*`, `hud_*`, `checkpoint_world`, `key_world`, `gate_world`, `sprite_demo`, `sound_demo`, `hook_demo`, `message_demo`, `anim_demo` fixtures. No second pass on these.

## Engine code

Nothing is removed. The arena (`-D ARENA`) and the tour loop stay in the Engine as build options. Their ROMs are no longer pinned or played back, so a later Engine change cannot break a pin that is gone.
One consequence to accept: if the arena or tour option breaks later, no test notices, unless the feature tests cover it.

## Work if approved

1. Sort the test files (step 1) and give the user the list: each file, old ROM or feature, minutes, what happens to it.
2. Move the old-ROM tests, project folders, generators and recordings to `unused/` (not deleted).
3. Update `GAME_PROJECTS` in `test_game_screens.py`, the project lists in `test_determinism` and `test_layout`, and the pins file.
4. Edit the spec: Definition of done and the retired tasks' Verify lines get a note, not a rewrite.
5. Confirm every kept ROM is byte-identical (no pin moves), and report the new test count, the long-test list and the new run time.

## Decisions for the user

1. Approve the sort in step 1 (nothing moves until the user sees the list).
2. Step 2: run the room, soak and determinism tests only at 29.6, yes or no.
