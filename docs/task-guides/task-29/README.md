# Task 29: The mage game
## Overview
- Task 29.1 is done: the project `games/mage` and its build.
- Task 29.2 is in progress: spells 1 (arcane missile), 2 (frost bolt), 3 (fireball, with splash and cracked walls) and 4 (lightning strike, a stun), Levitate in the game, Mana, the lava fireball that the frost bolt freezes into a platform, and the sounds (a fire sound and a hit sound for each spell, enemy and boss sounds, pickups, hover, thaw).
- Task 29.3 is in progress: the two study rooms (castle study off the hub, fire study off the cave), each with a Desk.
- Task 29.4 is in progress: moving platforms (lifts) in a new room east of the tome room; the first boss (the pyromancer, in a sealed boss room at the east end of the fire cave) and the tome room behind it, with the fireball tome on a pedestal.
- Task 29.4 boss tests: the stun, sounds, title card and torch-animation checks now run on the mage ROM, and a slow frame after the boss card is fixed.
- Task 29.5 has started: code bank 4 was freed for the pyromancer's attack. Task 29.6 is not started.
## Description
Task 29 builds the mage game as a Game_Project on the Engine features of task 28. This overview is completed when the last sub-task is done. The guides are:
- [29.1 The Game_Project games/mage and its build](29.1-project.md): the project folder, a copy of the template to start from, and its two pinned ROMs.
- [29.2 Content foundations (in progress)](29.2-content.md): the spells as the user names them, Mana, and the lava fireball.
- [29.2 The audio pass: the sounds of the mage game](29.2-sounds.md): a sound for every cast, hit, kill, hurt and pickup, with placeholder effects you can replace.
- [29.3 The studies (in progress)](29.3-studies.md): two wooden library rooms with a Desk each, reached through a Door in the hub and in the cave.
- [29.4 The first boss (in progress)](29.4-boss.md): the pyromancer, its sealed arena, and the pedestal room with the fire tome.
- [29.4 Moving platforms (in progress)](29.4-platforms.md): lifts that move, stop and come back, with their speed, distance and stop time in the config.
- [29.4 Boss tests and a lag fix](29.4-boss-tests.md): the boss checks on the real mage game, and the faster sprite-size routine.
- [29.5 Code bank 4](29.5-bank4.md): two enemy routines moved to bank 11 so that the boss attack has room.
- [29.4 The pyromancer's attack](29.4-boss-attack.md): the boss throws fire bolts in its second and third phases.
- [29.4 Boss sounds](29.4-boss-sounds.md): a clang, an explosion and a victory fanfare for the pyromancer.
- [29.4 The boss shot sound](29.4-boss-shot.md): a whoosh when the pyromancer fires (a new `enemy_fire` sound event).
