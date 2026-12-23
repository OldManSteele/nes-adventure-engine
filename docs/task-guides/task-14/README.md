# Task 14: Template Game_Project and slice content
## Overview
- Task 14.1 is done: `games/template` builds a real game with `nesbuild build games/template --game`.
- Task 14.2 is done: `games/dust_and_iron`, the Reference_Game slice, builds with `--game`.
## Description
Task 14 turns the Engine into a game. Both sub-tasks are done, and the play-test of the slice after 14.2 added the fixes listed in the 14.2 guide ("The knife" to "Boss music"): every game ROM now starts on the title, shows the HUD in gameplay only, draws the melee Swing as a knife, warns about invisible Doors and off-centre Boss boxes, plays the Boss music, can declare a win condition with an ending screen (`docs/spec-proposals/win-condition.md`), and refuses the features it does not run yet. The hazards came with task 18.2. The guides are:
- [14.1 The game ROM](14.1-game-rom.md): the `--game` build, the template that boots to a playable Room, and the test projects of the game ROM.
- [14.2 The Reference_Game slice](14.2-slice.md): the 12-Room Dust & Iron slice, its checks and the new hardware item H10b.
