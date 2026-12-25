# Configured game flow: screens with graphics, optional saves, levels and endings
Status: APPROVED by the user with the recommendations (decisions A to F as recommended; every page of the ending is seen). Applied: the glossary (Screen_Picture, Screen_Page, Credits_Page, Save_Point; Story_Scroll replaced), R55 (new, requirements/08), R51.1 to R51.4, R51.6, R51.13, R51.24, R52.1, R52.5, R52.11, R52.12, R32.3, R32.4, R32.11, R45.25, design/02, design/05, design 1.3, and task 15F in tasks.md (before 15E). Later with the user: R55.11 (Area_Intro pictures); the reachability key of R32.11 moved from 15F.5 to task 16.1.
Related: `engine-features-for-every-game.md` (R2.10, R2.11, design 1.3: if it is in the config, it is built into the game, with no build option), task 15D.1 (the plain build command builds the game), task 15C.2 (CC-BY credit lines).
## What the user asked (2026-12)
1. The title screen allows graphics, configured by the game.
2. The story is optional and allows graphics.
   - Amended by the user: the story, the ending and the credits do not scroll. Each is a sequence of screens that fade from one to the next, and each screen shows for a configured number of seconds.
3. The Ready_Screen is always shown, with the lives left, and allows graphics.
4. Play starts in the Room the designer chooses in the config.
5. Rooms are linked as today, with all of today's build checks.
6. The game flows from state to state, starting with the title screen, as the config says.
7. Saving, loading and CONTINUE are optional; a game has them only if its config asks for them, and the other config files name the points where a save happens.
8. "By level" games: a set of Rooms that ends in a Boss encounter; a level change is an Area change (the Area name is shown, then the Player is dropped in the new level).
9. Defeating a Boss can open a chosen subset of the Room's exits, including a door that was not open before; per door, that door is either visible but locked, or hidden, until the defeat.
10. A final Boss can win the game: an ending state with graphics and text, then credits shown page by page, then the title screen.
11. No build flags lock any of this: if it is in the config, it is built into the game.
## What exists today
| Item | Today | Change |
|---|---|---|
| Title screen | text.yaml `title` on row 17 and "PRESS START" on row 19 in the HUD font on black, title music (R51.1, R51.2, flow.c) | add a picture and text positions |
| Story_Scroll | optional already: no `story` in text.yaml, no scroll (R51.4); idle time and speed in physics.yaml | replaced by story pages: screens that fade into each other, each with a picture, texts and seconds |
| Ready_Screen | always shown: ready text, lives, ready jingle, ready time (R51.6) | add a picture and text positions |
| Starting Room | starting_state.yaml `room`, `entry_x`, `entry_y` | none |
| Room links and checks | Doors, Doorways, connections.yaml and their build checks | none (the new Boss exits get checks, below) |
| Flow order | fixed in flow.c: title, story, Ready_Screen, play, Game Over with CONTINUE or END, ending, title | the order stays; each screen is configured, and the optional ones are left out when not configured (decision A) |
| Saves | always on: battery bit and 8 KB PRG-RAM (R52.1), CONTINUE on the title when a Save_Record exists (R51.2), saves at every Checkpoint and every Boss defeat (R52.5) | optional; save points named in the content |
| Levels | an Area change through a Door or Doorway already shows the Area_Intro (the Area name) | none: a level is an Area |
| Boss exits | entering seals every exit (R32.2); the defeat unseals every sealed exit (R32.3) | per exit: open after the defeat or stay sealed; new exits that appear after the defeat, locked or hidden |
| Winning | game.yaml `win: {boss: ...}`, text.yaml `win` and `win_line`, the `win_jingle`, then the title on START (R51.23, R51.24) | an ending state with a picture and text, then credits pages, then the title |
## The design
### 1. Screen pictures
- A screen picture is a 256 x 240 PNG in the game's `graphics/` folder. The Build_Tool converts it to a nametable (960 Tile cells), an Attribute_Table (64 bytes) and its own CHR (the background pattern table, 4 KB, two 2 KB MMC3 banks through R0 and R1). The picture's colours become up to 4 background palettes of 3 colours plus the shared backdrop.
- The text of the screen is drawn over the picture in the font of the game. The font Tiles are placed in the same 4 KB as the picture, so the picture gets 256 minus the font Tiles (the Build_Tool reports the number). Identical Tiles are merged.
- Build checks (Config_Errors that name the file, the screen and the number): more unique Tiles than fit next to the font; more than 4 palettes or more than 3 colours plus the backdrop in one 16 x 16 pixel attribute area; a picture of the wrong size; a text position outside the Title_Safe_Area (R45.25) or a text that overlaps the screen's edge.
- A screen without a picture keeps today's black background, so the existing games stay as they are.
- Cost: about 5 KB of ROM per picture (4 KB CHR at most, 1 KB nametable and attributes, less after merging). The CHR ROM of the MMC3 board holds up to 256 KB; the Limit_Report gets a line for the screen pictures.
- Each screen is drawn while the screen is black (rendering off), as the title and the Ready_Screen are drawn now, so no IRQ or split is needed and the HUD is not shown on these screens.
### 2. The screens file
A new optional Game_Config file `config/screens.yaml`, one entry per screen. Every key is optional; a missing screen or key keeps today's behaviour.
```yaml
title:
  picture: graphics/title.png
  texts:                       # each text: a key of text.yaml and a Tile position (column, row)
    - {text: title, at: [6, 4]}
    - {text: press_start, at: [10, 22]}
  menu_at: [11, 20]            # NEW GAME / CONTINUE (CONTINUE only with saves, section 4)
  music: title                 # moves from audio.yaml title_music (audio.yaml keeps working, decision C)
story:                         # optional; without it the title never starts a story
  idle_seconds: 15             # the title idle time; moves from physics.yaml title_idle_frames (decision C)
  pages:                       # shown in order, a fade between each two, then back to the title
    - {picture: graphics/story1.png, texts: [{text: story.p1, at: [3, 20]}], seconds: 6}
    - {picture: graphics/story2.png, texts: [{text: story.p2, at: [3, 20]}], seconds: 6}
ready:                         # always shown; the lives are always drawn
  picture: graphics/ready.png
  texts: [{text: ready, at: [11, 12]}]
  lives_at: [14, 15]
  frames: 180
ending:                        # only with a win condition (section 6); the same page form as the story
  pages:
    - {picture: graphics/ending.png, texts: [{text: win, at: [11, 6]}, {text: win_line, at: [4, 8]}], seconds: 8}
credits:                       # after the ending; the same page form; the CC-BY page is added after these
  picture: graphics/credits.png   # the default picture of a page that names none
  pages:
    - {texts: [{text: credits.p1, at: [4, 10]}], seconds: 5}
    - {texts: [{text: credits.p2, at: [4, 10]}], seconds: 5}
```
The Game Over screen gets the same keys (decision B). The flow order stays fixed (decision A).
**Pages.** The story, the ending and the credits are each a list of pages. A page has an optional picture (or the list's default picture, or black), its texts at Tile positions, and `seconds` (1 to 60). The Engine shows a page for its seconds (60 frames a second on NTSC), fades it to black over the fade duration of the Fade_Transition, draws the next page while the screen is black, and fades it in. Nothing scrolls. Buttons: on the story, any button returns to the title (as R51.4 today); on the ending and the credits the buttons are ignored, so every page is shown (decision F).
### 3. The flow
title, then (after the idle time, only if `story` exists) the story pages and back to the title; NEW GAME or CONTINUE, then the Ready_Screen, then play in the starting Room (or the saved Respawn_Location on CONTINUE); a death with lives left goes to the Ready_Screen; Game Over offers CONTINUE or END as today (R51.19 to R51.22, no Save_Record); the win condition goes to the ending, then the credits pages, then the title.
### 4. Optional saves
- `game.yaml` gets `saves: true` (default false). With `saves: false` the ROM has no battery bit, no PRG-RAM, no save code and no CONTINUE on the title; the Game Over CONTINUE stays (it reads RAM only).
- Save points are named in the content, not by the Engine:
  - a Checkpoint placement: `save: true`;
  - a Boss in bosses.yaml: `save_on_defeat: true`;
  - an Item in items.yaml: `save_on_collect: true`;
  - an Area in areas.yaml: `save_on_enter: true` (a level start).
- Build checks: a save point in a game with `saves: false` is a Config_Error naming the file and the key; `saves: true` with no save point is a Build_Tool warning (the game would never write a Save_Record).
- What a Save_Record holds and how it is written stays as R52.2 to R52.9.
- Existing games: the template and dust_and_iron have saves today. To keep their behaviour they get `saves: true` and `save: true` on their Checkpoints and `save_on_defeat: true` on their Bosses, which is exactly today's R52.5; their ROMs keep their bytes (to be proven by the pins).
### 5. Boss exits and levels
- A level is an Area. A level change is a Door or Doorway into a Room of another Area, which already shows the Area_Intro (the Area name) and drops the Player at the entry point. Nothing new is needed for that.
- Each Door or Doorway in a Boss Room gets an optional key `after_boss`:
  - `open` (default, today's R32.3): sealed during the fight, open after the defeat;
  - `sealed`: stays sealed after the defeat (until the Room is entered again with the Boss defeated, when R32.4 leaves exits unsealed; decision D);
  - `appears_locked`: drawn as a locked door before and during the fight, opens after the defeat;
  - `appears_hidden`: not drawn and not usable before the defeat, appears and opens after it.
- The doors that change are drawn with the per-Room Metatile twins (D9) and the redraw of the Ability_Gates (`gate_redraw`), keyed on the Boss's Defeated_Flag.
- Build checks: `after_boss` outside a Boss Room is a Config_Error; a Boss Room whose exits are all `sealed` after the defeat is a Config_Error (the Player would be trapped); the target of an `appears_*` exit must exist and lead on, and the reachability check (task 16.1) treats the Defeated_Flag as a key that opens these exits; an `appears_locked` door needs a locked picture (a Metatile named in its placement).
### 6. Winning, the ending and the credits
- The win condition stays `game.yaml` `win: {boss: <name>}` (R51.23). The Boss named there is the final Boss.
- After the defeat (R51.24's 90 frames and the fade), the ending pages are shown one after the other with fades between them, with the `win_jingle` or the ending music.
- Then the credits pages, in the same way: each page is one or more texts of text.yaml over its picture (or the credits picture), for its seconds.
- The Build_Tool adds a page of the CC-BY credit lines of the game's audio and graphics library entries (task 15C.2) after the game's own pages. A CC-BY asset in a game with no credits screen is a Config_Error, so a game never ships without the credit its license asks for.
- After the last page the game returns to the title screen (R51.21 for the next New Game).
- `win` and `win_line` of text.yaml keep working as the ending text of a game without an `ending` screen (one page, as today).
- Existing story texts: `checkpoint_world`, `flow_sound` and `key_world` have a `story` text in text.yaml (no game sets `story_scroll_step`). A plain `story` text keeps working as one page of the text on black, shown for the old scroll's length (decision C); the Story_Scroll tests are rewritten for pages, none removed or loosened.
## Requirement changes (exact text for approval)
**Glossary** (requirements/00), new entries:
> - **Screen_Picture**: A 256 x 240 PNG of the Game_Project that the Build_Tool converts into a background nametable, Attribute_Table and CHR, drawn behind the text of a configured screen (the title screen, the Story_Scroll, the Ready_Screen, the Game Over screen, the ending screen and the Credits_Pages).
> - **Save_Point**: A place in the content (a Checkpoint placement, a Boss defeat, an Item collection or an Area entry) that the Game_Config marks as a moment to write a Save_Record.
> - **Screen_Page**: One full screen of the story, the ending or the credits: an optional Screen_Picture and texts at configured positions, shown for a configured number of seconds and joined to the next Screen_Page by a fade through black. Nothing scrolls.
> - **Credits_Page**: A Screen_Page of the credits, shown after the ending.
**New Requirement 55: Configured screens** (requirements/08, after Requirement 52; 53 is unused and 54 is Drifting Metatiles, so the next free number is 55):
> 1. THE Game_Config SHALL accept an optional screens file that names, for the title screen, the Story_Scroll, the Ready_Screen, the Game Over screen, the ending screen and the credits, an optional Screen_Picture, the position (Tile column and row) of each text, and the timing values of that screen; WHERE a screen or a value is not configured, THE Engine SHALL show that screen as it does without the screens file.
> 2. THE Build_Tool SHALL convert each Screen_Picture into a nametable, an Attribute_Table and CHR that share one background pattern table with the font of the game, and SHALL emit a Config_Error naming the file, the screen, and the number WHEN the Screen_Picture is not 256 x 240 pixels, needs more unique Tiles than fit beside the font, or needs more than 4 background palettes or more than 3 colours plus the backdrop in one 16 x 16 pixel area.
> 3. THE Build_Tool SHALL emit a Config_Error naming the screen and the text key WHEN a configured text position places any part of the text outside the Title_Safe_Area (Requirement 45, criterion 25).
> 4. WHEN a configured screen is shown, THE Engine SHALL draw its Screen_Picture and its texts while rendering is off, and SHALL show no HUD_Band on that screen.
> 5. WHEN the win condition is met, THE Engine SHALL show the ending's Screen_Pages and then the Credits_Pages in order, each for its configured seconds (1 to 60), with a fade through black over the fade duration between each two, SHALL ignore the controller during them, and SHALL then show the title screen.
> 8. WHILE the story is shown, THE Engine SHALL show its Screen_Pages in order, each for its configured seconds, with a fade through black between each two, and SHALL return to the title screen after the last one or WHEN any button is pressed; THE Engine SHALL NOT scroll any story, ending or credits text.
> 9. THE Build_Tool SHALL emit a Config_Error naming the screen, the page, and the permitted range WHEN a page's seconds are outside 1 to 60, or WHEN a page has neither a Screen_Picture nor a text.
> 6. THE Build_Tool SHALL add a Credits_Page with the credit line of every CC-BY asset the game uses, and SHALL emit a Config_Error naming the asset WHEN the game uses a CC-BY asset and defines no credits.
> 7. THE Limit_Report SHALL list the ROM bytes and the CHR bytes of the Screen_Pictures.
**Requirement 51** (game flow), changed criteria:
> 1. ... THE Engine SHALL show the title screen with the title text, the menu of criterion 2, the Screen_Picture of the title screen where one is configured (Requirement 55), and the title music ...
> 2. ... CONTINUE SHALL be offered, and selected first, only WHERE the game has saves (Requirement 52, criterion 11) and a valid Save_Record exists ...
> 3. and 4.: the story begins after the title idle time only WHERE a story is configured (unchanged), and is shown as Screen_Pages (Requirement 55, criterion 8) instead of a scroll; the scroll step value is removed.
> 6. WHILE the Ready_Screen is shown, THE Engine SHALL display the ready text, the remaining lives, and the Screen_Picture of the Ready_Screen where one is configured, at the configured positions ...
> 24. ... SHALL show the ending screen (Requirement 55, criterion 5) ...
**Requirement 52** (saves), changed and new criteria:
> 11. (new) THE Game_Config SHALL accept in the game file an optional `saves` value (default false). WHILE `saves` is false, THE Build_Tool SHALL build a ROM without the battery bit, without PRG-RAM, and without the save code, and THE Engine SHALL offer no title CONTINUE; criteria 1 to 10 apply only WHERE `saves` is true.
> 1. WHERE the game has saves, THE iNES header SHALL set the battery bit and declare 8 KB of PRG-RAM ...
> 5. WHEN the Player reaches a Save_Point, THE Engine SHALL write a Save_Record ... (replaces "WHEN a Checkpoint is recorded ... and WHEN a Boss is defeated").
> 12. (new) THE Game_Config SHALL accept the Save_Point keys `save` on a Checkpoint placement, `save_on_defeat` on a Boss, `save_on_collect` on an Item and `save_on_enter` on an Area; THE Build_Tool SHALL emit a Config_Error naming the file and the key WHEN a Save_Point is set in a game whose `saves` is false, and a warning WHEN `saves` is true and no Save_Point is set.
**Requirement 32** (Bosses), changed and new criteria:
> 3. ... unseal the Room's exits WHERE the exits were sealed and their `after_boss` value is `open`, open the exits whose `after_boss` value is `appears_locked` or `appears_hidden` ...
> 11. (new) THE Game_Config SHALL accept on every Door and Doorway of a Boss Room an optional `after_boss` value: `open` (default), `sealed`, `appears_locked` (drawn locked until the defeat) or `appears_hidden` (not drawn and not usable until the defeat); THE Build_Tool SHALL emit a Config_Error naming the Room and the exit WHEN `after_boss` is set outside a Boss Room, WHEN no exit of a Boss Room is usable after the defeat, or WHEN an `appears_locked` exit names no locked Metatile.
## Design changes
- design/05 (progression, saves, presentation): the screens file, the Screen_Picture conversion and its CHR layout, the flow of section 3, the optional saves and Save_Points, the ending and Credits_Pages.
- design/02 (runtime and video): the screen draw with rendering off and the CHR banks of a Screen_Picture.
- design/05 Boss Room entry: the `after_boss` values and their redraw through the Metatile twins and `gate_redraw`.
- design 1.3: the new keys are content symbols (`SAVES` from `saves: true`, `SCREENS` from a screens file, `BOSS_EXITS` from an `after_boss` value), set by the Build_Tool from the config, never by a build option.
## Tasks (proposed task 15F, inserted before 15E so that the catalogue and the everything-on game include it)
| Sub-task | What | Verify (short) |
|---|---|---|
| 15F.1 | Screen_Picture conversion: PNG to nametable, attributes and CHR beside the font; the checks of R55.2 and R55.3; the Limit_Report line | Host tests per check with exact error texts; two builds byte-identical |
| 15F.2 | The screens file and the title screen with a picture, text positions and the menu | Harness: the title picture equals the converted PNG pixel for pixel; texts at their positions; a game without screens.yaml keeps its bytes |
| 15F.3 | Screen_Pages: the story as pages with fades (optional), and the Ready_Screen with a picture (always, with the lives) | Harness: each page shows for its seconds (frame count), the fade between pages, a button returns to the title, no story without the key; lives drawn; the old one-text stories still play |
| 15F.4 | Optional saves and Save_Points (R52.11, R52.12); the template and dust_and_iron get `saves: true` and today's Save_Points | Host: the checks; a `saves: false` ROM has no battery bit and no PRG-RAM; Harness: a save at each Save_Point kind; the existing save tests pass unchanged; the template and dust_and_iron keep their bytes |
| 15F.5 | Boss exits `after_boss` (R32.3, R32.11) and their build checks, the reachability key | Host: the checks; Harness: each value before, during and after the fight |
| 15F.6 | The ending and credits as Screen_Pages, the CC-BY page, the return to the title (R55.5, R55.6) | Harness: the ending, each page in order, the title; Host: the CC-BY check |
| 15F.7 | A by-level demo game `games/levels`: two levels (Areas), each ending in a Boss Room whose level exit is `appears_locked` or `appears_hidden`, the second Boss the final Boss, title, story, Ready_Screen, ending and credits with pictures, saves on | Harness: a headless run through both levels to the credits and back to the title, zero lag frames; the Mesen command for the user |
| 15F.8 | Group check | the 15F tests with the flow, save and Boss tests and the pins |
Order of work after approval: 15A, 15C, 15B, 15D, 15F, 15E.
## Decisions for the user
- **A. Flow order.** Recommended: the order of section 3 stays fixed and each screen is configured or left out (story, ending and credits optional; title, Ready_Screen and Game Over always). Alternative: a fully configurable state graph in the config (any screen can follow any other). The fixed order covers every case you named, including by-level games, and is much smaller to build and check; the graph can be added later without breaking the screens file.
- **B. Game Over screen.** Recommended: it gets the same picture and text keys as the others (same code, small cost). You did not ask for it.
- **C. Old keys.** Recommended: `title_music` (audio.yaml) and `title_idle_frames`, `ready_frames` (physics.yaml) keep working (`story_scroll_step` is removed: nothing scrolls and no game sets it; the Build_Tool reports it as an unknown key), and screens.yaml values win when both are set; the Build_Tool warns about the old place. No game breaks.
- **D. `sealed` after a later visit.** Recommended: when the Room is entered again with the Boss defeated, a `sealed` exit stays sealed (it is a one-way level end), and only `open` and `appears_*` exits are usable. This changes R32.4 for `sealed` exits only.
- **F. Buttons during the pages.** Recommended: on the story any button returns to the title (as today); on the ending and the credits the buttons are ignored so every page is seen. Alternative: a button skips to the next page.
- **E. Area_Intro picture.** Changed by the user: supported. screens.yaml `area_intro` (default picture, `name_at`) and areas.yaml `intro_picture` per Area (R55.11, task 15F.3). The destination Room is written after the intro picture, in the black frames before the fade-in.
