# Proposal: a view-only ROM from the template (not applied)

Status: APPLIED on 2026-12-04 as task 7.9 (group check now 7.10). The user's decisions: the ROM starts in Room 0, tours Rooms 0, 1 and 2 and returns to Room 0; the Camera trigger (the Camera scrolls to the end of the Room, then a Direct_Load of the next Room; a Non_Scrolling Room stays 300 frames); the Room index in the HUD; three Rooms in the template. Real transitions (9.2, 9.3) do not exist at 7.9, so the tour uses hard cuts.

## 1. The gap

Task 6 reads and validates a Game_Project. Task 7 turns it into tables (Room blobs, CHR, palettes, banks). Task 8 and 9 build the Player and the Room runtime. No task wires these parts into one build that ends in a `.nes` file: the command of 6.1 stops after `load` and prints "no ROM written". R2.3 and R2.4 (compile with cc65, write one iNES ROM, byte-identical on a second run) are therefore first met late, probably at task 9 or 12.

A view-only ROM closes the gap early. It shows the designer's Rooms on a screen, with no Player, Enemies or physics.

## 2. What the view-only ROM does

* Boots on the NES (mapper 4) and shows the first Room of the template with its Metatiles, the Area palettes and the HUD_Band (stripes, and the Room index as text).
* The d-pad moves the Camera along the Room's Scroll_Axis (left and right in a Horizontal_Scrolling Room, up and down in a Vertical_Scrolling Room; a Non_Scrolling Room does not move), using the existing Streaming and the Vertical ring of the spike.
* SELECT shows the next Room, START shows the previous one. Rooms are numbered by the Room index (R5.8).
* No Player, no Enemies, no collision, no physics, no sound. Objects in the map (Doorways, Doors, placements) are not drawn.
* It is built from the same sources with a build option (`-D VIEWER`), as the demo is (task 4.5), so the harness build and the demo are unchanged.

## 3. Proposed task (tasks.md)

New task 7.9 after the pipeline stages. The old 7.9 group check becomes 7.10.

```
  - [ ] 7.9 Build a view-only ROM from the template (needs 7.2, 7.3, 7.4 and 7.6)
    - Add the stages pipeline, compile, link and rom to the build command of 6.1 (R2.3, R2.6): run the Content_Pipeline stages of 7.1 to 7.6, compile the Engine and the generated files with cc65, link with the MMC3 configuration of 1.2, and write one iNES file to `build/<project>/<name>.nes`; a failing stage stops the build, names the stage and writes no ROM
    - Add the build option `-D VIEWER`: boot, load a Room from the Room blob (Room_Header and Metatile_Map through the bank packer's tables), draw it with the existing Streaming builders and the Area palettes, move the Camera with the d-pad along the Scroll_Axis, SELECT and START step through the Rooms, and show the Room index in the HUD_Band; no Player, Enemy, collision or sound
    - Give `games/template` three Rooms, one of each Room_Type, connected through the Non_Scrolling Room (a Horizontal_Scrolling Room, a Vertical_Scrolling Room and one Non_Scrolling Room), one Area with a small tileset PNG and the palettes of `areas.yaml`
    - Keep the Room loader small and reusable: 9.1 extends it with the Camera rules and the Doorway and Door triggers
    - Verify: A host test builds the template twice and compares the SHA-256 of the two ROMs (R2.4); a failing stage leaves no ROM; a harness test (headless Mesen) dumps the nametables for the first screen and the last screen of each Room and compares them with the Metatile_Map rendered by a Python reference through the Metatile_Table (the same method as the spike's Room tests), and checks the palettes against `areas.yaml`; the build for a second Game_Project (a copy of the template with other Room sizes) works with no Engine source change (R1.3, R2.5); the user runs the ROM in Mesen and on the cartridge and checks the Rooms by eye.
    - Docs: docs/task-guides/task-07/7.9-.md (include the commands for the emulator and for the flash cartridge)
    - _Requirements: R1.3, R2.2 (first part), R2.3 to R2.6, R5.4, R5.5, R9.1_
    - _Design: 2.2, 2.4, 2.3_
```

## 4. Other changes

* Task 9.1 gets the line "Extend the Room loader of 7.9 with the Camera rules and the Doorway and Door triggers".
* Tasks, guides and notes that name 7.9 as the group check change to 7.10 (the path `docs/engineering-notes/task-07/7.9-.md` of the group check becomes `7.10-.md`).
* Requirements and design: no change. R2.2 (a template that boots to a playable Room) is met in two steps, view-only at 7.9 and playable at task 9.
* The template needs a tileset, so the loader of 6.2 and the sample `maps/start.json` change: the sample Room becomes the Horizontal_Scrolling Room of the template, and its Doorways get partners in the other two Rooms (the checks of 7.2 need them anyway).

## 5. Risks and open points

* The Room loader must read from banked ROM, while the spike reads Rooms generated in C. This is the main engine work of 7.9 and may need its own measurements of cycles and RAM against `ram-budget.md`.
* The font for the Room index comes from the HUD bank (R45.12). The template needs a font PNG with it. If that makes the task too large, the Room index can be left out, and the stripes alone identify the HUD.
* The template Rooms are small (a few screens). Room sizes at the limits are tested by the tests of 7.2, not by 7.9.
* The ROM is for viewing and is not part of the game: it should not be copied into a release.

## 6. Questions

1. Should SELECT and START step through the Rooms, or only the first Room be shown?
2. Is the HUD Room index worth the font work in this task, or should it wait for task 13?
3. Do you want the three Rooms in the template (one of each type), or only the horizontal one?
