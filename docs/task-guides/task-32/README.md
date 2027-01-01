# Task 32: Bank clean-up of the game ROM
## Overview
- Nothing is built yet. The plan and the decisions are written and approved.
## Description
The game ROM's code banks are nearly full (five of them at 96 to 98 percent), so each new feature has meant moving code around. Task 32 measures the banks, opens two empty banks (12 and 13) for code, moves the code that does not run every frame into them, and undoes the places where code was squeezed into the fixed bank. The ROM stays the same size. Only the game ROM changes; the other ROMs keep their bytes. No new switch is added. The decisions are in `docs/spec-proposals/bank-cleanup-32.md`. The guides are:
- 32.1 Measure (not started): how full each bank is, what is in it, and how many bank switches a frame costs.
- 32.2 Two new code banks (not started).
- 32.3 Move the code that does not run every frame (not started).
- 32.4 Undo the space workarounds (not started).
- 32.5 Keep hot code together, only if 32.1 shows it is worth it (not started).
- 32.6 Group check (not started).
**What you get.** Room in every code bank (at most 90 percent full), so the next features, starting with the dais doors of task 33, go in without moving code again. The game plays the same.
**Play it.** Nothing to play yet: this task changes no ROM until 32.3.
