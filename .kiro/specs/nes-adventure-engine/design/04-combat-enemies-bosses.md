# Design Part 4: Combat, Enemies, Bosses and Items

Part of the NES Adventure Engine design. The overview, key decisions, issues, decision record and coverage matrix are in [../design.md](../design.md). Terms are defined in [../requirements/00-introduction-and-glossary.md](../requirements/00-introduction-and-glossary.md). Requirement references use the form "R23.8".

---

## 5. Components (combat, Enemies, Bosses and Items)

### 5.5 Combat (R23)

- **Weapons (R23.1, R23.22, R23.47).** The Main_Weapon is melee or ranged (a knife in the Reference_Game, the arcane missile in the mage game; changed 2026-12 at the user's order), needs no Ability, attacks in the facing direction and never runs out. The Player's guns are Temporary_Weapons (ranged, counted in rounds in the Reference_Game, lost at death) and the Weapon of a Special_Item. The Build_Tool also rejects a Temporary_Weapon projectile whose range (lifetime times speed) is under 256 pixels, so a shot ends at a solid Metatile, a target or the Room edge (R23.47). The Reference_Game removes the pickaxe, flare, sword and spear (R48.6, R48.47); the Engine names no Weapon. A Swing may start grounded or airborne and is blocked only while climbing, sliding, knocked back, dead, frozen or in a Room_Transition (R23.42, R23.17).
- **Weapon table** (fixed bank, one row per Main_Weapon and Special_Item) and **Temporary_Weapon table**: kind, damage, Armor_Piercing_Level, required Ability, projectile index, shot pattern (count, angle step), max projectiles, fire interval, melee box (width, height, x offset, y offset), startup, active, recovery, swing projectile, limit type and maximum, Item_Ammo maximum and start (R23.1).
- **Aim** follows R23.8: the Player has two Aim_Directions, up (up held, alone or with left or right) and forward in the facing direction, which is first set to the held horizontal side. There are no diagonals and no downward aim (R23.21). Enemy aim is unchanged: the Turret `aimed` mode and the shot patterns keep their own headings.
- **Player projectiles**: 4 slots × 8 bytes, plus 1 byte per slot for the owning Weapon (task 10.1 decision: the damage, piercing level and pattern come from it). **Enemy projectiles**: 4 slots × 8 bytes (task 10.8 decision 37: was 8; a shot is skipped when all 4 are live). Layout per slot **(planning)**: `kind|flags, timer, x_lo, x_hi, y_lo, y_hi, vx (signed 4.4), vy (signed 4.4)`. Projectile motions are three built-ins, straight and arc (the id of the removed homing motion stays reserved), each with an optional timed detonation. The slot's `kind` indexes `projectile_table` (speed and gravity in 1/16 units so the 4.4 velocities stay exact, sprite, lifetime, fuse, radius; R23.24). Collision uses the hitbox of the projectile's Sprite_Definition (R23.25). A shot starts at the front edge of the Player_Hitbox at its mid-height (the edge the aim points to); the melee box is offset from the hitbox center and mirrored when the Player faces left (task 10.1 decisions). One fire timer is shared by all Weapons (R23.3).
- **Melee Swing** is a 3-phase counter in the Player runtime. A 64-bit "already hit" mask is replaced by a per-Enemy `hit_by_swing` bit in the Enemy flags byte, cleared when the Swing starts (R23.12, R23.19). The Boss uses a single bit in the Boss_Slot.
- **Damage resolution** is one function (built in task 10.1 against stand-in targets; task 10.2 connects it to the Enemy_Pool), `apply_player_damage_to_target(target, weapon, hit_source_x)`, used by projectiles, Swings and detonations. It applies Invulnerable_Flag, Armor_Level versus Armor_Piercing_Level (the Reference_Game progression is the knives 0, the blast Special_Item 1, armor-piercing ammo 2; level 3 is reserved and the Reference_Game's armored Enemy is level 2, R48.40), Boss_Vulnerable_Flag, Hit_Reaction and death (R26, R32.8, R33.15). One function means R26.24 and R26.25 hold in all cases.
- **Detonation**: a rectangle of `2 × radius` Metatiles around the center (pixels center − 16·radius to center + 16·radius − 1 on each axis). Each Enemy is tested separately with the Weapon's piercing level (R26.23). A target is hit when its hitbox overlaps the rectangle (R23.26); the radius `screen` hits every target whose hitbox overlaps the Camera_View, 256 by 208 pixels (R23.38). A projectile whose lifetime ends on a frame is destroyed before its hit test on that frame.
- **Ammo_Warning** (R23.13, R23.14): a sound request plus a HUD flash timer, and the Main_Weapon (or the active Temporary_Weapon) is equipped as R23.13 says. No Item_Ammo, projectile or other weapon state changes.
- **Weapon runtime state (R23.16, R23.27 to R23.33).** One byte for the active Temporary_Weapon type, one byte of remaining uses or a 2-byte frame counter for a time limit, one byte for the equipped cycle index, and one Item_Ammo byte per Special_Item (up to 6). The frame counter decrements in the Physics_Step only, so it stops during transitions, pause and FROZEN. A death clears the Temporary_Weapon; a rounds limit spends one round per shot, a pickup sets the rounds to its amount or adds up to the maximum when that type is active, and zero rounds remove the weapon (R23.46). The time limit needs a 2-byte counter, one byte more than planned (ram-budget.md). Until task 11.4 builds the Ability_Mask, task 10.1 uses a 2-byte stand-in mask with the same layout. SELECT steps the cycle index and skips Special_Items whose Ability bit is clear.
- **Homing** (R23.34): (Removed: homing weapons were dropped from the project.) **Shot patterns** (R23.35) read one precomputed velocity per pattern index. A **hybrid** Swing creates its swing projectile on the first active frame (R23.36).
- **Main_Weapon upgrade** (R23.43 to R23.45, R41.1, R41.2). The upgrade is a second melee Main_Weapon with a wider Melee_Hitbox than the start Main_Weapon (Config_Error if not wider). The Item effect `upgrade_main_weapon` is a Protected_Item. It replaces the Main_Weapon definition and sets the Item's Collected_Flag on the same frame. The flag lives in the Flag_Bitfield, so a death, Checkpoint, Continue and save keep it and only New Game removes it (R52.4). A second collection leaves the Main_Weapon unchanged.
- **Grapple** (R23.39, R23.45) is a property `grapple` of the melee Main_Weapon (range 16 to 128, pull speed 1.0 to 8.0), not a Special_Item. With it equipped, the attack button searches the Room's Grapple_Points for the nearest in range, in the facing direction or above the Player (within 16 pixels of the Player_Hitbox center horizontally, within the utility range, and at least 8 pixels above the bottom of the Player_Hitbox), enters the GRAPPLING state and starts no Swing, moves the Player to the landing position at the pull speed with no gravity and no input, then sets GROUNDED. With no Grapple_Point in range the press starts a normal Swing. A Grapple_Point is on the edge of a ledge, and the Build_Tool stores its landing position (the standing Player_Hitbox centered on the point, its bottom on the point) in the 9-byte point record (engine fix list item 7).

### 5.6 Enemies (R24 to R31)

**Enemy_Pool entry** is 16 shared bytes plus `archetype_state_size` bytes, structure-of-arrays. Proposed shared layout **(planning, matches the 16-byte estimate in ram-budget.md)**:

| Byte | Field |
|---|---|
| 0 | `def` (Enemy definition index) |
| 1 | `state` (upper 3 bits Lifecycle_State, lower 5 bits Behavior_State, R31.2) |
| 2 | `timer` |
| 3-4 | `x_frac`, `x_lo` |
| 5 | `xy_hi` (low nibble: X bits 8-11, high nibble: Y bits 8-11) |
| 6-7 | `y_frac`, `y_lo` |
| 8-9 | `vy` (8.8) |
| 10 | `health` |
| 11 | `flags` (facing, armed-placement owner, hit_by_swing, direction bit) |
| 12 | `placement` (Enemy_Placement index) |
| 13 | `hit_timer` (Stun and Knockback frames left) |
| 14 | `attack_phase` |
| 15 | `attack_timer` |

Packing X and Y high nibbles gives 12-bit coordinates (4096 pixels, R10.10, R10.11) in one byte.

**Update order** per active Enemy (fixed bank loop):

1. If Lifecycle_State is `spawning` or `dying`, advance the animation timer only.
2. If a melee attack is in progress, advance it and skip the Archetype (R24.17, R31.27).
3. If Lifecycle_State is `active`, call the Archetype update through the generated dispatch.
4. Apply gravity and collision for grounded or solid Enemies (R24.5 to R24.7). This happens in every state, including `stunned` and `knocked_back` (R26.6).
5. Test contact against the Player.
6. Despawn test against the Despawn_Margin.

**Archetype dispatch.** `codegen` emits:

```c
void arch_enemy_update(uint8_t idx) {
    switch (enemy_arch[idx]) {
    case ARCH_PATROL:   patrol_update(idx);  break;
    ...
    case ARCH_CUSTOM_0: rattler_update(idx); break;   /* wrapped-call into hook bank */
    }
}
```

The built-in functions are compiled under `#pragma wrapped-call(push, call_arch_bank, BANK_ARCH_E)` so each call selects the right bank and restores the previous one (D4). The generated switch has one case per Archetype and one function per role (init, update, on-hit). Behavior_States dispatch inside each Archetype by `switch` (R31.19).

**Enemy_Random** is a 16-bit xorshift or LFSR (period 65535) with a zero-page state. It is reseeded on New Game and Room load as in R27.8 and R27.9. The call order within a frame is ascending Enemy_Pool index (R27.10). `engine_api.h` exports `enemy_random_set(uint16_t)` (R27.11).

**Spawning (R29).**

1. Each Room blob stores its Enemy_Placements **sorted by position along the Scroll_Axis**. The Engine keeps two indices, `scan_lo` and `scan_hi`, that bracket the placements inside the Camera_View expanded by the Spawn_Margin. Only that window is scanned each frame, so cost does not depend on the 256-placement maximum.
2. The armed bits are a bit array of `ceil(max_placements_over_all_rooms / 8)` bytes. The Build_Tool sizes it from the Game_Project and reports it in the Limit_Report (R6.36, R29.29).
3. The Spawn_Queue is 8 bytes of placement indices. Each frame the Engine computes the distance of each queued entry to the nearest Camera_View edge and spawns the nearest up to `Max_Spawns_Per_Frame`, ties by placement index (R29.21). A spawn is deferred when the pool is full or the Enemies sprite category lacks free OAM entries (R29.17, R29.18). Outside the entry wave a placement spawns only while it lies outside the Camera_View, so a queued placement on screen waits; the entry wave spawns during the Room load, before the Room is visible (after a Transition_Scroll, on its last frame), ignoring Max_Spawns_Per_Frame, and entry-wave placements that got no pool entry are disarmed (R29.31).
4. Defeat or despawn clears the armed bit. The Engine sets it again when the placement is outside the Despawn_Margin (R29.11, R29.12). Entering a Room sets all bits (R29.13).
5. Each Enemy_Pool entry holds a Spawn_Grace counter byte. It starts counting down on the first frame the Enemy is inside the Camera_View with no Room_Transition running; while it is above 0 the Archetype update skips every attack and shot, and movement and damage are unchanged (R29.32).
6. Summoner Minions use pool entries with placement index `0xFF`. They are exempt from despawn and never re-arm (R36.16).

### 5.7 Boss framework (R32 to R37)

- **Boss_Slot** is one statically allocated entry of 24 shared bytes, up to 32 Boss_State bytes and 8 bytes of Enemy building-block state (64 total, ram-budget.md).
- The `boss_vulnerable` flag is a bit in the shared bytes. The common hit function checks it, plus Armor_Level, before any damage (R32.8, R33.15, R37.20).
- **Building-block attacks** (R33.7, R33.8). The Boss slot holds a copy of the Enemy_Archetype's state in its 8-byte building-block area. The Phase_Runner or Duelist calls the Enemy_Archetype update with the Boss slot standing in as the Enemy. The enemy update functions access their entity through `ent_*` accessors, which the engine API maps to either the Enemy_Pool arrays or the Boss_Slot. This gives R33.11 (equivalence) by construction. Projectiles come from the enemy projectile category (R33.12).
- **Phase_Runner** keeps the phase index in Boss_State. **Duelist** keeps the phase (telegraph, attack, recovery), a timer and the pattern index. It uses no `Enemy_Random` (R34.9).
- **Arena_Hazard** keeps the next marker index, a timer and the active-hazard state. It writes the Room override list (§5.3). The `hazard_active` field guarantees at most one active hazard (R35.9).
- **Weak_Point reachability (R35.16).** The Build_Tool warns, naming the Boss file, the Room, the Weak_Point_Box offset and the Full_Jump height, when the exposed Weak_Point_Box is out of reach of a forward Swing of the Main_Weapon from the Boss Room ground or from the top of a Full_Jump without Double_Jump.
- **Weak_Point** computes exposure as `(frame mod cycle) >= cycle - exposed` from a frame counter in Boss_State (R35.12).
- **Summoner** keeps a wave timer and a pending count.
- **Segmented** stores the head's X history as 1-byte deltas (the head moves as a Patrol Enemy, so Y is constant) plus one Health byte per part. R36.20 limits `(part_count - 1) x follow_lag` to 24 frames so this fits in 32 bytes.
- The defeat sequence (R32.3) is one function used by the Boss: set Defeated_Flag, play sound, unseal exits, restore music, create the reward (R43).

### 5.16 Built-in Enemy_Archetypes (R25)

All sizes are **(planning)** and are fixed in the developer guide at M3 (R25.35, R27.5, R31.23). Each Archetype uses the shared `timer` byte and the direction bit of `flags` where it can.

| Archetype | Behavior_States | Archetype_State bytes | Implementation notes |
|---|---|---|---|
| Patrol (R25.1 to R25.4) | 1 | 0 | Looks one Metatile ahead of the leading edge for support or a solid wall, then flips the direction bit. |
| Shooter (R25.5 to R25.9) | 2 (stand, walk) | 1 | The shared timer counts the fire interval. Fires when the Player is within range and vertically overlapping. With `patrol` true it runs the Patrol step. |
| Sine_Flyer (R25.10 to R25.12) | 1 | 4 | Holds spawn Y (2 bytes); bytes 2 and 3 are unused (the last known Player X until engine fix list item 2: the Sine_Flyer now flies in its facing direction and turns at the Room ends, `enemy_sine_h`). The shared timer counts frames and wraps at the period. The Build_Tool stores `phase_step = round(65536 / period)`. Offset is `amplitude × sin` read from a 64-entry quarter-wave ROM table. The rounding error stays under 1 pixel, which the Build_Tool checks by simulation. |
| Hopper (R25.13 to R25.17) | 2 (wait, air) | 2 | Jump velocity is derived at build time from the jump height and gravity. Jitter is drawn from Enemy_Random. Direction comes from the Player side or Enemy_Random. A blocked jump zeroes horizontal motion. |
| Dropper (R25.25 to R25.28) | 3 (hang, fall, rise) | 2 | Holds spawn Y. Triggers on horizontal overlap with the trigger width and the Player below. Rises at half the fall speed, minimum 1/16 pixel per frame. |
| Turret (R25.29 to R25.31) | 1 | 0 | Aimed mode picks the nearest of 8 directions by comparing `|dx|` and `|dy|` against the 2.414 and 0.414 slopes with shifts and adds. |

The Engine documentation lists each Archetype's observable behavior, defaults and parameter ranges (R25.35).

### 5.17 Shared Enemy parameters, Hit_Reaction and Enemy melee (R24, R26)

- The `enemy_table` row holds Health, contact damage, speed (already converted to 8.8, R24.4), sprite, drop settings, Movement_Class, Solid_Collision_Flag, gravity and terminal fall velocity (8.8; the physics file values when the Enemy sets none, R24.21), Armor_Level, Hit_Reaction settings and the Enemy_Weapon (R24.2, R24.11 to R24.14). A Hopper row also holds its initial jump velocity, computed by the Build_Tool from the jump height and the Enemy's gravity (R25.36). The Build_Tool applies per-Archetype defaults and rejects invalid Movement_Class values and undeclared parameters (R24.8, R24.10, R24.15).
- On a surviving hit, `apply_hit_reaction()` loads `hit_timer` with the stun duration or with `ceil(distance / speed)` frames of Knockback (the Build_Tool precomputes it) and sets the Lifecycle_State to `stunned` or `knocked_back`. With both, one counter runs for the stun duration and the Knockback motion ends first (R26.3 to R26.8, R26.16). Further hits damage the Enemy but never restart or extend the timer (R26.9). A killing hit skips the reaction (R26.10).
- Invulnerable and under-piercing hits do no damage and no reaction, destroy the projectile and play the deflect sound if defined (R26.11, R26.12). The Turret default Hit_Reaction is none, and Bosses default to none (R26.1, R26.14).
- **Enemy melee attack** uses `attack_phase` and `attack_timer`. It starts when the Player overlaps the reach area and the previous attack is finished. During startup, active and recovery the Archetype update is skipped while gravity, collision and contact damage continue (R24.16, R24.17). Damage is dealt at most once per attack and never before startup ends (R24.18, R24.20). A reaction that ends an attack restarts it only with the recovery phase (R24.19, R31.28).
- Enemy projectiles come from the enemy projectile category. A shot is skipped, with no queue, when the category has no free OAM entries (R27.1, R27.2).

### 5.18 Items and resources (R40, R41)

**Items and classification (R41).** The `item_table` row has an effect type, an amount or Ability_ID, a sprite. The Build_Tool sets a `protected` bit for grant Ability, upgrade Main_Weapon and the two raise-maximum effects, and for Placed_Items and rewards. Restore effects are evictable (R41.2, R41.3). Protected_Items stay until collected or the Room unloads (R41.4). The Build_Tool rejects an Item whose Sprite count exceeds the drops and Items budget (R41.5).

**Resources (R40).** Pickups add their amount and cap at the maximum. Raise-maximum Items add to the maximum, (R40.3 to R40.7). Weapons spend Ammo only when their cost is above 0 (R40.8). At zero Health the death flow of R51.10 and R51.11 runs: death animation, one life lost, then respawn at the most recent Checkpoint, or the Room entry position when there is none, with Health at the maximum and Ammo unchanged (R40.2).

**Minibosses (R38).** (Removed: Minibosses were dropped from the project.)
### 5.26 Freezing and the Fireball (R60, R61)
Approved by the user until play-testing (2026-12; docs/spec-proposals/mage-spell-2-freeze.md). The parts that build it may refine these notes; a change of behavior goes back to the user. As built (task 29.2 parts A to C): frozen is a flag (`EF_FROZEN` of `enemy_flags`) with a 2-byte timer, not a new Lifecycle_State; the Player's collision with frozen boxes is `frz_phys` in bank 7, after each axis's Metatile test (docs/engineering-notes/task-29/29.2-freeze.md, 29.2-freeze-platform.md).
- A frozen Enemy is a new Lifecycle_State `frozen` (from active or frozen, to active, despawned). Its timer is 2 bytes (600 frames at 10 seconds); `enemy_timer` is 1 byte, so the freeze uses a second byte.
- The Player's collision checks the boxes of the frozen Enemies (at most the Enemy_Pool size, 4) after the Metatile checks of each axis. This is new code in the physics step (bank 0, 563 free bytes in the mage ROM) or bank 7 (1,550 free) through a trampoline. Cost per frame with no frozen Enemy: one loop over 4 bytes.
- The Fireball is new code in the Enemy bank (bank 4, 807 free in the template's `--game` ROM).
- A Room needs a lava Metatile (hazard) to place a fireball in. Placeholder art until the user gives the look of the game.
- Everything is under `-D FREEZE` and `-D FIREBALL`, off by default. No other ROM's pin moves.
### 5.27 Stun spells (R64)
Approved by the user 2026-12 (docs/spec-proposals/mage-spell-4-lightning.md). The parts that build it may refine these notes; a change of behavior goes back to the user. As built (task 29.2, spell 4):
- A stun spell is a ranged Weapon, not a new Weapon kind: the weapon_table row has the stun frames in byte 9 (a ranged row has no melee height) and `stuns_bosses` in bit 0 of byte 10 (no melee x offset). The projectile motion `burst` is motion id 2 of `projectile_table` and of `projectile_box_table` (id 2 was reserved).
- The area is the existing detonation (R23.26): a burst projectile with `fuse: 1` and a radius of 1 to 4 Metatiles (or `screen`). Only the start point is new: `proj_spawn` adds half the Player_Hitbox width for a burst (`stun_side`), whichever way the Player faces, where a forward shot adds the full width facing right and nothing facing left.
- The stun itself is `stun_try` (an Enemy; it calls `frz_try` first when -D FREEZE is on) and `stun_boss` (a Boss), called from `apply_core` and `apply_boss` of combat.s. A detonation reaches them through the same calls as a hit. They set the lifecycle state `stunned` and the frames in `enemy_hit` or `boss_hit`: no new RAM.
- All of it is under `-D STUN`, linked only in the --game ROM of a project with a Weapon that has `stuns`. Code bank 0 is 98 percent full, so the three routines are in the $C000 code area (the CODE segment), which makes the fixed-code reserve of a stun ROM `STUN_FIXED_EXTRA` (160 bytes) larger; no other ROM changes. The code is 167 bytes (`stun_side` 27, `stun_try` 84, `stun_boss` 56); bank 0 shrinks by 4 bytes (`apply_boss` gains a 3 byte jump, `proj_spawn` loses 7).
- Held in place (fixed at the user's report): the Knockback motion of a stunned Enemy follows its Hit_Reaction (knockback or both), so a spell stun of a Patrol slid it at the Knockback speed for the whole stun. `stun_try` now marks a spell stun with `enemy_timer` = $FF (unused while stunned: it counts only spawning and dying), `knock` (enemy_a.s, bank 4) does no motion for a marked stun, and the end of the reaction clears the mark. An Enemy with the Invulnerable_Flag (the lava fireball) is not stunned. No RAM.
- The look (added at the user's order): its own `weapon_icons` Tile; a ring of the explosion's 8 Sprites around the center of the Player_Hitbox, growing to the edge of the square in 12 passes (`game_blast` with `strike_fx` set and the radius table `ex_r2`, from the generated `STRIKE_WEAPON` and `STRIKE_HALF`; a burst is never the followed `BLAST_KIND`); a screen flash, the greyscale bit of PPUMASK for 3 passes. 1 byte of RAM. Not built: a sound.

### 5.28 Moving platforms (R65)
- A Platform is an Enemy of the Archetype Platform (Archetype index 10): it uses the Enemy_Pool, the spawn and despawn of R29 and its Sprite_Definition like any Enemy. The Build_Tool forces the Invulnerable_Flag and Hit_Reaction none; `enemy_param_table` holds the flags (bit 0 vertical, bit 1 the first move toward smaller x or y), the distance in 1/256 pixel and the pause.
- Update (`platform_a.s`, code bank 11, a code bank of the `--game` ROM only with `-D PLATFORM`; `enemy_a.s` dispatches to it through `call_bank`): the Archetype_State holds the phase (out, stop, back, stop), the distance moved in the current move (8.8) and the frames of the stop. Before it moves, the Platform tests whether the Player stands on its top (GROUNDED, the row under the hitbox is the top row of the box, overlap on x); after it moves it carries that Player by the same whole pixels (on x only when the leading column is not solid, `props_at`). Each update sets bit 6 of `ph_frz`.
- Collision: the solid-box hooks of the frozen Enemies (`physics.s` checks, `frz_any`, `ph_frz_call`; `freeze_a.s` `frz_phys`) are built for `-D FREEZE` or `-D PLATFORM` (`SOLIDBOX`). `frz_any` reports a live Platform from bit 6 of `ph_frz`; `fz_next` accepts an active Platform only in a landing (moving down) or a standing test, with a tolerance of 5 pixels for a top that rose into the Player. With `-D PLATFORM` `freeze_a.s` is in code bank 11 too, and `sp_hit` returns to code bank 7 (no `SPLASH_FIXED`).
- No new RAM: the scratch is `regsave`, and the Platform flag is a bit of `ph_frz`.
- The OAM cache has 4 slots (slot = Sprite_Definition index and 3): a game that adds a Platform Sprite_Definition chooses the names so that the Platform and the Player do not share a slot (the build's `sprite cache slots` warning).

