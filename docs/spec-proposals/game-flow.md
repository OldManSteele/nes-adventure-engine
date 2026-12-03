# Proposal: game flow, lives, respawn and Miniboss trigger (not applied)

Status: draft for the user's approval. Nothing in `.kiro/specs/` has been changed. Decisions already given by the user (2026-12-03): keep the two Save_Slots (crash-safe pair) and "New Game" / "Continue"; Boss title card on first entry only; 3 lives; extra life Items; Game Over at 0 lives returns to the title; death does not revert the world; Health is restored to full on death, Ammo is not; Checkpoints at the start of some Rooms (not every Room); on death the Player returns to the last Checkpoint even if that means walking through finished Rooms (they stay explored on the Minimap); a Miniboss seals the Room when it appears on screen; the title idles 15 seconds before the story scroll; the title music keeps playing.

## 1. The flow in one picture

```
power on -> TITLE (music) --15 s idle--> STORY SCROLL --any button or end--> TITLE
TITLE: New Game / Continue (shown only if a Valid_Save_Record exists)
  New Game or Continue -> READY (jingle, about 3 s) -> Direct_Load -> PLAY
PLAY: Health 0 -> death scene -> lives - 1
        lives > 0 -> READY -> Direct_Load at the active respawn location -> PLAY
        lives = 0 -> GAME OVER -> TITLE
```

The active respawn location is: the Starting_State position after New Game, the saved position after Continue, otherwise the most recent Save_Point, Auto_Save or Checkpoint (R44.6, R44.30, unchanged).

## 2. New Requirement 51: Game Flow, Lives, and Respawn (file 07-presentation-and-reference-game.md, after Requirement 50)

User story: As a player, I want a title screen, a clear start, lives, and a fair respawn, so that a defeat costs me progress in the right place and nothing else.

1. WHEN the NES is powered on, or WHEN Game Over ends, THE Engine SHALL show the title screen with the title text, the menu entries New Game and Continue (Continue only WHERE a Valid_Save_Record exists, Requirement 44, criterion 2), and the title music of the audio file playing; the cursor SHALL start on Continue WHERE it is shown and on New Game otherwise (assumption stated for review).
2. WHILE the title screen is shown, THE Engine SHALL move the cursor with up and down and SHALL select the entry with A or Start.
3. WHILE the title screen is shown and no button has been pressed for the title idle time (physics file, 300 to 3600 frames, default 900 frames, which is 15 seconds), THE Engine SHALL begin the Story_Scroll: the story text of the text file scrolls upward over the title background, one pixel every N frames (physics file, N 1 to 8, default 2), with the title music playing on without a restart.
4. WHEN any button is pressed during the Story_Scroll, or WHEN the story text ends, THE Engine SHALL return to the title screen with the cursor where it was, SHALL treat the press as no menu selection, and SHALL restart the idle time; WHERE the text file defines no story text, THE Engine SHALL never begin a Story_Scroll.
5. WHEN New Game is selected (Requirement 44, criterion 4) or Continue is selected (Requirement 44, criterion 3), THE Engine SHALL show the Ready_Screen and then Direct_Load the respawn location of Requirement 51, criterion 8.
6. WHILE the Ready_Screen is shown, THE Engine SHALL display the ready text and the remaining lives, SHALL play the ready jingle of the audio file, SHALL ignore the controller, and SHALL end after the ready time (physics file, 60 to 600 frames, default 180 frames).
7. THE Game_Config Starting_State SHALL define the starting lives (1 to 9, default 3) and THE Engine SHALL hold lives as one byte capped at 9; the lives SHALL not be stored in a Save_Record, and New Game and Continue SHALL each begin with the starting lives (assumption stated for review).
8. THE active respawn location SHALL be the Starting_State Room and entry position after New Game, the saved Room and position after Continue, and afterwards the position of the most recent Save_Point interaction, Auto_Save, or Checkpoint (Requirement 44, criteria 6 and 30).
9. THE Game_Config SHALL accept the Item effect type extra life (adds one life, capped at the maximum, plays the extra life sound) and THE HUD SHALL display a lives counter WHERE the HUD file defines the element.
10. IF the Player's Health reaches zero (damage, a hazard, a Bottomless_Pit, or drowning), THEN THE Engine SHALL play the death animation and the death sound, SHALL subtract one life, and SHALL then, WHEN the lives are greater than zero, show the Ready_Screen and Direct_Load the active respawn location, and WHEN the lives are zero, show the Game Over screen (game over text and game over jingle, game over time 60 to 600 frames, default 240) and return to the title screen.
11. WHEN the Player respawns after a death, THE Engine SHALL set Health to the maximum Health, SHALL leave Ammo, Maximum_Breath, the Ability_Mask, every maximum value, the Flag_Bitfield (every Collected_Flag and Defeated_Flag), and the explored-Room bitmask unchanged, SHALL refill the Breath_Timer, and SHALL load the Room by the Room load rules (Enemy_Placements armed, Boss or Miniboss created at full Health WHILE its Defeated_Flag is clear, Placed_Items created WHILE their Collected_Flag is clear).
12. WHEN the Player continues after Game Over, or selects Continue at any time, THE Engine SHALL restore the state of the newest Valid_Save_Record (Requirement 44, criterion 3), so that every flag collected or defeated since that save is lost.
13. THE Build_Tool SHALL emit a Config_Error naming the Game_Config file, the field, and the permitted range WHEN the starting lives, the title idle time, the scroll step, the ready time, or the game over time lies outside its range, or WHEN the text file lacks the title, ready, or game over text.
14. FOR ALL death sequences, the lives SHALL decrease by exactly one per death and SHALL never be below zero, Game Over SHALL occur if and only if the lives reach zero, and Ammo, the Ability_Mask, and the Flag_Bitfield SHALL equal their values before the death (invariant property).

## 3. Edits to existing requirements

| Where | Now | Proposed |
|---|---|---|
| R40.1 (Starting_State) | initial maximum Health, maximum Ammo, base maximum breath | add "and starting lives (Requirement 51, criterion 7)" |
| R40.2 | respawn at the most recent Save_Point with Health restored | "IF the Player's Health reaches zero, THEN THE Engine SHALL apply Requirement 51, criteria 10 and 11." |
| R32.6 (Boss death) | respawn at Save_Point, Boss at full Health, flags restored to Saved_Flag_State | "WHEN the Player dies during a Boss or Miniboss encounter, THE Engine SHALL apply Requirement 51, criteria 10 and 11; the Boss or Miniboss is created at full Health when its Room next loads WHILE its Defeated_Flag is clear (criterion 4)." R32.7 (title card on first entry only) stays. |
| New R32.9 | none | "THE Build_Tool SHALL emit a Config_Error naming the Tiled_Map file and the placement WHEN a Room with a Boss placement holds an Enemy_Placement, a Placed_Item, a Save_Point, or a Checkpoint; Hazard_Markers and the Boss reward are allowed (assumption stated for review)." |
| R38.1 (story) | "Minibosses that guard individual Rooms" | "Minibosses that wait in Rooms, typically at the far end of a longer Room" |
| R38.6 | seal the exits WHEN the Player enters the Room | "WHERE the seal-exits flag is TRUE, WHEN the Miniboss is not defeated and its hitbox first overlaps the Camera_View after the Room loads, THE Engine SHALL seal the Room's exits (Requirement 32, criterion 2, Requirement 11, criterion 10) and begin the Miniboss music WHERE one is defined, WHEN the Miniboss is defeated THE Engine SHALL unseal the exits; WHILE the Miniboss has not appeared, THE Engine SHALL hold it inactive (no update, no contact damage)." |
| R38.18 | sealed iff Miniboss present and not defeated | "sealed iff the Miniboss has appeared on screen and is not defeated" |
| R41.3 | Evictable_Drop: restore Health or restore Ammo | add "or extra life" (a Placed_Item extra life stays Protected by R41.2) |
| R44.17 | on death, restore flags and state from SRAM | "THE Engine SHALL restore the Flag_Bitfield, Ability_Mask, maxima, and explored-Room bitmask from a Valid_Save_Record only on Continue and New Game, and SHALL leave them unchanged on death." |
| R44.21 | item exists again after death | "FOR ALL Placed_Items, Boss rewards, and Miniboss rewards: WHEN the Player collects the Item and dies, THE Item SHALL stay collected; WHEN the Player then reaches a Save_Point or Auto_Save, THE Item SHALL stay collected after Continue; WHEN the Player collects it, reaches Game Over, and selects Continue from an older save, THE Item SHALL exist again (flag persistence property)." |
| R44.24 | "so that a later death restores the acquired Ability" | "which are then the Saved_Flag_State that Continue restores" |
| New R44.31 | none | "IF a Checkpoint position places the standing Player_Hitbox on a solid Metatile or a Doorway trigger region, THEN THE Build_Tool SHALL emit a Config_Error naming the Tiled_Map file and the Checkpoint." |
| R43.5 | "...persists across Room exit, death before saving, and reload" | unchanged (still true) |
| R45.1 (HUD elements) | Health bar, Ammo counter, ... | add "lives counter" |
| R46.1 (audio) | title music, events | add the ready jingle, the game over jingle, and the extra life sound |
| R47.1 (text) | title text, menu labels, ... | add the story text, ready text, and game over text |
| R48 (Reference_Game) | | New criterion: starting lives 3; at least one extra life Item; at least one Checkpoint in each Area at the start of a Room; a story text; a ready and a game over jingle; each Boss Room holds only its Boss; at least one Miniboss at the far end of a scrolling Room |
| Glossary | | add Lives, Ready_Screen, Story_Scroll, Game_Over, Respawn_Location; change Saved_Flag_State to "the state of the newest Valid_Save_Record that Continue restores" |

## 4. Design changes

* design/02 section 3.4 mode table: add STORY, READY, GAME_OVER; DEATH leads to READY (lives left) or GAME_OVER. Title music runs through TITLE and STORY.
* design/05 section 5.21: add "Title, story and ready" and "Death and respawn" flows; replace the Save_Point respawn text. Boss Room entry: the title card still plays on first entry only.
* RAM: lives (1), respawn location (Room 1, x 2, y 2), title idle counter (2), story scroll position (2), game-over and ready timer (2): about 10 bytes. Add the rows to `ram-budget.md` (the reserve is projected at 229 to 297 against 205).
* design/04 5.7 and 5.18: Miniboss activation by Camera_View overlap; inactive until then.

## 5. Task changes

* 12.2 "Continue, New Game, corrupt-save handling, death restore from SRAM, Checkpoints and Auto_Save": drop the death restore and its Verify ("death restores from SRAM" becomes "death leaves flags unchanged"); requirements: remove R44.17 as a restore, add R44.31.
* New 12.4 "Implement the title screen, Story_Scroll, Ready_Screen, lives, death sequence and Game Over" (R51.1 to R51.14, R40.1, R40.2, R41.3); the old 12.4 group check becomes 12.5. Verify: harness test boots to the title, idles 900 frames and sees the scroll, a button press returns to the title and the music did not restart; New Game goes Ready then PLAY; three deaths give Game Over and the title; Ammo unchanged and Health full after a death; flags unchanged after a death; Continue after Game Over restores the older flags.
* 11.6 group check text: "death, respawn and Continue" stays, but the expected flag table changes (flags unchanged on death).
* 19.2 "Checkpoint respawn and Boss death flow": Verify "Boss death restores flags" becomes "Boss death leaves flags unchanged and the Boss is recreated at full Health on the next load".
* 17.6 Minibosses: Verify "exits sealed if and only if the Miniboss is alive" becomes "sealed if and only if the Miniboss has appeared and is alive".
* 11.1 Boss tasks: add the Boss Room content check (R32.9).
* 23.1 Reference_Game config: add the R48 additions.

## 6. Assumptions to confirm (also marked in the text)

1. The cursor starts on Continue when it exists.
2. Lives are not saved. New Game and Continue both start with 3.
3. Breath is refilled on respawn.
4. "New Game" erases both save slots (R44.4, unchanged) with no confirmation prompt. This can destroy a save by one wrong press. A confirmation ("Erase saved game?") is recommended but not drafted.
5. A Boss Room allows Hazard_Markers and the reward but nothing else.
6. Ready time 3 seconds, game over time 4 seconds, scroll one pixel every 2 frames.
