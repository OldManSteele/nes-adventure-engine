# A taller HUD_Band: 48 pixels (3 Metatile rows) for every game
Status: APPROVED by the user as written (2026-12, with D1 to D6 as recommended) and applied as task 30.1 (spec text only). The Engine, Build_Tool and games change in tasks 30.3 to 30.8.
The user's order (2026-12): the mage game wants a larger HUD, one more Metatile row; the change is for the Engine and so for all games; the Playfield is trimmed by one Metatile row (13 to 12); the mage hub is then redesigned to use the space (a better parchment or scroll, more room).

## What changes, in one table
| Quantity | Now | Proposed |
|---|---|---|
| HUD_Band | 32 pixels, tile rows 0 to 3 (2 Metatile rows) | 48 pixels, tile rows 0 to 5 (3 Metatile rows) |
| Playfield | 256 x 208 (16 x 13 Metatiles), tile rows 4 to 29 | 256 x 192 (16 x 12 Metatiles), tile rows 6 to 29 |
| Scroll_Split | `SPLIT_HUD_LINES` 32, IRQ on scanline 30, last HUD line 31 | 48, IRQ on scanline 46, last HUD line 47 (the latch is re-measured in Mesen) |
| `CAMERA_Y` | 32 | 48 |
| Non_Scrolling Room | 16 x 13 Metatiles | 16 x 12 |
| Horizontal_Scrolling Room | 13 Metatiles tall | 12 |
| Vertical_Scrolling Room | width 16; transition of 208 pixels; ring of 28 slots | width 16; transition of 192 pixels; ring of 27 slots (page A rows 6 to 29 = 12 slots, page B = 15 slots) |
| Vertical Transition_Scroll | 208 / speed frames | 192 / speed frames |
| Player Camera, vertical | centre of the 208-scanline Playfield (104) | centre of the 192-scanline Playfield (96) |
| Playfield Sprite Y offset | 32 | 48 |
| HUD_Safe_Area | tile rows 2 and 3, columns 1 to 30 | tile rows 2 to 5, columns 1 to 30 (rows 0 and 1 are the part displays hide) |
| Column stream entry | 2 x 26 tile bytes + 7 attribute bytes | 2 x 24 tile bytes + 7 attribute bytes (a little cheaper) |

## The three places where this is more than a constant
1. **HUD and Playfield now share an Attribute_Table byte row.** Today the band is exactly one attribute row (design 4.1: "HUD and Playfield never share an attribute byte"). At 48 pixels, attribute row 1 (tile rows 4 to 7) holds HUD in its top quadrants (rows 4 and 5) and Playfield in its bottom quadrants (rows 6 and 7). The attribute is 16 x 16 pixels per quadrant, so palette 3 for the HUD and palettes 0 to 2 for the Playfield still work. The streaming code already recomputes each attribute byte from the Room map (design 4.4 item 3), so the rule becomes: the two top quadrants of attribute row 1 are always palette 3, and the recompute takes the bottom quadrants from the map. No read-modify-write is added.
2. **The vertical ring is 27 slots, an odd number.** Page A rows 6 to 29 give 12 slots, page B gives 15. Attribute pairing follows the physical slot (design 4.3): page A slot 0 (rows 6 and 7) pairs with nothing, then (1,2) to (9,10), slot 11 pairs with nothing; page B (12,13) to (24,25) and slot 26 pairs with nothing. The partner-row table is 27 bytes. The second split distance range becomes 2 to 191 scanlines.
3. **The Scroll_Split timing.** The latch that fires the IRQ on the last HUD scanline is a measured constant (design 4.2 item 4). The new value is found in Mesen and checked by the existing P36 property and the scroll checks of the harness; the IRQ handler itself does not change.

## Requirements and design text (old to new)
Every other mention found by a search for `HUD_Band`, `HUD_Safe_Area`, `208`, `13 Metatile`, `26 rows`, `32-pixel`, `256x32`, `rows 0 to 3` and `rows 4 to 29` in `.kiro/specs/nes-adventure-engine` takes the same substitution; the list is given in the task's plan before any file is edited.
| File and item | Old | New |
|---|---|---|
| glossary: Non_Scrolling | 32x26 Tiles (16x13 Metatiles, 256x208 pixels) | 32x24 Tiles (16x12 Metatiles, 256x192 pixels) |
| glossary: Transition_Scroll | 256 pixels horizontal, 208 pixels vertical | 256 pixels horizontal, 192 pixels vertical |
| glossary: HUD_Band | fixed 32-pixel (2 Metatile) tall | fixed 48-pixel (3 Metatile) tall |
| glossary: HUD_Safe_Area | tile rows 2 and 3 (pixels 16 to 31) | tile rows 2 to 5 (pixels 16 to 47) |
| glossary: Playfield, Camera_View | 256x208 pixel (16x13 Metatile) | 256x192 pixel (16x12 Metatile) |
| R10 item 9 | 32x26 Tiles measuring 16x13 Metatiles (256x208 pixels) | 32x24 Tiles measuring 16x12 Metatiles (256x192 pixels) |
| R10 item 10 | 13 Metatiles tall | 12 Metatiles tall |
| R12 item 6 (Transition_Scroll length) | 208 divided by the Transition_Speed | 192 divided by the Transition_Speed |
| R30 item 22 (Sprite Y offset) | the 32-pixel HUD_Band height | the 48-pixel HUD_Band height |
| R45 item 7 (extent) | 256x32 pixel HUD_Band | 256x48 pixel HUD_Band |
| R45 item 17 | tile rows 0 to 3 of the first nametable page | tile rows 0 to 5 |
| R45 item 24 (HUD_Safe_Area) | rows 2 and 3 | rows 2 to 5 |
| design 4.1 | HUD rows 0 to 3; Playfield rows 4 to 29 (26 rows, 13 Metatile rows); "never share an attribute byte" | HUD rows 0 to 5; Playfield rows 6 to 29 (24 rows, 12 Metatile rows); attribute row 1 is shared (point 1 above) |
| design 4.2 item 1 and 4 | split_line 31 (IRQ on scanline 30) | split_line 47 (IRQ on scanline 46), value re-measured |
| design 4.3 | ring of 28 slots, 13-slot window, d from 2 to 207 | ring of 27 slots, 12-slot window, d from 2 to 191, new pairing |
| design 4.4 items 2, 4, 8 | 2 x 26 tiles, 52 tile bytes, entry 61 bytes | 2 x 24 tiles, 48 tile bytes, entry 57 bytes (a row entry stays 74 bytes) |
| design 4.5 | 208 on the vertical axis | 192 |
| design 5.10 and design 3.x Camera text | centre of the 208-scanline Playfield | centre of the 192-scanline Playfield |
| R10 item 11 (Vertical_Scrolling height) | between 26 and 240 Metatiles tall | between 24 and 240 (two screens of 12). Added at apply time; implied by the table |
| design 03 room map access | Horizontal Rooms have 13 rows | 12 rows. Added at apply time |
| design 6, P36 | unchanged text | unchanged (its constants follow `SPLIT_HUD_LINES`) |

## Ripple outside the spec (why this is a large task)
| Area | What happens |
|---|---|
| Engine | `split.h`, `room.h` (`CAMERA_Y`), `split.s`, `rload.c`, `room.c`, `vroom.c`, `stream.s`, `transition.c`, `fade.c`, `flow_screen.c`, `playtest.c`, `oam`/`oam_build.s` (Sprite Y offset), the Camera clamp and centre, the nametable and attribute tables for vertical rooms, `hud_a.s` (the band redraw), `chr.s` (HUD stripes), `popup.c` and `message.c` (popup and text rows), `demo.c`, `viewer.c`, `tour.c`. A full search for the constants runs first (task 30.2). |
| Build_Tool | `hud.py` (`BAND_H` 6, `SAFE_Y1` 5, the band picture of 32 x 6 Tiles, the `hud_bg` table of 192 Tiles, the stripes), the Room size checks (a map of 13 rows becomes a Config_Error), the vertical ring tables and the attribute pairing table, `rom.py`, `palettes.py`, `build.py`, `hud.schema.yaml`, `areas.schema.yaml`. |
| Every game | All 39 projects with maps need a 12-row map. 146 map files are 13 rows. The Config_Error for a 13-row map names the Room and says to trim one row. |
| Every ROM | Every ROM changes. Every pin moves once, deliberately, and the pin tests are re-pinned in one step after the harness checks pass. |
| Tests | About 146 test and tool files mention 208, `CAMERA_Y` or the 32-pixel band. They are updated in groups, each group with its own tests. The full suite (about 1.5 hours) is run once by the user at the end. |
| Budgets | The NMI and frame budgets are re-measured (28.10 figures): the column stream gets cheaper, the vertical second split has a shorter range. The HUD band redraw (800-cycle HUD row) grows with 2 more tile rows only if the HUD uses them. |
| Mage art | `make_hud.py` and `make_mage_art.py` are reworked for the 48-pixel band after the Engine part is done (the user's redesign of the hub). |

## Decisions (each with the recommendation)
| # | Question | Recommendation |
|---|---|---|
| D1 | Which row do the fixture games lose? The mage rooms are the user's to redesign. | A one-time migration script removes the top row (usually sky) from the 13-row maps of the fixture games and shifts spawns, doors, Enemies, items and regions up by 16 pixels. The script is a tool in `build_tool/scripts`, not part of the Engine, and the Build_Tool refuses 13-row maps afterwards. If a game has a 13-row map whose top row holds content, the script stops and names it. |
| D2 | Keep a 13-row option for old maps? | No. One size for the Engine (the user's decision: for all games). |
| D3 | HUD_Safe_Area | Rows 2 to 5, columns 1 to 30. The Build_Tool keeps the warning for an essential element outside it (R45.24). |
| D4 | The default HUD picture for games with no `background` (the stripes) | The stripes are drawn over all 6 rows; the existing label and bar rows move to rows 2 to 5 as in the mage layout. The exact rows are in the plan before the build. |
| D5 | Order of work | Engine and Build_Tool first with the template game and the test fixtures, then the migration of the other games, then the mage hub redesign as its own task (30.8). |
| D6 | Pin handling | One deliberate pin move for every ROM, listed in the task report ("the Engine change forces new pins"); no pin is changed before the harness checks of that part pass. |

## Proposed task (goes into tasks.md after the approval, group 30)
- [ ] 30. A taller HUD_Band (48 pixels)
  - 30.1 Spec text: apply the table above to the requirements and design (this proposal, approved).
  - 30.2 Plan: the search for every constant and every 13-row or 26-row assumption in the Engine, the Build_Tool, the tools and the tests; the list goes into `docs/maintainer-notes/task-30/30.2-plan.md`.
  - 30.3 Build_Tool: the band, the safe area, the Room size Config_Error, the ring and pairing tables, the schemas; host tests.
  - 30.4 Engine, horizontal and Non_Scrolling Rooms: the split constants, `CAMERA_Y`, Sprite offset, Camera centre, streaming, attributes; harness tests; the Mesen latch measurement.
  - 30.5 Engine, vertical Rooms and both Transition_Scroll kinds: the 27-slot ring, pairing, the second split range, 192-pixel transition; harness tests.
  - 30.6 Popups, message text, Ready and Game Over screens, title screens, demo ROMs and viewers: rows that depend on the band.
  - 30.7 Migration of the fixture games and the maps (D1), generators and tests, the new pins; the demo and the tour build and run in the harness.
  - 30.8 Mage hub: the redesigned parchment HUD in the 48-pixel band (new art, layout, `hud.yaml`, `make_hud.py`), with the Mesen command.
  - 30.9 Group check: the budgets, the pins, the long tests for the user's full run.
  - Docs for each part follow the format of task 28 (guide, technical notes with "Verify item to test" first, plan).

## For the user
1. Approve this text as written, or change any row of the two tables or D1 to D6.
2. D1 and D4 are the two with a content effect. D1: is the top row the right one to remove from the other games' maps?
3. 30.8 (the hub design) needs your look of the HUD; I will ask for it when 30.4 is done and the band is running, so the design is made on the real 48-pixel band.
