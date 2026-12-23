# Popup messages (task 15A)
The user's request: the Boss title cards and the Item cards (the Canteen, for example) show a pop-up over the Room, not a black screen. Area changes keep the black screen. All points below are decided by the orchestrator (the user said: no decisions for the user). The requirement and design edits are already applied (R39.4, R39.15, R32.7, R45.25, glossary term Message_Popup, design 3.5 and 5).
## Today
`message.c` blacks palettes 0 to 2, switches the Playfield CHR bank to the HUD bank (font), writes the text rows into the nametable cells the Camera shows and then rebuilds the Metatile columns or rows (design 3.5). The Room is hidden for the whole message.
## Decisions
1. **Method.** A framed box in the middle of the Playfield, written into the nametable cells the Camera shows (as today), with Tiles 0 to 127 of the HUD bank only (font, frame, fill) and HUD palette 3. For the scanlines of the box, two more MMC3 IRQs chained after the HUD split IRQ write R0 (the HUD bank) at the top of the box and R0 (the Area bank) at its bottom. Reason: the Area tilesets carry no font and adding one costs tiles in every Area; the R0-only write is already proven on this mapper core (design 4, "Why R0 only").
2. **Alignment.** The box starts and ends on Tile rows of the nametable; the IRQ scanlines come from the Camera's vertical pixel offset (a multiple of 8 only for some Camera positions), so the box is rounded to whole Tile rows of the Camera. The Player is frozen, so the Camera does not move while a popup shows.
3. **Size.** Text of 1 to 3 lines as today (28 Tiles at most per line, inside the Title_Safe_Area, R45.25); the box adds a one-Tile frame and a one-Tile margin, so at most 8 Tiles tall and 30 wide.
4. **Sprites.** The Player and Enemy Sprites stay visible and are drawn over the box only when the OAM puts them there; the box scanlines count in the Sprite_Budget as before. Decision: Sprites keep drawing (the world is frozen, nothing moves), no hiding.
5. **Cost.** The IRQ chain costs two extra IRQs a frame while a popup shows and nothing otherwise; the box is written one nametable row a frame (as the text rows are now) and restored by queueing the Metatile cells again. Measured in 15A.1, with a budget of 800 cycles for the draw frames.
6. **Area changes.** The Fade_Transition, Area_Intro, title, Story_Scroll, Ready_Screen and Game Over keep their black Playfield (unchanged).
7. **Hardware.** The user tests the popup on the cartridge (the FPGA mapper core); a checklist item is added in 15A.5. If a flaw shows only on hardware, the fallback is a Sprite-free box drawn in R0 only for rows that do not straddle a scanline-IRQ, decided then.
8. **Names.** The glossary term is Message_Popup; the code keeps the file names `message.c` and `message.h`.
## Sub-tasks
See task 15A in `tasks.md`.
