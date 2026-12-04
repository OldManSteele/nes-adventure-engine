# Proposal: overscan and the HUD safe area (not applied)

Status: draft for the user's approval. Nothing in `.kiro/specs/` has been changed.

## 1. Findings

The hardware test on 2026-12-04 (Magnavox CRT, composite) showed the first HUD text row clipped and the top stripe row hidden, with some loss at the right and bottom. NESdev research (https://www.nesdev.org/wiki/Overscan and a NESdev forum thread on the render area) gives these figures, paraphrased:

* The PPU draws 256 by 240 pixels. Emulators and many TVs show the middle 256 by 224 (8 lines hidden at the top and bottom).
* A bad case that TVs made since the 1980s respect: hidden left 8, right 8, top 16, bottom 11 pixels.
* Measured CRTs hide 12 to 15 lines at the top and 8 to 11 at the bottom, more at the corners than at the centre.
* Nintendo's own planning sheets used a conservative title-safe area of 224 by 192 pixels (24 lines at the top and bottom, 16 pixels at the left and right).
* Keep text away from the rounded corners of CRTs.

The HUD_Band is 32 pixels tall (tile rows 0 to 3, pixels 0 to 31). By these figures tile row 0 is hidden on nearly every CRT, tile row 1 is hidden or clipped on common ones, and tile rows 2 and 3 (pixels 16 to 31) are inside the bad case.

## 2. Definitions

* **HUD_Safe_Area**: tile rows 2 and 3 of the HUD_Band (pixels 16 to 31) and tile columns 1 to 30 (pixels 8 to 247), a 240 by 16 pixel area.
* **Title_Safe_Area**: pixels 16 to 239 across and 24 to 215 down (224 by 192), for full-screen text.
* **Action_Safe_Margin**: the left 8, right 8, top 16, and bottom 11 pixels that some TVs hide.

## 3. Requirements

### Requirement 45 (HUD), new criteria 24 and 25

24. "THE Game_Config HUD file SHALL mark each HUD element as essential or decorative, with every element essential unless the file marks it decorative; THE Build_Tool SHALL emit a warning naming the element and its extent WHEN an essential element lies outside the HUD_Safe_Area, and the build SHALL succeed. THE Engine documentation SHALL state the HUD_Safe_Area and the figures of the Action_Safe_Margin."
25. "THE Engine SHALL place the text of every full-screen display (the title screen, the Story_Scroll, the name entry screen, the Ready_Screen, the Game Over screen, the Area_Intro, and the Message_Screen) inside the Title_Safe_Area, and THE Build_Tool SHALL emit a Config_Error naming the text key and the screen WHEN a text string is longer than the width of the Title_Safe_Area."

### Requirement 10 (World and Rooms), new criterion 22

22. "THE Build_Tool SHALL emit a warning naming the Room and the placement WHEN an Item, a Save_Point, a Checkpoint, an Ability_Gate, a Grapple_Point, or an Entry_Position lies inside the Action_Safe_Margin of a Non_Scrolling Room, or inside the bottom 16 pixels of a Horizontal_Scrolling Room; THE Engine documentation SHALL tell designers to keep every walkable surface at or above the top of the bottom Metatile row and to keep essential objects out of the outer 8 pixels at the left and right."

### Requirement 49 (Hardware test), new criteria 19 and 20

19. "THE Engine repository SHALL provide an overscan test ROM, built by a documented Build_Tool command, that draws a numbered grid along each screen edge; THE Hardware_Test_Checklist SHALL include an item in which the tester records the number of pixel rows hidden at the top and bottom and of columns hidden at the left and right on the television used."
20. "THE results file of Requirement 49, criterion 16 SHALL record those four numbers and the television model."

### Requirement 48 (Reference_Game), new criterion 48

48. "THE Reference_Game SHALL keep every essential HUD element inside the HUD_Safe_Area and every full-screen text inside the Title_Safe_Area, and SHALL build with no overscan warnings in its HUD."

### Glossary

Add HUD_Safe_Area, Title_Safe_Area, Action_Safe_Margin and Overscan as defined above.

## 4. Design

* design 5.10 (HUD): the HUD file lays essential elements in tile rows 2 and 3 and columns 1 to 30. Rows 0 and 1 and the outer columns hold decoration only (the border and stripe art of the spike demo is an example). The Minimap window, name, Health bar, Weapon_Meter, lives counter and the icon strip must fit 240 by 16 pixels: a layout check is part of the Build_Tool warning.
* Nothing in the Scroll_Split changes: the HUD_Band stays 32 pixels tall, so the Playfield stays 208 pixels (13 Metatile rows) and the second split is unchanged.
* New `docs/overscan.md` in the Engine documentation, with the table of margins, the sources, and the measured numbers of the user's television once the overscan test has run.

## 5. Tasks

* 13.1 (HUD): lay out the HUD in rows 2 and 3 and add the safe-area warning (R45.24).
* 13.5 (text and Message_Screen): keep all full-screen text in the Title_Safe_Area (R45.25).
* 12.4 (title, Story_Scroll, name entry, Ready, Game Over) and 9.3 (Area_Intro): place their text in the Title_Safe_Area.
* 16.2 (Limit_Report checks and warnings): add the placement warning of R10.22.
* New 13.7 "Build the overscan test ROM and the checklist item" (R49.19, R49.20); the group check becomes 13.8.
* 23.1 (Reference_Game definitions): HUD layout inside the safe area (R48.48).
* Task 5 (spike gate) keeps its current ROM and checklist. The spike demo's HUD text sits in the hidden rows, so its mode name and top stripe row cannot be read on some TVs. The results file records that, and the demo is not changed now, so that the ROM hash and the hardware run stay valid.

## 6. Assumptions to confirm

1. Essential HUD items go in tile rows 2 and 3 only (pixels 16 to 31), which is the Action_Safe_Margin of 16 at the top. Nintendo's stricter 24-line margin would leave one row and is not used for the HUD.
2. Full-screen text uses the stricter Title_Safe_Area (224 by 192).
3. Violations of the HUD and placement rules are warnings, not errors.
4. The overscan test ROM is a separate ROM, not a new demo mode.
