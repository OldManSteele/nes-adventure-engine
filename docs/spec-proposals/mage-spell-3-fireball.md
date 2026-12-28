# Mage game spell 3: the fireball spell (arc shot, splash, breaks weak walls)
Status: approved by the user (2026-12) and applied: Requirements 62 and 63 in requirements/09-mage-game-features.md; parts A, B and C built (tasks.md, 29.2). Weak walls follow docs/maintainer-notes/task-29/29.2-weak-walls-plan.md (gate override regions; the flags ride the Ability_Mask).
Name: the Enemy Archetype `Fireball` (the lava fireball of R61) already exists. The spell uses the names `fireball` (projectile and Weapon), Ability `Fire`, Item `fire_tome`, projectile sprite `fireball_shot`. The Enemy and the spell are different kinds in the Game_Config, so there is no clash, but the docs call the spell "the fireball spell" and the Enemy "the lava fireball".

## The user's rules (2026-12)
| Question | Answer |
|---|---|
| Path | an arc from the mage in his facing direction, starting at 30 degrees up; the D-pad does not change it (for now) |
| Range | about half the screen (about 128 pixels on level ground) (for now) |
| End of flight | flies until it hits something, then explodes on impact |
| Direct damage | 3 to the Enemy it hits |
| Mana | 4 a cast (for now); the pool is 30 |
| Splash | on hitting an Enemy or a solid structure; less damage than a direct hit: 2 (for now) |
| Splash and the mage | the splash hurts the mage too |
| Weak walls | a fireball explosion destroys a weak (cracked) wall, which reveals a new area or room |
| Weak walls and saves | the open wall stays open after a save, if that is cost effective |
| Weak walls and other spells | only the fireball breaks them |
| Tome | the Item `fire_tome` goes in Room start for play-testing |

## What the Engine has and lacks
| Need | State | Plan |
|---|---|---|
| Arc flight (gravity, lift) | exists (`motion: arc`, R23.24) | config only |
| Explode on impact with an Enemy or a solid Metatile | exists (`detonation`, R23.6) | config only; the fuse is set above the lifetime so only an impact detonates |
| Area damage of a different value than the direct hit | lacks: R23.6 says the area damage replaces the direct hit and uses the Weapon's damage | new: optional `splash_damage` on the detonation; the Enemy hit directly takes the Weapon's `damage`, every other Enemy in the radius takes `splash_damage` |
| Area damage to the Player | lacks: R23.6 says a detonation damages no Player | new: optional `hurts_player` (default false); the Player in the radius takes `splash_damage` through the normal damage path (Invulnerability_Frames, knockback, Health) |
| Weak walls | lacks | new Metatile flag `weak` and a flag bit that stays set |
| Saving open walls | lacks | reuse the Flag_Bitfield of the Save_Record (the Collected_Flags way), one bit a weak wall; no new RAM array if the bit count fits the existing array (to be measured in part C) |

## Assumed defaults (each configurable)
| Item | Assumed | Why |
|---|---|---|
| Launch | speed 60, lift 35, gravity 2 (projectiles.yaml units: 1/16 pixel a frame): 3.75 px/frame forward, 2.19 up, about 30.3 degrees, about 131 pixels on level ground | the arc only has a speed and a lift; the angle is lift over speed. Tuned by the harness, then by the user |
| Splash radius | 1 Metatile | smallest value; the schema allows 1 to 4. The user tunes it |
| Splash damage to Enemies and the mage | 2 | the user's value |
| Direct hit damage | 3 | the user's value. The Enemy hit directly takes 3 and takes no extra splash |
| Hits to break a weak wall | 1 | the user did not ask for more |
| Which Metatiles break | those with `weak: true`; a splash whose circle overlaps one breaks it | a hit "on a structure" is the explosion point; the circle reaches the wall next to it |
| What a broken wall becomes | the Metatile named in `broken_to` of the weak Metatile (for example floor or a passage), in the Room's tile data and in the Nametable | reveals the area behind it |
| Splash and the Player's own wall, floor, ceiling | the explosion happens at the impact point; it hurts the mage when his hitbox is inside the radius | the user's rule |
| Frozen lava fireball hit by the spell | takes no damage (it is invulnerable, R61.4); the projectile explodes on it | the same rule as every invulnerable Enemy |
| Mana refusal | as the frost bolt: too little Mana, the cast is refused with the Ammo_Warning | R56 |

## Proposed requirement text (to go in requirements/09-mage-game-features.md after the yes)
New **Requirement 62: Splash damage and the Player**:
1. THE Game_Config SHALL accept on a projectile `detonation` the optional integer `splash_damage` (1 to 255; default the Weapon's damage) and the optional boolean `hurts_player` (default false).
2. WHEN a detonating projectile of a Weapon with `splash_damage` explodes, THE Engine SHALL deal the Weapon's damage to the Enemy or Boss it hit, if any, and `splash_damage` to every other target in the radius.
3. WHERE `hurts_player` is true and the Player_Hitbox overlaps the radius, THE Engine SHALL deal `splash_damage` to the Player through the same path as contact damage.
4. WHERE neither entry is set, THE Engine SHALL behave as Requirement 23, criterion 6 (every ROM without them keeps its bytes; a `-D SPLASH` switch guards the code).

New **Requirement 63: Weak walls**:
1. THE Game_Config SHALL accept on a Metatile the optional `weak` entry with `broken_to` (a Metatile name) and `by` (the name of a Weapon whose explosion breaks it).
2. WHEN a detonation of the Weapon named in `by` has a radius that overlaps a weak Metatile of the current Room, THE Engine SHALL replace it with `broken_to`, update the Nametable, set its Saved_Flag, and play the Room's destroy sound if one is set.
3. WHILE a weak wall's Saved_Flag is set, THE Engine SHALL load the Room with `broken_to` in its place.
4. THE Save_Record SHALL hold the Saved_Flag of every weak wall, and a Continue SHALL restore them.
5. IF `broken_to` or `by` names something that does not exist, or a Room has more weak walls than the flag bits allow, THEN THE Build_Tool SHALL emit a Config_Error naming the file, the field path and the limit.
6. WHERE no Metatile has `weak`, THE Build_Tool SHALL build the ROM without the weak wall code (`-D WEAK` off).

## Plan after the yes
- **Part A (config, no Engine change)**: the arc projectile `fireball`, the Weapon (`damage: 3`, `pool: mana`, `cost: 4`, direct detonation with radius 1), the Ability `Fire`, the Item `fire_tome` in Room start, the sprite (placeholder art), the message. Harness tests: the arc rises then falls, the range on level ground is within 10 percent of 128 pixels, the cost, the damage of a direct hit, explosion on a wall. The Mage ROM can be played at the end of this part. Until part B the explosion applies R23.6 as it is (area damage of 3, no Player damage).
- **Part B (R62)**: `splash_damage` and `hurts_player`; the mage takes 2 from his own splash; tests for the direct 3 against the splash 2, the Player inside and outside the radius, and Invulnerability_Frames.
- **Part C (R63)**: weak Metatiles, the broken state, the saved flags (measure the Save_Record size first; this is the cost check the user asked for), a cracked wall in Room start with a room behind it, tests for break, no break by the arcane missile or frost bolt, stay open after a Room change, a save and a Continue.
- Each part ends with the playable ROM command and the docs of the previous task's format. Pins of `games/mage` move with each part (said in each report); no other ROM's bytes move.
