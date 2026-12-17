# Task 13: Presentation
## Overview
- Tasks 13.1, 13.3, 13.4, 13.5, 13.6, 13.7, 13.8 and 13.9 are done. Task 13.2 was removed.
- The HUD shows Health, the Weapon_Meter, the icons of the Abilities and a message line.
- Every moving picture is drawn by one OAM builder with a Sprite_Budget for each category.
- `audio.yaml` decides which sound plays for each game event.
- Every text goes through one character map.
- A game can run its own C functions at nine events of the Engine.
- Each Area has its own tileset.
- Task 13.9 ran all of it together for 3,600 frames with no lag.
## Description
Task 13 gives the game what the Player sees and hears. The guides are:
- [13.1 HUD](13.1-hud.md): the checks and data of the HUD in the Build_Tool, then the Health bar, the Weapon_Meter, its flash and the icons, and the message line.
- [13.3 Sprites](13.3-sprites.md): the OAM builder, the Sprite_Budget and the demo ROMs `sprite_demo` and `boss_sprites`.
- [13.4 Audio](13.4-audio.md): sound events, priorities, jingles and the low-health sound.
- [13.5 Text](13.5-text.md): the character map, `strings` and `hud_messages`, and the Title_Safe_Area limit.
- [13.6 Hooks](13.6-hooks.md): nine events with your own C functions, and the demo ROM `hook_demo`.
- [13.7 Overscan ROM](13.7-overscan-rom.md): the test ROM that shows how much a television hides.
- [13.8 CHR banks](13.8-chr-banks.md): the tileset of each Area, changed while the screen is black.
- [13.9 Group check: presentation](13.9-group-check.md): all the tests together and one full-feature recording.
Terms are explained in the [task 10 glossary](../task-10/glossary.md).
| Sub-task | Status |
|---|---|
| 13.1 | Done |
| 13.2 | Removed |
| 13.3 | Done |
| 13.4 | Done |
| 13.5 | Done |
| 13.6 | Done |
| 13.7 | Done |
| 13.8 | Done |
| 13.9 | Done |
