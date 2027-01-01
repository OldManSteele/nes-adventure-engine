# Task 31: A Levitate charge with a HUD bar, and fine-grained Health and Mana bars
## Overview
- Task 31.1 is done: the project's rules describe the Levitate charge and the `partial_fill` bars, and the plan lists the Tile budget, the costs and the files.
- Task 31.2 is done (the Build_Tool part). Task 31.3 is done (the Engine charge). Task 31.4 is done (the Engine HUD fill rule). Task 31.5 is done (the Mage's bars). Task 31.6 is done (the group check).
## Description
Task 31 gives Levitate a charge that drains while hovering and refills on the ground, and shows it as a bar on the HUD. Health and Mana go back to fine-grained bars with partial fill. The decisions are in `docs/spec-proposals/levitate-bar.md`. The guides are:
- [31.1 The spec text](31.1-spec-text.md): the charge, the refill, the bar fill rule, written into the rules.
- [31.2 The Build_Tool part](31.2-build-tool.md): `frames` is optional (120 by default), `partial_fill` on the Health and Mana bars, the `levitate_bar` element, and the switches the Engine will read.
- [31.3 The Engine charge](31.3-charge.md): the hover drains a charge, a release keeps it, the ground refills it, and a new game, a Continue and a respawn start it full.
- [31.4 The Engine HUD bars](31.4-hud-bars.md): Health, Mana and Levitate bars fill pixel by pixel, and redraw only when the lit pixels change.
- [31.5 The Mage's bars](31.5-mage-bars.md): the Mage shows Health, Mana and Levitate bars that fill pixel by pixel; the hover is 2 seconds and refills on the ground.
- [31.6 The group check](31.6-group-check.md): the pins that must not move did not, the Mage pins moved on purpose, no lag frame, every budget met.
- [31.7 The gnome at the wall](31.7-gnome-wall.md): the gnome warrior turns around at the cracked wall and stays on the floor instead of climbing it.
- [31.8 Faster popups](31.8-popup-speed.md): item messages and Boss cards draw in about a tenth of a second instead of up to nearly a second; the time they stay on screen is the same.

**What you get.** The Mage hovers for up to 2 seconds. The hover drains a charge, letting go keeps what is left, and standing on the ground refills it. The HUD shows Health, Mana and Levitate as bars that fill pixel by pixel. Other games get the same through `partial_fill` and `levitate_bar`, and their ROMs stay byte-identical unless they use Levitate.

**Play it.**
```
cd /Users/jeff.steele/nes-adventure-engine && .venv/bin/python -m nesbuild build games/mage --game && tools/mesen/darwin-arm64/Mesen.app/Contents/MacOS/Mesen --doNotSaveSettings build/mage-game/mage-game.nes
```
Controls: D-pad to walk, A to jump (hold A again in the air to hover), B to attack, SELECT to change spell.
