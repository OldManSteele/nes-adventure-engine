# Proposal: the win condition and the ending screen (follow-up of task 14.2)
Status: BUILT after task 14.2 at the user's request ("the game needs an end ... make sure the engine allows for every game to have a win condition followed by the end phase showing a screen displaying that you have won"). The user approved the requirement text below ("go with all recommendations"); it is Requirement 51, criteria 23 to 25. Only the Boss kind of win condition is built.
## 1. What a game declares
- `config/game.yaml` `win: {boss: <Boss name>}`: the defeat of that Boss ends the game. Optional: a game without it has no end, and its ROM does not change (the ending code is compiled only with `WIN_FLAG`).
- `config/text.yaml` `win` (default `YOU WIN`) and `win_line` (default `THANKS FOR PLAYING`): the two lines of the ending screen, at most 28 characters of the HUD font each (the Title_Safe_Area check of the other flow texts).
- `config/audio.yaml` `win_jingle` (a track, optional): the music of the ending screen; without it the screen is silent.
- Config_Error: a `win.boss` that no Room places (`config/game.yaml`, `win.boss`). An unknown Boss name is the Schema's reference error.
## 2. What the Engine does (`flow.c`, `flow_menu.c`, `game.c`)
1. When the win Boss's Defeated_Flag becomes set during play (the defeat at the end of its defeat animation; the defeat's save request is written first), the flow enters FL_WIN: the picture is held for 90 frames (WIN_DELAY_FRAMES) with no gameplay.
2. Then the playfield fades to black and the ending screen shows (fl_mode FM_WIN): `win` in tile row 17, `win_line` in row 19, the HUD_Band hidden, the `win_jingle` playing.
3. START is ignored for 120 frames (WIN_MIN_FRAMES); then START shows the title, as END does on the Game Over screen. A New Game starts from the Starting_State.
4. The flag is read when every fade into play ends, so a CONTINUE of a record saved after the win does not end the game again.
## 3. Proposed requirement text (Requirement 51, new criteria 23 to 25)
- 23. THE Game_Config SHALL accept in the game file an optional win condition `win` naming a Boss (`boss`), the text file the optional texts `win` and `win_line` (defaults YOU WIN and THANKS FOR PLAYING, the width rule of criterion 13 and Requirement 45, criterion 25), and the audio file an optional `win_jingle`; IF the named Boss is placed in no Room, THEN THE Build_Tool SHALL emit a Config_Error naming the game file and the field.
- 24. WHEN the Defeated_Flag of the win Boss becomes set during play, THE Engine SHALL hold the picture for 90 frames with no gameplay, SHALL fade the playfield to black, and SHALL show the ending screen with the `win` text, the `win_line` text and the `win_jingle`, with no HUD; WHEN Start is pressed 120 frames or more after the ending screen began, THE Engine SHALL show the title screen of criterion 1.
- 25. WHEN a game is continued (Requirement 52) from a Save_Record in which the win Boss is defeated, THE Engine SHALL NOT show the ending screen for that defeat.
## Decided
- Section 3 is in requirements/08-verification-and-milestones.md (Requirement 51, criteria 23 to 25).
- The only win condition kind is a Boss; other kinds (an Item, a Room) are not built until a game needs them.
- The same approval put the hidden-Door warning in Requirement 11, criterion 33, and the Boss hitbox rule in Requirement 32, criterion 10. Both stay warnings; the test projects `flow_sound`, `game_areas` and `game_hooks` keep them (nobody plays them).
- The knife reach stays 16 (pocketknife) and 24 (Bowie) pixels.
