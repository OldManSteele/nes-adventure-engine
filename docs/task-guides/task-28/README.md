# Task 28: Engine features for the mage game
## Overview
- Task 28.1 is done: the plan for the mage game's engine features.
- Task 28.2 is done: what a light costs was measured before lights were built (lights were later removed).
- Task 28.3 (work RAM in the battery RAM) is not needed so far: it is built only if the free RAM falls under 16 bytes.
- Task 28.4 is done: dark rooms.
- Task 28.5 was removed: the lights were taken out of the engine (`docs/spec-proposals/feature-removals.md` item 21). Dark rooms stay.
- Task 28.6 is done: the shared Mana pool.
- Task 28.7 is done: spell select and icons, tested with eight spells.
- Task 28.8 is done: levitate.
- Task 28.9 is done: study rooms.
- Task 28.10 is done: the group check and the budgets for the mage game.
## Description
Task 28 adds the engine features that the mage game needs: Mana, levitate, dark rooms and study rooms. The decisions are in `docs/spec-proposals/mage-game-engine-features.md`. This overview is completed when the last sub-task is done. The guides are:
- [28.1 The plan for the mage game's engine features](28.1-proposal.md): the features, their costs and the decisions behind them.
- [28.2 What a light costs](28.2-light-cost.md): the cycles of one redrawn colour byte and the room in the PPU queue, which set the light limits.
- [28.4 Unlit rooms](28.4-unlit-rooms.md): a room can be marked dark and is drawn in one dim set of colours.
- [28.5 Light sources](28.5-lights.md): removed; the guide is kept as the history of the work.
- [28.6 Shared Mana pool](28.6-mana.md): one Mana number that spells spend, its refills and the Mana bar.
- [28.7 Spell select and icons](28.7-spell-select.md): up to 8 spells in a game with Mana, the select order, the icons, and the demo game `spell_world`.
- [28.8 Levitate](28.8-levitate.md): a timed hover in the air, and the demo game `levitate_world`.
- [28.9 Study rooms](28.9-studies.md): the Desk save and the teleport, and the demo game `study_world`.
- [28.10 Group check and the budgets](28.10-group-check.md): the combined test game `mage_budget`, the long-run measurements and the budgets the mage game is optimized against.