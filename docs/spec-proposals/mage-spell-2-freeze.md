# Mage game spell 2: the frost bolt freezes fireballs into platforms
Status: approved by the user until play-testing (2026-12) and applied: Requirements 60 and 61 in requirements/09-mage-game-features.md, design 5.26, the glossary and R13.2 edits. The user's answers (2026-12) are the rules below; the defaults marked "assumed" are mine and each is configurable.
## The user's rules
| Question | Answer |
|---|---|
| How long a fireball stays frozen | a configurable number of seconds, default 10 |
| Does the frost bolt damage a fireball | no, it only freezes it |
| How a fireball moves | it shoots up out of lava or fire, drops back down, and after a few seconds does it again |
| A frozen fireball as a platform | solid from every side |
| A frozen fireball hurts on touch | no |
| Mana | the pool is 30 by default (configurable); the frost bolt costs 2. Done (config only, `mana: {max: 30}`, `pool: mana, cost: 2`) |
## Assumed defaults (each configurable)
| Item | Assumed | Why |
|---|---|---|
| Rise height | 64 pixels (4 Metatiles) | high enough to stand on after a jump from the floor |
| Wait between shots ("a few seconds") | 3 seconds (180 frames) | |
| Other spells against a fireball | no damage (a fireball cannot be destroyed) | it is part of the Room, like lava |
| A frost bolt on a frozen fireball | no effect (the fireball cannot be damaged); the freeze runs on | changed 2026-12: a freezing hit on a frozen Enemy deals its damage |
| When the freeze ends | the fireball falls back into the lava under gravity and starts its cycle again; a Player standing on it falls with it as from a walked-off edge | |
| While waiting in the lava | the fireball is not drawn and does not hurt (it is under the surface) | as the lava fireballs of Super Mario Bros |
| Look while frozen | drawn with another sprite palette (placeholder until the user gives the look) | |
## Proposed requirement text
New **Requirement 60: Freezing** in `requirements/09-mage-game-features.md`:
1. THE Game_Config SHALL accept on a ranged Weapon the optional boolean `freezes` (default false), and on an Enemy definition the optional entry `freeze` with `seconds` (1 to 60, default 10); an Enemy without a `freeze` entry SHALL not be freezable.
2. WHEN a projectile of a Weapon whose `freezes` is true hits a freezable Enemy that is active and not frozen, THE Engine SHALL deal it no damage, SHALL destroy the projectile, and SHALL set the Enemy frozen for `seconds` times 60 frames. WHEN such a projectile hits a frozen Enemy, THE Engine SHALL apply the hit's damage as for any other Weapon and SHALL NOT restart the frozen time.
3. WHILE an Enemy is frozen, THE Engine SHALL run no Archetype update, no gravity and no movement for it, SHALL apply no contact damage, and SHALL draw it with the sprite palette `frozen_palette` of the Enemy's `freeze` entry (0 to 3, default the Enemy's own).
4. WHILE an Enemy is frozen, THE Engine SHALL treat its hitbox as solid on every side for the Player's collision, in the same way as a solid Metatile (Requirement 17), so that the Player stands on it, is stopped by its sides and bumps his head under it; the Player's walk off its edge SHALL start a fall as from a Metatile edge.
5. WHEN the frozen time of an Enemy ends, THE Engine SHALL set the Enemy active again with its Behavior_State unchanged.
6. A projectile of a Weapon whose `freezes` is true SHALL deal its damage as usual to an Enemy without a `freeze` entry.
7. IF `freezes` is set on a melee Weapon, or `seconds` or `frozen_palette` lies outside its range, THEN THE Build_Tool SHALL emit a Config_Error naming the Game_Config file, the field path and the permitted range.
8. WHERE no Weapon has `freezes` true and no Enemy has a `freeze` entry, THE Build_Tool SHALL build the ROM without the freeze code (`-D FREEZE` off), so that every other ROM keeps its bytes.
New **Requirement 61: The Fireball Archetype** (a Built_In_Enemy_Archetype; the glossary's count of six becomes seven):
1. THE Fireball archetype SHALL have the Movement_Class flying (it ignores every Metatile) and the parameters rise height (8 to 128 pixels, default 64), wait (1 to 30 seconds, default 3) and its own gravity (1 to 16 in 1/16 px/frame squared, default 4), since a flying Enemy has no gravity of the physics file (Requirement 24, criterion 6).
2. A Fireball Enemy SHALL start hidden at its Enemy_Placement (the lava surface) and SHALL wait the wait time; it SHALL then rise from an initial velocity that the Build_Tool computes from the rise height and that gravity (as for the Hopper, Requirement 25, criterion 36), slow to an apex of the rise height within 1 pixel, fall back to its Enemy_Placement y, and wait again.
3. WHILE a Fireball Enemy waits, THE Engine SHALL not draw it and SHALL apply no contact damage and no hit to it.
4. A Fireball Enemy SHALL take no damage from any Weapon (it can be frozen, not destroyed).
Why not the Hopper of task 17.1: the Hopper is grounded, lands on a supporting Metatile and moves sideways; a fireball rises out of a hazard, ignores the map and hides between shots.
Other edits: the glossary line "moving platforms ... are out of scope" gets "a frozen Enemy is a still platform (Requirement 60), not a moving one"; R25 gets the seventh archetype.
## Design (to be written into design 5.26 on approval)
- A frozen Enemy is a new Lifecycle_State `frozen` (from active or frozen, to active, despawned). Its timer is 2 bytes (600 frames at 10 seconds); `enemy_timer` is 1 byte, so the freeze uses a second byte.
- The Player's collision checks the boxes of the frozen Enemies (at most the Enemy_Pool size, 4) after the Metatile checks of each axis. This is new code in the physics step (bank 0, 563 free bytes in the mage ROM) or bank 7 (1,550 free) through a trampoline. Cost per frame with no frozen Enemy: one loop over 4 bytes.
- The Fireball is new code in the Enemy bank (bank 4, 807 free in the template's `--game` ROM).
- A Room needs a lava Metatile (hazard) to place a fireball in. Placeholder art until the user gives the look of the game.
- Everything is under `-D FREEZE` and `-D FIREBALL`, off by default. No other ROM's pin moves.
## Plan after the yes
- Part A: the Fireball archetype (R61), with a harness test of its rise, apex, fall and wait.
- Part B: freezing (R60) without the platform: the state, the timer, no damage, no contact damage, the palette.
- Part C: the frozen Enemy as a solid for the Player (R60.4), with harness tests for standing, the sides and the head bump.
- Part D: a lava pit with a fireball in `games/mage` to play, and the docs.
