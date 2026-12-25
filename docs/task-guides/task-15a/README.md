# Task 15A: Popup messages for Item cards and Boss title cards
## Overview
- Task 15A.1 is done: a probe ROM shows a framed popup of 1 to 3 lines over the visible Room, in a Horizontal and a Vertical_Scrolling Room.
- Task 15A.2 is done: the Ability message of an Item is a popup over the Room in the game ROM (`dust_and_iron` is the Reference_Game).
- Task 15A.3 is done: the Boss title card is a popup over the Room in the game ROM (`dust_and_iron` is the Reference_Game).
- Tasks 15A.4 and 15A.5 are not started (the hardware checklist item, the group check).
## Description
Task 15A replaces the black screen of the Ability acquisition messages and of the Boss title card with a popup over the Room (decisions: `docs/spec-proposals/popup-messages-15a.md`; the decisions of the probe: `docs/spec-proposals/popup-15a1.md`; of the Ability message: `docs/spec-proposals/popup-15a2.md`; of the Boss card: `docs/maintainer-notes/task-15a/15A.3-plan.md`). The guides are:
- [15A.1 The popup probe](15A.1-popup-probe.md): `games/popup_world` and `nesbuild build games/popup_world --popup`, a probe that shows the popup on SELECT, and what it proved.
- [15A.2 The Ability message as a popup](15A.2-item-popup.md): `nesbuild build games/dust_and_iron --game`, the Canteen in the square shows the popup.
- [15A.3 The Boss title card as a popup](15A.3-boss-card-popup.md): `nesbuild build games/dust_and_iron --game`, the first entry to the Boss Room shows the Bandit Chief's card.
The guides of the later sub-tasks are added when they are done; this file is updated when the last one completes.
