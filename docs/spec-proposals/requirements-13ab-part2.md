# Requirement proposals for 13A/13B, part 2: HUD, lives, message line, saves, hardware checklist
Status: PROPOSAL. No file under `.kiro/specs` is edited here; the edits are applied only after the user approves the exact text. Sources: docs/spec-proposals/catalog-13b.md (sections 4 and 5, the user's decisions), slice-rework-13a.md section 4, feature-removals.md items 8, 9, 11, 18, 19. File names are in `.kiro/specs/nes-adventure-engine/requirements/`: R45, R47, R48 in `07-presentation-and-reference-game.md`; R51 in `08-verification-and-milestones.md` (R49 too); R1 in `01-engine-and-build.md`; R11 in `02-world-and-rooms.md`; glossary in `00-introduction-and-glossary.md`.

Each entry gives the CURRENT text, the PROPOSED text and one line of effect. "(new)" marks a new criterion with its number. Open values are Game_Config fields and ranges, listed in "Values for 13B.2" at the end.

---
## 1. HUD redesign (task 13A.12)
Layout (catalog-13b.md section 5, revision and decisions): the HUD_Safe_Area keeps Tile rows 2 and 3, columns 1 to 30. Columns 1 to 2, rows 2 and 3: the weapon icon (a Metatile, 2 x 2 Tiles) showing the equipped weapon or the selected Special_Item. Columns 3 to 4, row 3: the rounds or ammo digits. Columns 6 to 21: the label PLAYER and the Health bar (row 2), the label BOSS and the Boss Health bar (row 3). Columns 23 to 30, rows 2 and 3: the inventory icons, 1 x 1 Tile, each drawn once held. No Special_Item row, no lives counter, no message line.

### R45.1
CURRENT: "THE Game_Config HUD file SHALL define the screen position, size, and graphic of each HUD element, including the Health bar, the Weapon_Meter, the Boss Health bar, a lives counter, the icons of Abilities (criterion 22), and an optional icon of the active Temporary_Weapon."

PROPOSED: "THE Game_Config HUD file SHALL define the screen position, size, and graphic of each HUD element, including the weapon icon (criterion 29), the Health bar with the label PLAYER, the Weapon_Meter, the Boss Health bar with the label BOSS, and the inventory icons (criterion 22); THE HUD SHALL have no lives counter and no row of Special_Item icons."

Effect: `hud.yaml` schema and Build_Tool (13A.12); `lives_counter` leaves the schema; `hud_demo`, `hud_item`, `hud_boss` fixtures and their pins.

### R45.2
CURRENT: "THE HUD SHALL display each configured element at its configured position within the HUD_Band during every gameplay mode, including normal play, Room_Transition, Fade_Transition, Boss title card, and pause."

PROPOSED: no change. It already covers every element, including the new ones.

### R45.3
CURRENT: "THE HUD SHALL display the Player's current Health as a segmented bar using the configured segment size."

PROPOSED: "THE HUD SHALL display the Player's current Health as a segmented bar using the configured segment size, preceded by the label PLAYER drawn with the font of the HUD bank."

Effect: HUD nametable test of 13A.12; the label Tiles count in the 128-Tile bank (R45.22).

### R45.4
CURRENT: "THE HUD SHALL show the Weapon_Meter as the infinity symbol WHILE the Main_Weapon is equipped, or WHILE a Special_Item without Item_Ammo is equipped; as the remaining uses WHILE a Temporary_Weapon with a use limit is active; as the remaining seconds WHILE a timed Temporary_Weapon is active; and as the Item_Ammo WHILE a Special_Item with Item_Ammo is equipped."

PROPOSED: "THE HUD SHALL show the Weapon_Meter as two digits and SHALL leave it blank WHILE the Main_Weapon (the whip or the lasso) is equipped, or WHILE a Special_Item without Item_Ammo is equipped; the digits are the remaining rounds WHILE a Temporary_Weapon with a use limit is active, the remaining seconds WHILE a timed Temporary_Weapon is active, and the Item_Ammo WHILE a Special_Item with Item_Ammo is equipped."

Effect: harness test of the digits per weapon (13A.12); the infinity Tile leaves the HUD bank. R45.15, R45.23, R23.13 and the glossary Weapon_Meter entry ("the infinity symbol, the remaining uses, or the remaining seconds") then read "the remaining rounds or seconds, or blank" (wording only).

### R45.5, R45.6
No change (already "(Removed: the Minimap...)").

### R45.7
CURRENT: "IF any configured HUD element extends outside the 256×32 pixel HUD_Band, THEN THE Build_Tool SHALL emit a Config_Error naming the HUD element, its extent, and the HUD_Band size."

PROPOSED: no change. It applies to the new elements as written.

### R45.8
CURRENT: "WHILE a Boss encounter is active, THE HUD SHALL display the Boss Health bar at the position defined in the HUD layout if the HUD layout defines a Boss Health bar element."

PROPOSED: "WHILE a Boss encounter is active, THE HUD SHALL display the label BOSS and the Boss Health bar at the positions defined in the HUD layout if the HUD layout defines a Boss Health bar element, and WHILE no Boss encounter is active THE HUD SHALL draw neither the label nor the bar."

Effect: Boss HUD test (13A.12); with no message line, row 3 is never covered.

### R45.22
CURRENT: "THE HUD file SHALL define for each Ability that has an icon a fixed position, a size of 1x1 to 2x2 Tiles, a normal graphic, and for each Special_Item a highlighted graphic; THE HUD SHALL draw the icon of an Ability only WHILE the Ability_Mask holds it, and the highlighted graphic for the equipped Special_Item (Passive_Items never highlight); THE Build_Tool SHALL emit a Config_Error naming the Ability and the HUD element WHEN two icons overlap or extend outside the HUD_Band, and a Config_Error naming the Tile count WHEN the HUD graphics, the font, the icons, and their highlighted graphics exceed the 128 Tiles of the HUD bank."

PROPOSED: "THE HUD file SHALL define for each Ability that has an icon (a key item is an Ability with the `key` effect) a fixed position inside the inventory area of the HUD file, a size of 1x1 Tile, and a graphic; THE HUD SHALL draw the icon of an Ability only WHILE the Ability_Mask holds it; THE Build_Tool SHALL emit a Config_Error naming the Ability and the HUD element WHEN two icons overlap or extend outside the inventory area, and a Config_Error naming the Tile count and the limit of 128 WHEN the font, the labels, the bars, the digits, the weapon icons, and the inventory icons exceed the 128 Tiles of the HUD bank."

Effect: Build_Tool HUD validation and its tests (13A.12); the highlighted graphic per Special_Item leaves the file.

### R45.(new 29) The weapon icon
PROPOSED: "THE HUD file SHALL define the weapon icon as one element of 2x2 Tiles (a Metatile) at a fixed position, with one graphic for each Main_Weapon, each Temporary_Weapon, and each Special_Item; THE HUD SHALL draw the graphic of the Special_Item WHILE a Special_Item is selected, otherwise the graphic of the active Temporary_Weapon, otherwise the graphic of the Main_Weapon; THE Build_Tool SHALL emit a Config_Error naming the weapon WHEN a weapon, Temporary_Weapon or Special_Item has no graphic."

Effect: new harness test (the icon changes on pickup, SELECT and weapon upgrade); 13A.12.

### R45.24
CURRENT: "THE Game_Config HUD file SHALL mark each HUD element as essential or decorative, with every element essential unless the file marks it decorative; the HUD_Safe_Area is tile rows 2 and 3 of the HUD_Band (pixels 16 to 31) and tile columns 1 to 30 (pixels 8 to 247); THE Build_Tool SHALL emit a warning naming the element and its extent WHEN an essential element lies outside the HUD_Safe_Area, and the build SHALL succeed; THE Engine documentation SHALL state the HUD_Safe_Area and the figures of the Action_Safe_Margin."

PROPOSED: no change. The user decided that the television is not a constraint, so the safe area stays rows 2 and 3, and every new element lies inside it by the layout above.

### R45.27 and R45.28: see section 3 (R45.28 loses "and of the HUD_Message_Line").

### Glossary: HUD
CURRENT: "**HUD**: The on-screen display whose elements (Health bar, Weapon_Meter, Ability icons, lives counter, and Boss Health bar) and positions within the HUD_Band are defined in Game_Config."

PROPOSED: "**HUD**: The on-screen display whose elements (the weapon icon, the Weapon_Meter digits, the Health bar with the label PLAYER, the Boss Health bar with the label BOSS, and the inventory icons) and positions within the HUD_Band are defined in Game_Config."

### Glossary: HUD_Band
CURRENT: "**HUD_Band**: The fixed 32-pixel (2 Metatile) tall, 256-pixel wide strip at the top of the screen that holds the HUD. The Engine keeps the HUD_Band unscrolled and visible in every gameplay mode, using a mid-frame scroll split generated by the MMC3 scanline IRQ."

PROPOSED: no change (size and behaviour stay).

### Glossary: HUD_Safe_Area
CURRENT: "**HUD_Safe_Area**: Tile rows 2 and 3 of the HUD_Band (pixels 16 to 31) and tile columns 1 to 30 (pixels 8 to 247), where essential HUD elements are placed."

PROPOSED: no change.

### Glossary: Weapon_Meter (wording only, follows R45.4)
CURRENT: "**Weapon_Meter**: The HUD element that shows the infinity symbol, the remaining uses, or the remaining seconds of the equipped Weapon."

PROPOSED: "**Weapon_Meter**: The HUD element that shows the remaining rounds, the remaining seconds, or the Item_Ammo of the equipped Weapon as two digits, and is blank for a Weapon that never runs out."

---
## 2. Lives counter on the Ready_Screen only
### R51.9
CURRENT: "THE Game_Config SHALL accept the Item effect type extra life (adds one life, capped at the maximum, plays the extra life sound), and THE HUD SHALL display a lives counter WHERE the HUD file defines the element."

PROPOSED: "THE Game_Config SHALL accept the Item effect type extra life (adds one life, capped at the maximum, plays the extra life sound), and THE Engine SHALL show the lives only on the Ready_Screen (criterion 6); THE HUD SHALL have no lives counter."

Effect: 13A.12 removes the `lives_counter` element; the extra-life test checks the Ready_Screen number, not a HUD element.

Other criteria that name the lives counter: R45.1 (section 1) and the glossary HUD (section 1). R51.6 already shows "the remaining lives" on the Ready_Screen and needs no change. R48 and R51.7 have no counter wording (checked).

---
## 3. Message line removal (task 13A.11)
### R45.27
CURRENT: "THE Game_Config HUD file SHALL define the HUD_Message_Line element with a position inside the HUD_Safe_Area (default tile row 3, columns 2 to 29) and a width of 8 to 28 tiles, and the message time in frames (30 to 600, default 120); WHEN the Engine shows a message string, THE HUD SHALL draw it in the HUD_Message_Line, in the HUD palette and the font of the HUD bank, left aligned, and clear the line after the message time, while gameplay continues unchanged (no freeze, no input lock); a newer message SHALL replace the current one; THE Build_Tool SHALL emit a Config_Error naming the text key and the message line WHEN a message string is wider than the line; the HUD_Message_Line MAY cover other HUD elements while a message shows, and WHEN the message clears THE HUD SHALL redraw every element the line covered."

PROPOSED: "(Removed: the one-line HUD message was dropped from the project.) THE Build_Tool SHALL emit a Config_Error naming the file and the key WHEN `hud.yaml` defines a message line element or `text.yaml` defines `hud_messages`."

Effect: 13A.11 and its host tests; the Config_Error clause is the one that task already lists ("a `hud.yaml` with a message line ... is a Config_Error naming the file and key").

### R45.28
CURRENT: "THE Game_Config HUD file SHALL define the three colors (NES color values 0 to 63) of background palette 3, which is the palette of every HUD element and of the HUD_Message_Line, in the field `palette`; WHERE the file omits the field, THE Engine SHALL use its documented default palette; IF a value lies outside 0 to 63, THEN THE Build_Tool SHALL emit a Config_Error naming `hud.yaml`, the field, and the value. Every Tile of the HUD bank SHALL use only color indices 1 to 3, because index 0 is the backdrop color shared by every palette, which shows the Area's sky and fades with the Playfield."

PROPOSED: the same text with "which is the palette of every HUD element and of the HUD_Message_Line," replaced by "which is the palette of every HUD element,".

### R11.25
CURRENT: "WHILE an Ability_Gate that guards a Door is locked, THE Engine SHALL begin no Room_Transition through that Door, and WHEN the up button is newly pressed in front of the locked Door THE Engine SHALL play the blocked sound effect of the audio file and SHALL display the locked-Door message string of the text file (the key `locked_door`, which an Ability_Gate MAY override with its own message key) in the HUD message line of Requirement 45, criterion 27, with no interruption of gameplay."

PROPOSED: "WHILE an Ability_Gate that guards a Door is locked, THE Engine SHALL begin no Room_Transition through that Door, and WHEN the up button is newly pressed in front of the locked Door THE Engine SHALL play the blocked sound effect of the audio file and SHALL show no message, with no interruption of gameplay."

Effect: the `locked_door` key and the gate's message-key byte are removed; harness test "up at a locked Door plays the blocked sound, the Door stays shut, no text" (13A.11). The carried bullets in tasks 14.1 (per-gate message override, `gate_blocked()` and `locked_door` definition) fall away.

### R47.1 (and every R47 criterion)
CURRENT: "THE Game_Config text file SHALL define the title screen text, the story text, the ready text, the game over text, the name of each Area, menu labels, title card strings, Ability acquisition messages, and error messages shown by the Engine."

PROPOSED: no change. No R47 criterion names `hud_messages` or `locked_door` (grepped); the text of the full-screen strings (title, story, ready, game over, Area names, title cards, Ability acquisition messages) stays. Only the 13A.11 Config_Error of R45.27 covers `hud_messages`. Add the title menu labels through R51.13 (section 4).

### Glossary: HUD_Message_Line
CURRENT: "**HUD_Message_Line**: A one-line text element of the HUD, inside the HUD_Safe_Area, in which the Engine briefly shows a short message string (for example the locked-Door message) with the font of the HUD bank, without pausing or interrupting gameplay."

PROPOSED: "**HUD_Message_Line**: (Removed: the one-line HUD message was dropped from the project.)"

### Other criteria that name the message line
R45.24 and R48.48 (essential elements inside the HUD_Safe_Area) do not name it. Only design/05 and tasks.md name it (see "Conflicts found").

---
## 4. Saves (tasks 13A.4 to 13A.6)
Saves return, Save_Points stay removed (R22.8, R44.1 stay "(Removed...)"). Requirement 44 keeps its removed placeholders; the new text is Requirement 52.

### Glossary (new entries, after Respawn_Location)
- "**Save_Slot**: The one battery-backed area of 8 KB PRG-RAM at $6000 to $7FFF that holds two alternating Save_Records."
- "**Save_Record**: The stored game state of a Save_Slot: a Sequence_Counter, the Flag_Bitfield, the Ability_Mask, the Item_Ammo of every Special_Item, every maximum value, the lives, the active Respawn_Location (Room, x, y), and a checksum."
- "**Sequence_Counter**: The number stored in a Save_Record that increases by one at every write, so that of two valid Save_Records the one with the larger Sequence_Counter (allowing for wrap-around) is the newer."

### Glossary: Checkpoint (amended)
CURRENT: "... After a death the Player returns to the most recent Checkpoint, or the Room entry position when there is none. A Checkpoint does not persist across power cycles."
PROPOSED: replace the last sentence with "A Checkpoint persists across power cycles only through the Respawn_Location of a Save_Record (Requirement 52)."

### Glossary: Ready_Screen (no change); Flag_Bitfield
CURRENT: "The bitfield that holds every Collected_Flag and every Defeated_Flag. The Flag_Bitfield resides in RAM."
PROPOSED: add "A copy is stored in each Save_Record."

### R1.5
CURRENT: "THE Engine SHALL organize ROM into an MMC3 (iNES mapper 4) bank structure with 8 KB PRG banks, supporting up to 256 KB of PRG-ROM (32 banks) and up to 128 KB of CHR-ROM, with no battery bit and no PRG-RAM; THE Engine SHALL place the reset code, the NMI and IRQ handlers, the bank-switch routines, the Sound_Engine, and the Collision_System in the two fixed PRG banks, and SHALL place Room data, Archetype code, Game_Hook code, and text in switchable PRG banks."

PROPOSED: same text with "with no battery bit and no PRG-RAM" replaced by "with the battery bit set and 8 KB of PRG-RAM at $6000 to $7FFF that holds only the Save_Record of Requirement 52".

Effect: iNES header tests and every ROM pin change once (13A.4); design.md section "header" line 35 and task 1 header bullet (see Conflicts). No other requirement states that the Engine uses nothing at $6000 to $7FFF; only R1.5 (header wording), design.md line 35, tasks.md line 43 and feature-removals.md item 8.

### R51.1
CURRENT: "WHEN the NES is powered on or reset, or WHEN END is confirmed on the Game Over screen, THE Engine SHALL show the title screen with the title text, the text "PRESS START", and the title music of the audio file playing."

PROPOSED: "WHEN the NES is powered on or reset, or WHEN END is confirmed on the Game Over screen, THE Engine SHALL show the title screen with the title text, the menu of criterion 2, and the title music of the audio file playing."

### R51.2
CURRENT: "WHILE the title screen is shown, THE Engine SHALL begin a new game WHEN Start is pressed."

PROPOSED: "WHILE the title screen is shown, THE Engine SHALL offer the choices NEW GAME and CONTINUE; Up and Down SHALL move the selection, Start SHALL confirm it; CONTINUE SHALL be offered, and selected first, only WHEN a valid Save_Record exists (Requirement 52, criterion 2), and otherwise the title SHALL offer NEW GAME only, selected, with the text "PRESS START"."

### R51.5
CURRENT: "WHEN Start is pressed on the title screen, THE Engine SHALL stop the title music, fade the screen to black over the fade duration of Requirement 13, criterion 1, show the Ready_Screen, load the respawn location of criterion 8 (Direct_Load) while the playfield is black, and fade the Room in over the fade duration; the Area music SHALL start when the fade-in begins."

PROPOSED: "WHEN NEW GAME is confirmed on the title screen (after the confirmation of Requirement 52, criterion 5, where a valid Save_Record exists), or WHEN CONTINUE is confirmed, THE Engine SHALL stop the title music, fade the screen to black over the fade duration of Requirement 13, criterion 1, show the Ready_Screen, load the respawn location of criterion 8 for NEW GAME or the saved Respawn_Location of Requirement 52, criterion 6 for CONTINUE (Direct_Load) while the playfield is black, and fade the Room in over the fade duration; the Area music SHALL start when the fade-in begins."

### R51.13 (text keys)
CURRENT (end): "... or WHEN the text file lacks the title, ready, game over, continue, or end text."
PROPOSED (end): "... or WHEN the text file lacks the title, new game, ready, game over, continue, end, or erase confirmation text."

### R51.21 (wording)
CURRENT (last sentence): "THE Continue state SHALL be held in RAM only and SHALL be lost at power off or reset."
PROPOSED: "THE Game Over CONTINUE state SHALL be held in RAM only and SHALL be lost at power off or reset; the title CONTINUE of Requirement 52 reads the Save_Record."

### R44.17 (wording)
CURRENT: "WHEN the Player dies, THE Engine SHALL leave the Flag_Bitfield, the Ability_Mask, and maximum Health in RAM unchanged, and SHALL restore them from the Starting_State only on New Game; a Continue (Requirement 51, criterion 20) also leaves them unchanged."
PROPOSED: add at the end "; the title CONTINUE (Requirement 52, criterion 6) restores them from the Save_Record."

### R52 (new): Saves
#### Requirement 52: Saves
**User Story:** As a player, I want the game to remember my progress when I switch the console off, so that I can continue from the last Checkpoint the next day.

#### Acceptance Criteria
1. THE iNES header SHALL set the battery bit and declare 8 KB of PRG-RAM at $6000 to $7FFF, and THE Engine SHALL store only the Save_Record in that PRG-RAM.
2. THE Engine SHALL keep one Save_Slot with two alternating Save_Records, each with a Sequence_Counter and a checksum; WHEN the Engine reads the Save_Slot, THE Engine SHALL use the valid Save_Record with the newer Sequence_Counter, SHALL ignore a Save_Record with a wrong checksum, and WHEN neither Save_Record is valid THE title screen SHALL offer NEW GAME only.
3. THE Save_Record SHALL hold the Flag_Bitfield, the Ability_Mask, the Item_Ammo of every Special_Item, every maximum value, the lives, and the active Respawn_Location (Room, x, y), and SHALL hold none of the Player's position inside a Room, the Enemies, the projectiles, the Temporary_Weapon, or the Health.
4. THE Main_Weapon upgrade (the lasso) SHALL be held in the Flag_Bitfield or the Ability_Mask, so that the Save_Record restores it; a Temporary_Weapon (an ammo upgrade) SHALL not be saved.
5. WHEN a Checkpoint is recorded (Requirement 44, criteria 6 and 30) and WHEN a Boss is defeated, THE Engine SHALL write a Save_Record to the older Save_Record of the Save_Slot with the Sequence_Counter increased by one, SHALL never write during an NMI, and SHALL add at most one frame of time per write, measured in the Emulator_Test_Harness.
6. WHILE the title screen is shown, WHEN NEW GAME is selected and a valid Save_Record exists, THE Engine SHALL ask for a confirmation before it erases the Save_Slot, and SHALL erase it only WHEN the confirmation is given; WHEN CONTINUE is confirmed, THE Engine SHALL restore the Flag_Bitfield, the Ability_Mask, the Item_Ammo, the maximum values, the lives, and the Respawn_Location from the Save_Record, SHALL set Health to the maximum Health, SHALL leave no Temporary_Weapon, and SHALL perform the Direct_Load of the saved Respawn_Location with no Area_Intro, as Requirement 51, criteria 20 and 16 do.
7. THE Game Over CONTINUE of Requirement 51, criteria 19 to 22 SHALL stay as it is, reading RAM and writing no Save_Record.
8. IF power is lost during a write of a Save_Record, THEN THE Engine SHALL leave the older valid Save_Record usable; THE Emulator_Test_Harness SHALL verify this by cutting the write after every byte of the Save_Record.
9. FOR ALL Save_Records, WHEN the Engine writes a Save_Record and then reads it, THE restored Flag_Bitfield, Ability_Mask, Item_Ammo, maximum values, lives, and Respawn_Location SHALL equal the values at the write (round-trip property).
10. THE Hardware_Test_Checklist SHALL include the save item of Requirement 49, criterion 21.

Effect: new tests (header, two-record choice, corrupt record, power-loss cut at every byte, write time, round trip, CONTINUE restores flags/mask/ammo/lives/Respawn_Location and nothing else); tasks 13A.4 (record, header, read and write), 13A.5 (title menu, write points, erase confirmation), 13A.6 (checklist); design 5.9 and 5.21; RAM budget (the Save_Record is not in the 2 KB RAM; a copy buffer is, size known in 13A.4).

---
## 5. Hardware checklist
### R49.19 and R49.20
CURRENT R49.19: "THE Engine repository SHALL provide an overscan test ROM, built by a documented Build_Tool command, that draws numbered frames at known insets from every screen edge; THE Hardware_Test_Checklist SHALL include an item in which the tester records the number of pixel rows hidden at the top and bottom and of columns hidden at the left and right on the television used."
CURRENT R49.20: "THE results file of criterion 16 SHALL record those four numbers and the television model."

PROPOSED: no text change. Both name "the television used" (one), not a number of televisions. The Everdrive item is added as the next criterion so the numbers stay stable.

### R49.(new 21)
PROPOSED: "THE Hardware_Test_Checklist SHALL include a save item for the Everdrive N8 Pro flash cartridge: play to a Checkpoint, wait for the save, switch the console off, switch it on, select CONTINUE on the title screen, and check that the Player returns to the saved Respawn_Location with the saved Abilities, Item_Ammo, maximum values, and lives, and that a Boss defeated before the save stays defeated; THE tester SHALL record the result in the results file of criterion 16 (the MMC3 of the Everdrive N8 Pro is an FPGA mapper core and not an MMC3 chip, so only that cartridge is tested for this item)."

Effect: `test_harness/hardware/checklist.md` gets the item (13A.6); the user does the test.

---
## Values for 13B.2
| Value | Game_Config field and range | Used by |
|---|---|---|
| Inventory icon capacity and positions | `hud.yaml` inventory area: columns 23 to 30, rows 2 and 3 (up to 16 icons); the number of icons in the Reference_Game follows the key items and Abilities of 13B.1 | R45.22 |
| Weapon icon position | `hud.yaml` weapon icon: column 1, row 2 (2 x 2 Tiles); fixed by the layout | R45.29 |
| Weapon digit positions | `hud.yaml` Weapon_Meter: columns 3 to 4, row 3; two digits | R45.4 |
| Label text | the strings PLAYER and BOSS (`hud.yaml` label graphics, 6 Tiles at most) | R45.3, R45.8 |
| HUD bank budget | 128 Tiles, the sum of the font, labels, bars, digits, weapon icons (4 Tiles each) and inventory icons; the number of weapon graphics is the count of Main_Weapons, Temporary_Weapons and Special_Items from 13B.2 | R45.22 |
| Starting lives | `starting_state.yaml` `lives`, 1 to 9 (R51.7), saved in the Save_Record | R51.9, R52.3 |
| Title menu strings | `text.yaml` keys for NEW GAME, CONTINUE, the erase confirmation text and its choices; each must fit the Title_Safe_Area (R45.25) | R51.13, R52.6 |
| Save write points | the Checkpoint list of the Reference_Game (R44.6) and its Boss list; no number is chosen here | R52.5 |
| Maximum values saved | one byte each for the maximums that exist after 13B.2 (maximum Health and any maximum ammo of a Special_Item) | R52.3 |
| Ability_Mask width | 16 bits now; 24 or 32 if 13B.1 needs more key items (Save_Record size follows) | R52.3 |
| Erase confirmation default | the selected choice, NO or YES (a decision, not a number) | R52.6 |

---
## Conflicts found
Requirements:
- R44.6 and R44.30 record a Checkpoint when the Player enters a Room that contains one; slice-rework-13a.md section 4 writes "a Checkpoint is recorded (an Area change)". R52.5 uses the R44 wording; the user should confirm that Checkpoints are placed at Area changes in the Reference_Game.
- R44.17 and R51.21 say the Continue state is RAM only; amended above (title CONTINUE reads the Save_Record).
- R51.7 ("New Game SHALL begin with the starting lives") and R51.20 (Game Over CONTINUE sets the starting lives): the title CONTINUE uses the saved lives (R52.6). Confirm.
- R51.12, R51.15, R44.1 to R44.5 and others are "(Removed: saves were dropped from the project.)" placeholders; they stay removed. R52 is new text and does not reuse them.
- Glossary Checkpoint ("does not persist across power cycles") and Flag_Bitfield ("resides in RAM"): amended above.
- R47.4 (new game places the Player at the Starting_State) and R14.18 and R14.19 (Direct_Load at respawn and at "New Game") stay valid; title CONTINUE adds a third Direct_Load source and R14.19 should say "or CONTINUE" (wording).
- R45.15, R45.23, R23.13 and R4.14 ("Weapon_Meter as the infinity symbol") follow R45.4 (wording).
- R48.14 and R48.40, R48.47 and R4.22 already await the weapon decisions of catalog-13b.md section 3; the HUD weapon icon needs one graphic for each weapon they define.
- R48.48 ("essential HUD element inside the HUD_Safe_Area") holds with the layout.
- R48 criteria that name a lives counter or a HUD message: none found.

Design (`.kiro/specs/nes-adventure-engine/design/`, `design.md`):
- design.md line 35, "NES 2.0 or iNES 1.0 header: mapper 4, no battery bit and no PRG-RAM"; design.md line 64 row 4 mentions "Continue re-reads SRAM" (history).
- design/05 section 5.9 "Save system (R44)" (marked removed; becomes the Save system of R52), section 5.10 HUD (the lines for the safe area, the item icons R45.21/R45.22 and the "HUD_Message_Line (R45.27)" paragraph at lines 27 to 34), section 5.13 Text (R47: `hud_messages`), section 5.21 "Starting a game (R47.4, R51.5)", "Continue (R51.19 to R51.22)" and "Save_Point interaction".
- design/02 section on modes: the BOOT/TITLE row (title shows "PRESS START", START begins a new game).
- design/03 "Door trigger" paragraph (line 93) if it names the locked-Door message; design/06 table P33 (R44.17) and the Build_Tool-only checks list that names R11.25 checks.

Tasks (`tasks.md`):
- Task 1 header bullet (line 43: "no battery bit and no PRG-RAM") and its test.
- Task 12 ("Title, lives and Checkpoints": 12.4 lost Continue and the erase confirmation; 12.5 title text "PRESS START").
- Tasks 13.1 to 13.x that built the HUD_Message_Line (bullets near lines 389, 559, 562, 565, 603 and the `hud_messages` carry), task 14.1 (per-gate message override) and the carried bullets near lines 729 and 733 (`gate_blocked()`, `locked_door`): superseded by 13A.11.
- 13A.3 (the lasso upgrade must live in the Flag_Bitfield or the Ability_Mask for R52.4; the Item effect `upgrade_main_weapon` of line 651 says "survives a save" and fits only if it sets a flag or an Ability bit).
- 13A.4 to 13A.6 (R52, header, title menu, checklist) and 13A.11, 13A.12 (sections 1 and 3 here); task 13A.10 (key items in the Ability_Mask; the 16-bit limit).
- tasks that carry ROM pins: every ROM pin moves once for the header change (R1.5), as in feature-removals.md item 16 for the earlier removal.

---
## Applied
Applied to `.kiro/specs/nes-adventure-engine/requirements/` (`requirements.md` is an index of files, not of criteria; unchanged). Answers used: (1) a Save_Record is written at every Checkpoint recorded (R44.6, R44.30) and at a Boss defeat (R52.5 as drafted); (2) title CONTINUE gives the starting lives, so lives are not in the Save_Record; (5) the erase confirmation selects NO by default.
| Entry | File and criterion |
|---|---|
| 1 HUD | 07: R45.1, R45.3, R45.4, R45.8, R45.22 replaced; R45.28 loses "and of the HUD_Message_Line"; R45.29 new. 00: HUD, Weapon_Meter |
| 2 Lives | 08: R51.9 replaced |
| 3 Message line | 07: R45.27 "(Removed...)" plus the Config_Error clause; 02: R11.25 replaced; 00: HUD_Message_Line "(Removed...)" |
| 4 Saves | 00: Save_Slot, Save_Record, Sequence_Counter new (after Respawn_Location); Checkpoint, Flag_Bitfield amended. 01: R1.5. 08: R51.1, R51.2, R51.5, R51.13, R51.21; R52 new (after R51, after a "---"). 06: R44.17 |
| 5 Hardware | 08: R49.21 new (R49.19, R49.20 unchanged) |
Numbers R45.29, R49.21 and R52 were free (last criteria were 28, 20 and Requirement 51).
Deviations (all from the user's answers):
- Save_Record glossary entry, R52.3, R52.9 and R49.21: "lives" removed. R52.3 says explicitly that the lives are not held.
- R52.6: CONTINUE sets the lives to the starting lives; the confirmation has NO selected by default and erases only on YES.
- R49.21: "saved ... lives" became "with the starting lives".
- R45.22: the draft had proposed text, so it was applied (the user's list named it as having none).
Not applied (no proposed text or wording only): the "infinity symbol" wording of R45.15, R45.23, R23.13, R4.14 (a grep finds no "infinity" left in the requirements files, so nothing to change); R14.19 ("or CONTINUE"); R6.4; R51.7 note on lives; R47.4 (no change).
