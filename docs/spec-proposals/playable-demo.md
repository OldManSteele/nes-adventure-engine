# Proposal: a playable stand-in demo at the end of task 8 (not applied)

Status: questions answered by the user on 2026-12-04, applied to tasks.md on 2026-12-04 as task 8.7 (group check now 8.8). Answers: (1) the stand-in box is acceptable (no `hero.png` drawing before 13.3); (2) B does nothing in the demo; (3) hub Room only, no vertical-Room mode. Apply it in the next session before starting task 8.

## 1. The gap

Task 8 builds the Player's collision, movement, jumping, state machine, extra jumps, damage and Knockback, and its tests (8.1 to 8.7). It has no picture of its own. The Player is drawn from the `sprite_table` only in task 13.3 (the OAM builder), the Camera is task 9.1, and the Doorway and Door triggers are task 9.1. The view-only ROM of task 7.9 shows the template Rooms but has no Player. At the end of task 8 the movement is verified by harness tests only, and nobody can feel it on a screen or on the cartridge.

## 2. What the demo is

A build option `-D PLAYTEST` of the same Engine sources, in the style of `-D VIEWER` (task 7.9) and the spike demo (task 4.5). Built by `nesbuild build games/template --playtest` or an equivalent documented command, from the same template, through the same six stages.

* It loads the Non_Scrolling Room of the template (`hub`, Room 2) with the Room loader of 7.9, which fits on one screen, so no Camera is needed.
* The Player is a stand-in: a box made of sprite tiles with the size of the Player_Hitbox (default 16 by 32), drawn directly into the OAM shadow buffer at the Player_Position. It is not the `hero.png` frame, because the sprite drawing is task 13.3. The box is clearly marked as a stand-in in the guide.
* The d-pad moves, A jumps (with Coyote_Time, Jump_Buffer, variable jump height, extra jumps when the Ability_Mask has them), down plus A drops through a platform, B has no effect yet, START pauses.
* All movement uses the real code of task 8 (Collision_System, Physics_Step, Player state machine) with the values of the template's `physics.yaml`.
* The HUD text line shows the Player_State, and the position and vertical velocity as numbers, so a phone video shows what happened. The HUD stripes stay as in the viewer.
* Damage and Knockback (8.5): a hazard Metatile in the Room hurts the Player, with Knockback and invincibility flicker, and Health is shown on the HUD line. Death shows the state `dead` and a reset by SELECT (no lives, no Ready_Screen yet: that is task 12.4).
* No Enemies, weapons, Items, saves, music, Camera or Room transitions.

## 3. What the template Room needs

The `hub` Room must offer something to collide with: a floor, two walls, a few platforms at different heights (one close enough to need a jump, one reachable only from another platform), a Drop_Through platform, a ceiling block to bump the head on, a one-Metatile gap to test corner landing, and a hazard Metatile. The generator `build_tool/scripts/make_template.py` (7.9) already writes the Rooms; extend it for `hub`, and keep the Room legal under R10.22 and R10.23. If `metatiles.yaml` has no hazard Metatile, add one (collision type hazard, palette 0 to 2).

## 4. Proposed task (tasks.md)

New task 8.7 after 8.6. The old 8.7 group check becomes 8.8 and its guide path `docs/engineering-notes/task-08/8.8-.md`.

```
  - [ ] 8.7 Build a playable stand-in demo in the template's hub Room (needs 8.2 to 8.5 and 7.9)
    - Add the build option `-D PLAYTEST` (same sources as the harness build, the viewer and the spike demo, which stay byte-for-byte unchanged): load the hub Room with the Room loader of 7.9, draw the Player as a stand-in box of sprite tiles of the size of the Player_Hitbox at the Player_Position, run one Physics_Step per frame with the Collision_System, the state machine and the physics values of the template, read the controller (d-pad, A, down plus A, START pause, SELECT reset)
    - Show the Player_State, Health, position and vertical velocity in the HUD text line (tile row 2, font of the HUD bank), inside the HUD_Safe_Area (R45.24)
    - Extend the template generator so that the hub Room has a floor, two walls, platforms at three heights, a Drop_Through platform, a ceiling block, a one-Metatile gap and a hazard Metatile; keep the build free of warnings
    - Verify: A harness test replays a recorded input session (walk to a wall, jump onto each platform, drop through, bump the ceiling, land on the corner of the gap, touch the hazard, die and reset) twice and compares per-frame position and state hashes (P21) and the expected positions at marked frames; a test checks the PLAYTEST ROM is byte-identical on two builds and the spike and demo hashes are unchanged; the user plays the ROM in Mesen and on the cartridge and checks that walking, the jump height (38.25 pixels Full_Jump and 20.25 pixels Tap_Jump with the template values) and the platform behavior feel right
    - Docs: docs/task-guides/task-08/8.7-.md (commands for Mesen and for the SD card, a table of controls, what to try in the Room)
    - _Requirements: R16.1 to R16.20, R17.1 to R17.17, R18.1, R19.1 to R19.4, R22.1 to R22.13, R9.21_
    - _Design: 5.2, 5.4, 5.15_
```

## 5. Risks and open points

* The stand-in sprite needs CHR tiles for the box. Reserve them in the Shared_Sprite_Bank by a PLAYTEST-only table, or draw the box with the tiles of `hero.png` that already sit in the shared bank (9 shared Tiles today). Decide at the start of 8.7.
* The OAM shadow buffer and the DMA exist in the spike. Only the stand-in drawing is new, so 13.3 can replace it later with the real sprite_table drawing.
* If the Physics_Step does not fit the NMI-safe frame budget with the Room loader and the HUD text, record the cycles in the guide and compare them with the budget (cpu-budget.md).
* A Camera is not included. The horizontal and vertical Rooms become playable at task 9.1, and the demo can then be extended by changing which Room it loads.

## 6. Questions for the user

1. Is the stand-in box acceptable, or do you want the real `hero.png` frame drawn with a minimal drawing routine (a small part of 13.3 pulled forward)?
2. Should B do anything in the demo (for example nothing, or toggle showing the hitbox)?
3. Should the demo also have a mode that loads Room 1 (the vertical Room) with a fixed, non-following Camera, or stay with the hub Room only?
