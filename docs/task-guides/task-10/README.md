# Task 10: Combat, Enemies and spawning
## Overview
- Tasks 10.1 to 10.6 are done. Tasks 10.7 and 10.8 are still to come.
- The Player can fight with weapons, shots, melee attacks and explosives.
- Enemies exist, walk, shoot, get hurt and hurt the Player.
- Rules decide when an Enemy appears and when it goes away.
- There is no playable ROM yet. The arena demo of task 10.7 will be the first.
## Description
Before task 10 the Player could move through Rooms but could not fight. This task adds weapons for the Player, Enemies that move, shoot and hurt the Player, and the rules for when Enemies appear and disappear. Until the arena demo exists, automatic tests drive a test ROM. This page is completed at task 10.8.

Weapons and projectiles (10.1) hit Enemies through one shared damage rule. The Enemy_Pool and the hit and contact rules (10.2) make Enemies exist, get hurt and hurt the Player. Behaviours (10.3) give an Enemy its way of acting: Patrol, Shooter or Sine_Flyer. Placements and the Spawn_Queue (10.4) decide when an Enemy in a Room's map becomes a live Enemy. The grapple (10.6) pulls the Player to a landing spot when a Grapple_Point is in range. The grapple (10.6) pulls the Player to a landing spot when a Grapple_Point is in range. The guides are:
- [10.1 Weapons, shots and melee attacks](10.1-weapons.md)
- [10.2 Enemies in the world, hits and contact damage](10.2-enemies.md)
- [10.3 Enemy behaviours and Enemy shots](10.3-archetypes.md)
- [10.4 Enemies appear and disappear](10.4-spawning.md)
- [10.5 Tests for combat and spawning](10.5-tests.md)

- [10.6 The grapple](10.6-grapple.md)
Several things are not done yet. Task 10.7 is the playable arena demo, with the real random seed. Task 10.8 is the group check, and speed-ups for the parts that take too much time. Later tasks connect Bosses to the damage rule, add sprite limits and flicker, and add more checks of bad game data.

Terms are explained in the [task 10 glossary](glossary.md).
