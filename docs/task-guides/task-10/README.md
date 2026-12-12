# Task 10: Combat, Enemies and spawning
## Overview
- Tasks 10.1 to 10.8, with the fix list 10.8a, are done. Task 10.8 sped up the slow parts and added a 5-minute fight test.
- The Player can fight with weapons, shots, melee attacks and explosives.
- Enemies exist, walk, shoot, get hurt and hurt the Player.
- Rules decide when an Enemy appears and when it goes away.
- The arena demo (10.7) is the first playable ROM with combat: `.venv/bin/python -m nesbuild build games/arena --arena`, then open `build/arena-arena/arena-arena.nes` in Mesen.
## Description
Before task 10 the Player could move through Rooms but could not fight. This task adds weapons for the Player, Enemies that move, shoot and hurt the Player, and the rules for when Enemies appear and disappear. The arena demo (10.7) lets you play it.

Weapons and projectiles (10.1) hit Enemies through one shared damage rule. The Enemy_Pool and the hit and contact rules (10.2) make Enemies exist, get hurt and hurt the Player. Behaviours (10.3) give an Enemy its way of acting: Patrol, Shooter or Sine_Flyer. Placements and the Spawn_Queue (10.4) decide when an Enemy in a Room's map becomes a live Enemy. The grapple (10.6) pulls the Player to a landing spot when a Grapple_Point is in range. The arena demo (10.7) puts all of it in six Rooms that you can play. The guides are:
- [10.1 Weapons, shots and melee attacks](10.1-weapons.md)
- [10.2 Enemies in the world, hits and contact damage](10.2-enemies.md)
- [10.3 Enemy behaviours and Enemy shots](10.3-archetypes.md)
- [10.4 Enemies appear and disappear](10.4-spawning.md)
- [10.5 Tests for combat and spawning](10.5-tests.md)

- [10.6 The grapple](10.6-grapple.md)
- [10.7 The arena demo](10.7-arena-demo.md)
- [10.8a Fixes from playing the arena](10.8a-engine-fix-list.md)
- [10.8 Group check: combat and enemies](10.8-group-check.md)
Task 10.8 made the spawn check, the Enemy update, Enemy shots, the arena drawing and the dynamite blast faster. Enemies now fire at most 4 shots at once, and the arena holds 4 Enemies at a time. A 5-minute scripted fight in the cellar checks the limits, the memory and the time per frame. It found two bugs, both fixed. A few slow spots remain and go to task 15 (the spawn check against its design row, two arena-only speed-ups) and to 13.1 and 13.3 (drawing). Later tasks connect Bosses to the damage rule, add the real Sprites, sprite limits and flicker, the real HUD and the Ability pickup, and add more checks of bad game data.
Terms are explained in the [task 10 glossary](glossary.md).
