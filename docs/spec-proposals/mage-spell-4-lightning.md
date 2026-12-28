# Mage game spell 4: the lightning strike (an area of effect centered on the mage that stuns)
Status: APPROVED by the user (2026-12: "of course i approve changing the requirements ... lets go with your defaults"; a Boss may be stunned, by default not) and BUILT as task 29.2 spell 4 (R64, design 5.27, notes docs/engineering-notes/task-29/29.2-content.md). Built as a ranged Weapon with `stuns` and a `burst` projectile (not an `area` Weapon kind), the radius is at most 4 Metatiles (the detonation maximum) and `stuns_bosses` is the Boss switch. The user's rule (2026-12): "an area of effect centered on the mage; it stuns any enemy it hits." The rest is assumed (marked below) and each assumed value is configurable.
## What the Engine has and lacks
| Need | State | Where |
|---|---|---|
| Stun as a Hit_Reaction of an Enemy (suspends its Archetype update, keeps gravity, collision, contact damage and drawing) | exists, but only as a reaction to damage that the Enemy survives | R26.1 to R26.8; Lifecycle_State `stunned`, `enemy_hit` frames |
| A weapon that stuns | forbidden today | R23.7 and R13.3 ("no Weapon ... whose effect is to stun an Enemy") |
| Area damage in a square around a projectile | exists | R23.26 (`detonation`, radius in Metatiles) |
| An area centered on the Player, with no projectile in flight | missing | a projectile starts at the front edge of the Player at mid-height (`proj_spawn`), not at his center |
| A spell that does no damage | not shown to work; the freeze (R60) deals none, so the path exists for `freezes` | R60.2 |
So the strike needs two Engine changes: (1) amend R23.7 and R13.3 to allow a stun weapon, and (2) an area centered on the Player.
## Assumed rules (the user answers or changes each)
| Question | Assumed | Why |
|---|---|---|
| Center | the center of the Player_Hitbox | "centered on the mage" |
| Area | a square, radius 3 Metatiles (48 pixels each way, 96 wide), configurable 1 to 8 | about a third of the screen across |
| Damage | none (stun only) | "stuns any enemy it hits"; the damage can be added as a field (default 0) |
| Stun time | 90 frames (1.5 seconds), configurable 1 to 255 | the stun field of R26.2 has the same range |
| Whose stun time | the spell's, not the Enemy's own | the strike is one spell with one duration |
| Enemy that is already stunned | its stun restarts to the spell's time | as the freeze restarts |
| Enemy with Hit_Reaction `none` or a Boss | not stunned (a Boss keeps its own Hit_Reaction rules) | a designer's choice per Enemy stays in force; Boss rules are not changed |
| Contact damage while stunned | still hurts the Player (R26.6) | keeps the stun an opening, not a safe zone |
| Mana | 5 (the fireball costs 4) | a stronger utility spell |
| On screen | 1 | one strike at a time |
| Hurts the mage | no | |
| Look | a placeholder sprite and icon until the user's art | as for spells 1 to 3 |
| Start | in the Starting_State (all spells at the start) and a `lightning_tome` Item in Room start | as for the other spells |
## How it would be built (config shape)
A Special_Item weapon of the kind `area` (new, ranged-family), with these fields: `stuns` (frames), `radius` (Metatiles), `damage` (default 0), `pool` and `cost` as for the other spells. No projectile flies. On the B press the Engine spends the Mana, then applies the stun to every Enemy whose hitbox overlaps the square centered on the Player_Hitbox center, each through the Enemy's Hit_Reaction check, and draws a placeholder effect sprite for a few frames.
## Proposed requirement text (to be added to `requirements/09-mage-game-features.md` on approval)
New **Requirement 64: Stun spells**:
1. THE Game_Config SHALL accept a Special_Item Weapon of the kind `area` with `radius` (1 to 8 Metatiles, default 3), `stuns` (1 to 255 frames, default 90) and `damage` (0 to 255, default 0), and the `pool` and `cost` fields of Requirement 56.
2. WHEN the Player casts an `area` Weapon with enough Mana, THE Engine SHALL spend the cost and SHALL apply the Weapon to every active Enemy whose hitbox overlaps the square centered on the center of the Player_Hitbox with a side of twice `radius` Metatiles.
3. THE Engine SHALL apply `damage` to such an Enemy by the armor rules of Requirement 26 and SHALL then, when the Enemy survives and its Hit_Reaction is not `none`, suspend its Enemy_Archetype update for exactly `stuns` frames (restarting the time of an Enemy already stunned), as Requirement 26, criteria 5 and 6.
4. THE Engine SHALL not damage or stun the Player, a Boss, or an Enemy that is spawning, dying or frozen.
5. WHEN the mana is below the cost, THE Engine SHALL cast nothing and SHALL give the Ammo_Warning (Requirement 56, criterion 4).
6. IF `radius`, `stuns` or `damage` lies outside its range, THEN THE Build_Tool SHALL emit a Config_Error naming the Game_Config file, the field path and the permitted range.
7. WHERE no Weapon has the kind `area`, THE Build_Tool SHALL build the ROM without the area code (`-D AREA` off), so that every other ROM keeps its bytes.
Other edits: R23.7 and R13.3 say "no Weapon ... whose effect is to stun an Enemy"; they gain "except the `area` Weapon of Requirement 64". The glossary line for Stun gains "or an `area` Weapon".
## Decisions for the user
1. Approve the amendment of R23.7 and R13.3 (the only spec text that is overturned).
2. Confirm or change the assumed values above. The ones most likely to matter: the radius, the stun time, the damage (none), and the Mana cost.
3. Whether the strike also hits Bosses (assumed no).
## Plan once approved (parts, as for the fireball)
- Part A: the spec text above and design 5.27; the Build_Tool schema and `-D AREA` flag; the Engine area routine in a bank with room (to measure first: bank 0 had 48 bytes left at the fireball, so probably a bank 7 or 8 routine as `splash_a.s` and `weak_a.s`).
- Part B: the mage config (Ability `Lightning`, tome, HUD icon, text, starting state) and a fixture or room to test it; harness tests: stun time exact, radius edges, no stun outside, Mana cost, Hit_Reaction `none` unaffected, restart on a second strike, determinism.
- Report: the guide, the technical notes and the plan in the formats of the fireball tasks.
