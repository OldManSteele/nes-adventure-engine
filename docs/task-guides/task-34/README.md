# Task 34: Crumbling floors
## Overview
- Nothing is built yet. The proposal is written and approved. The work starts after task 33.
## Description
A crumbling floor is a platform Metatile that starts to crack when the mage stands on it, shows its cracks, then falls away half a second later (the time is set in the config). If the mage is still on it, the mage falls. A row of them falls away piece by piece behind a mage who runs across. The platform is whole again the next time the Room is entered, so a fall never blocks the way. The code is always in the game ROM; a game without crumbling floors simply has none (no switch). The proposal is `docs/spec-proposals/crumbling-floors.md`. The guides are:
- 34.1 The spec text and the plan (not started).
- 34.2 The Build_Tool: the crumbling Metatile, its checks and its tables (not started).
- 34.3 The Engine: the cracks, the fall, the Room reset (not started).
- 34.4 The Mage: a crumbling platform over a pit (not started).
- 34.5 Group check (not started).
**What you get.** A timing challenge for the Mage, set up in the config and the map with no code.
**Play it.** Nothing to play yet: the first playable ROM comes with 34.4.
