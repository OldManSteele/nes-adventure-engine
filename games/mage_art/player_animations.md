# Player animations of games/mage

Sprite_Definition `fire_wizard` (was `hero`, renamed for its OAM cache slot, see below): 16 x 32 pixels per frame (2 x 4 tiles), 11 frames in `games/mage/graphics/hero.png`, sprite palette 0 (dark blue, light blue, skin). Made by `games/mage_art/make_hero_sheet.py` from `games/mage_art/mage.png`. The labelled sheet is `games/mage_art/hero_frames.png`. The old 16 x 24 sheet is kept as `games/mage_art/hero_original_16x24.png`. Animations are defined in `games/mage/config/sprites.yaml`. Left-facing is a horizontal flip of the same frames.

## Frames

| Frame | Name | Art |
|---|---|---|
| 0 | idle | Your drawing (final, unless you redraw it) |
| 1 | walk A | Placeholder: body 1 row lower, head 2 rows lower, left foot back 2, right foot forward 1 |
| 2 | walk B | Placeholder: head 1 row lower, left foot lifted and forward, right foot under the body |
| 3 | fallen | Placeholder: the mage squashed to a quarter of its height |
| 4 | climb | Placeholder: the face turned dark (back of the head) |
| 5 | jump | Placeholder: feet tucked up 2 rows |
| 6 | fall | Placeholder: legs spread wide, hand up 1 row |
| 7 | land | Placeholder: the same pose as walk A (a crouch). It reuses walk A's tiles, because the 64-tile shared sprite bank had no room for a separate crouch |
| 8 | attack | Placeholder: casting hand raised 3 rows, head leaning forward 1 column |
| 9 | hurt | Placeholder: head knocked down 3 rows and forward, legs apart |
| 10 | slide | Placeholder: the whole mage squashed into the bottom 12 rows (the slide hitbox is 12 pixels tall) |

## Animations

| Animation | Plays when | Steps (frame x ticks) | Loops |
|---|---|---|---|
| idle | GROUNDED, not moving. Also FROZEN, IN_TRANSITION and the two reserved states | 0 x 30 | yes |
| walk | GROUNDED, moving | 1 x 6, 0 x 6, 2 x 6, 0 x 6 | yes |
| jump | AIRBORNE and rising | 5 x 255 | no, holds frame 5 |
| fall | AIRBORNE and falling. Also the Levitate hover | 6 x 255 | yes |
| land | GROUNDED right after a fall (R16.9) | 7 x 4, 0 x 2 | no, holds frame 0 |
| climb | CLIMBING on a ladder | 4 x 255 (the engine mirrors it every 8 pixels climbed) | yes |
| hurt | KNOCKED_BACK | 9 x 255 | yes |
| death | DEAD, the 60-frame death sequence | 3 x 60 | no, holds frame 3 |
| attack | For 8 frames after any spell is cast (the cast pose), standing or in the air. Also while a melee Swing lasts (the mage has none) | 8 x 8 | yes |
| slide | SLIDING | 10 x 60 | yes |

`swing` and `telegraph` are for weapons and enemies, not the Player, so the mage defines neither.

## The slide

Down + Left or Right + B while standing. 16 frames at 2.5 pixels a frame (40 pixels), hitbox 10 x 12 (bottom edge kept), no attack during it. It continues under a low ceiling until the mage can stand. The mage has it from the start (`starting_state.yaml`, Ability `Slide`, id 1, message `msg.slide`). Down + B without a direction casts as before.

## Hitbox and position

The standing hitbox is unchanged (10 x 22, offset 3, 2). The 32-pixel frame is drawn 8 pixels higher (`origin_y: 8`), so the feet, the physics and every Entry_Position are where they were. The head now reaches 8 pixels above the old head.

## Engine and Build_Tool changes

Every new flag is on only in the --game ROM of games/mage. The four other ROMs that were checked (mage_budget --game, game_hooks --game, sprite_demo --sprites, slide_demo --sprites) are byte-identical, and the drift build pins pass.

- `engine/src/oam_build.s`, `-D CAST_POSE`: the Player plays `attack` while the shared fire timer `wpn_since_shot` is below 8 (the 8 frames after a shot). It is on when the Player sprite defines `attack` (`build.py cast_pose_in_use`).
- `engine/src/game.c`, under `SLIDE`: `ph_slide_ok` is set from the Ability_Mask each frame, as Levitate does. Before this, the slide only worked in the tour and playtest ROMs.
- `engine/src/combat.s`, `-D NOMELEE`: no Melee_Hitbox and no `swing_step` (a bare `rts`). The slide's code did not fit code bank 0 (227 bytes over). This flag frees the space and is on for a --game ROM with a slide and no melee Weapon (`build.py nomelee_in_use`).
- `build_tool/nesbuild/build.py` and `rom.py`: the two new flags.

## Config changes

- `config/areas.yaml`: sprite palette 0 is `[2, 34, 54]` in both Areas.
- `config/sprites.yaml`: the Player sprite (`fire_wizard`, 11 frames, origin_y 8, all Animations). The arcane missile moved to palette 3 (blue, light blue, white), because palette 0 no longer has white.
- `config/game.yaml`: `player_sprite: fire_wizard`. The name sorts after `fire_spirit` (index 3: OAM cache slot 3, with the heart only, see `fire_warlock` in config/sprites.yaml). Before: the name sorted between `fire_spirit` and `fireball_shot`, so the Player had OAM cache slot 2 to itself apart from `heart`. As `hero` it shared that slot with `fireball_shot`. With the 16 x 32 frames, each reload while a fireball flew cost lag (23 lag frames in the splash scene, against 1 now).
- `config/abilities.yaml`, `starting_state.yaml`, `text.yaml`: the Slide.

## Tests

Passed:
- `build_tool/tests`: test_mage_build (pins updated: plain 7eadb16b, game 246d2dec; the starting abilities line now includes Slide), test_slide_build, test_rom_build, test_weapons, test_drift_build.
- `test_harness/tests`: all test_mage_* except test_mage_budget, plus test_game_screens, test_slide, test_slide_demo.
- test_mage_studies: the menu check now compares against the generated `STUDY_TEXT_SAVE` id instead of the literal 4. The new string `msg.slide` moved the id to 5.

RAM floor: the slide's state takes 4 bytes, so the game ROM has 12 free bytes of RAM instead of 16. You approved lowering the floor to 12. The test is now `test_the_ram_leaves_12_bytes_and_zero_page_leaves_2`, and it passes.

Headless checks (`games/mage_art/check_cast_slide.py`): casting shows the cast pose for 8 frames and then idle. Down + Right + B slides for 16 frames (state 10) and fires no shot.
