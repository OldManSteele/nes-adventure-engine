# Task 30: A taller HUD bar (48 pixels) for every game
## Overview
- Task 30.1 is done: the project's rules now describe a 48-pixel HUD bar and a 256 x 192 play area.
- Task 30.2 is done: the list of every place that uses the old sizes.
- Tasks 30.3 to 30.5 are built (the build tool and the engine); their tests were updated in 30.7.
- Task 30.7 is built: the tests, the test tools, the generators and every pin follow the taller bar, eight old demos are retired; the tour's timing budget is left for 30.9.
- Task 30.8 is done: the scroll HUD and the 12-row rooms of the mage game.
- Tasks 30.6 and 30.9 are not started.
## Description
Task 30 makes the HUD bar one metatile row taller in the engine, for every game. Rooms become 12 metatiles tall. The decisions are in `docs/spec-proposals/taller-hud-band.md`. This overview is completed when the last sub-task is done. The guides are:
- [30.1 The spec text](30.1-spec-text.md): the new sizes, written into the rules.
- [30.2 The list of what the taller bar touches](30.2-plan.md): the files, the plan and the risks.
- [30.7 The tests, tools and pins after the taller bar](30.7-migration.md): what changed, the retired demos and the two open questions.
- [30.8 The new HUD and rooms of the mage game](30.8-mage-hud.md): the scroll, the hearts and gems, the spells, and how to play it.
