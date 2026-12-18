# Overscan test checklist (R49.19, R49.20)
Goal: find out how many pixel rows a display hides at the top and bottom, and how many columns at the left and right. The numbers decide where the HUD and the text may go (`docs/spec-proposals/overscan-safe-area.md`). Do this on the display you use, on the NES-001 with the flash cartridge, over composite.

## 1. Build the ROM
From the repository root:
```sh
.venv/bin/python -m nesbuild build-overscan --out build/overscan
shasum -a 256 build/overscan/overscan.nes
```
The ROM is `build/overscan/overscan.nes` (73,744 bytes, mapper 4 like the demo). Write down the first 12 characters of the SHA-256. The build is deterministic. To look at it first on the computer: `tools/mesen/darwin-arm64/Mesen.app/Contents/MacOS/Mesen build/overscan/overscan.nes`. A stored screenshot is `docs/task-guides/task-05/images/overscan-test.png`.

## 2. Put it on the flash cartridge
1. Copy `overscan.nes` to the SD card, **outside** the cartridge's system folder (the card's root or a folder such as `spike`), as with the demo ROM.
2. If the card was mounted read-only (it was once, and needed First Aid in Disk Utility on the Mac), repair it first, then copy again and check that the file is on the card.
3. Console off, card in the flash cartridge, flash cartridge in the console, console on. Select `overscan.nes` in the menu and start it. It needs no setting and no button: it shows one still picture and does nothing else.

## 3. What you see
A black picture with 17 nested white rectangles (frames), 1 pixel wide, 2 pixels apart. The outermost frame touches the edge of the picture (inset 0); the innermost is 32 pixels in. A small number sits beside the frame it names, for every 4 pixels (0, 4, 8, 12, 16, 20, 24, 28, 32), on all four sides. The number is the **inset**: how many pixels that frame is away from the edge of the picture. Text in the middle repeats the instructions.

| Colour | Meaning |
|---|---|
| White | Ruler frames, every 2 pixels, and their labels |
| Yellow | The "bad case" margins: left 8, right 8, top 16, bottom 11. Labels `8` (left, right), `16` (top), `11` (bottom, an extra label near the bottom right) |
| Cyan | Nintendo's title-safe area: 16 at the left and right, 24 at the top and bottom. Labels `16` (left, right), `24` (top, bottom) |
| Letters `T` `B` `L` `R` | The side: top, bottom, left, right. One at the middle of each side, inside the labels. Labels stay at the side they name: top labels near the top edge and so on |

Where a yellow or cyan line meets a white frame, the colour line wins. Yellow and cyan lines are full rectangles. The corners of the picture are often cut off by the rounded tube. That is expected, so read the numbers at the middle of each side, not at the corners.

## 4. Read the four numbers
Sit or stand so that your eyes are level with the middle of the screen. For each side, find the **outermost frame whose line you can see in full along that side's middle** (not cut off, not hidden behind the bezel). The label next to it is the number of pixels hidden on that side.
1. **Top.** Look at the middle of the top edge. The first complete horizontal line is frame `n`. Write `n` as "rows hidden at the top". If frame 0 is visible, write 0.
2. **Bottom.** Same at the bottom edge. Write `n`.
3. **Left.** Look at the middle of the left edge for the first complete vertical line. Write `n`.
4. **Right.** Same at the right edge. Write `n`.
5. If the first visible frame lies between two labels (for example you see the line 2 pixels in from the label 12), count the lines: each frame is 2 pixels. Write the real inset (14), not the label.
6. If a line looks very thin or flickers, write the frame that you can follow all the way to the middle of the side, and note the doubt.
7. Say whether you can see the yellow rectangle and the cyan rectangle completely. If the cyan rectangle is complete on all four sides, the title-safe area is fully visible on this display.

## 5. Take the photo
Put the camera on a tripod or a steady surface, as far back as is needed to see the whole screen, centred and straight on (the screen edges parallel to the photo edges). Switch the flash off. Take one photo of the whole screen with the picture showing and the room lights dimmed (glare hides thin lines). Zoom in with a second photo of a corner or edge if the labels are hard to read. Name the file `<date>-<display>-overscan.jpg` and keep it outside the repository. The stored screenshot shows what the picture should look like.

## 6. What to write down
Copy `test_harness/hardware/overscan-results-template.md` to `test_harness/hardware/results/<date>-overscan-<display>.md`, one copy per display, and fill in: the date, your name, the ROM identifier and SHA-256, the display model and size, the input (composite), the console and cartridge, any picture setting (zoom, wide, overscan, screen fit), the four numbers, the photo name and notes. Run it a second time with the picture setting changed if the display has one, and make a second file.

## 7. Compare with the research figures
| Source | Left | Right | Top | Bottom |
|---|---|---|---|---|
| PPU picture | 0 | 0 | 0 | 0 (256 x 240 drawn) |
| Many emulators and displays | 0 | 0 | 8 | 8 (256 x 224) |
| Bad case that displays since the 1980s respect | 8 | 8 | 16 | 11 |
| Measured displays | | | 12 to 15 (more at the corners) | 8 to 11 (more at the corners) |
| Nintendo title-safe area (224 x 192) | 16 | 16 | 24 | 24 |

## 8. What the result means
* Top hidden more than 16 rows: the HUD_Band (pixel rows 0 to 31) loses more than the proposal assumes. Rows 16 to 31 (tile rows 2 and 3) are not safe and the HUD must move down.
* Top hidden 16 or fewer rows: tile rows 2 and 3 of the HUD_Band are fully visible, and the HUD_Safe_Area of the proposal holds.
* Bottom hidden more than 11 rows: the bottom Metatile row is at risk. Walkable surfaces and Items must stay higher.
* Left or right hidden more than 8: the outer tile column (pixels 0 to 7 and 248 to 255) is not safe for essential HUD content; if more than 16, the proposal's HUD column limits (8 to 247) are too wide.
* Any side hiding more than the title-safe value (16 left and right, 24 top and bottom) means full-screen text must go further in than the proposal says.
* Different numbers on two displays: the layout must use the larger number of each side.
