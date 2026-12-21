# Content catalog decisions (task 13B): Enemies and Bosses
Status: ALL SECTIONS DECIDED and applied in 13B.5 (catalog-applied-13b5.md). Earlier status text: Enemies, weapons, ammo, Special_Items, Abilities (slide), key items, environments, the HUD and the default numbers are decided; the Boss roster is deferred by the user. Written with the user. Each entry is marked decided (the user said so), pending (recommended by the orchestrator, not yet confirmed) or open. No requirement or design file is edited; 13B.5 applies approved edits. Abilities, flags, options, weapons and items (13B.1, 13B.2) are not discussed yet.
## 1. Enemy types (13B.3)
### Decided
- **Sine_Flyer ignores terrain.** A flying Enemy has the Solid_Collision_Flag false, so it passes through walls and floors, and turns around at the left and right ends of the Room (R25.11). It never dives at the Player. Every Sine_Flyer of the catalog keeps the flag false. No spec change.
- **The Shooter's weapon is chosen per Enemy.** The Enemy_Weapon names any ranged projectile of `projectiles.yaml` (motion straight or arc, its own sprite, speed, lifetime, damage). No spec change.
- **No exploding Enemy shots.** Enemy projectiles keep ignoring the detonation settings; they vanish at a solid Metatile or at their lifetime. No dynamite thrower, no engine work.
- **Enemy shapes** come from each sprite's own hitbox (1 to 64 pixels, with offsets) and frame size (up to 8 x 8 Tiles). Different Enemies may be low or tall. No spec change. Limits: the Sprite_Budget and 8 sprites per scanline (the flicker rule).
- **Enemy bullet speed** is set per projectile definition (1 to 127 in 1/16 px per frame, default 32); each Enemy_Weapon names one projectile, so different speeds are different projectile definitions. No per-Enemy override.
- **Exactly the six built-in types:** Patrol, Shooter, Sine_Flyer, Hopper, Dropper, Turret. (decided)
- **The Turret keeps its eight directions;** only the Player loses diagonals. (decided)
- **Shooters outrange the Player's starting weapon on purpose** (the default Shooter range of 8 Tiles is 64 px, the Main_Weapon about 48 px). (decided)
- **Health, damage, speed and drop numbers wait for 13B.2** (they depend on the Player's Health and the weapons' damage). (decided)
### Also decided (the user accepted the recommendation after the explanation)
1. One Custom_Enemy_Archetype in the Reference_Game (R48.25), a "tumbleweed" (the example of design 5.14: 3 bytes of state, 4 behavior states, grounded, Hit_Reaction none, parameter `bounce_height` 8 to 64 px, default 24). Proposed behavior, different from the Hopper: it slides steadily along the ground, bounces on each landing with a lower bounce each time, hops while reversing at a wall, and reverses when shot. State bytes: direction and bounce count, a timer, the current bounce height. (decided)
2. The six western Enemies of R48.24 stay (rattlesnake Patrol, outlaw Shooter, vulture Sine_Flyer, jackrabbit Hopper, bat Dropper, cannon Turret); armored variants at Armor_Level 1, 2 and 3 are the outlaw, a vulture and the cannon; the rattlesnake bite is the melee Enemy. Three size classes: low 16 x 8, medium 16 x 16, tall 16 x 24. (decided)
### Notes
- Only Patrol, Shooter and Sine_Flyer exist in the engine (task 10.3). Hopper, Dropper and Turret are task 17.1; melee Enemy weapons, armor and the Invulnerable_Flag are 17.2.
## 2. Boss types (13B.4)
### Decided
- **Rules for Boss design (C of the discussion):** Bosses never need a downward or diagonal shot; a Weak_Point box is at or above the Boss's level (the default offset y is -16); arenas allow the Player to stand within the Main_Weapon's range of 48 pixels; later Bosses have Armor_Level 1 or higher so the weapon progression matters (the levels are set in 13B.2); rewards are set in 13B.1 and 13B.2; the Custom Boss is designed last; Minibosses stay removed.
- **No change to the Boss types.** The user's questions on the Duelist, Weak_Point, Arena_Hazard and Segmented were to understand them, not to make them harder. The built-in behavior of R34 to R36 stands as written: the Duelist has no phases, and Weak_Point, Arena_Hazard and Segmented have no attack of their own.
- **Background_Boss (asked for by the user):** a large Boss drawn as background Metatiles and hit at 1 to 4 Weak_Spot Sprites that open, close and move between positions; a Boss that stays in place only for now. Approved by the user: `background-boss-13b.md`; build task 17.9.
### Open
- **The roster: decided in section 8.** (Original open text:) Constraints from the spec: at least five Bosses, one per Area (R48.9); at least four of the six built-in types (R48.27); at least one Custom_Boss_Archetype (R48.28); each Phase_Runner Boss has a second phase at 50 percent Health (R48.14). The orchestrator's suggestion, not accepted: Phase_Runner bandit chief, Weak_Point giant rattlesnake, Duelist gunslinger, Segmented train, a Custom Boss finale; Arena_Hazard (the saloon) left to fixtures because it needs task 19.1.
### Notes
- Only Phase_Runner is built (task 11.2, tested with Shooter attacks). The Duelist and the building-block attacks are 17.3, Arena_Hazard and Weak_Point 17.4, Segmented and Summoner 17.5, custom Bosses 17.7.
## 3. Weapons, ammo upgrades, Special_Items and Abilities (13B.1, 13B.2)
### Four categories (decided by the user)
| Category (user's word) | Engine term | What it is |
|---|---|---|
| Starting weapon | Main_Weapon | The gun the Player starts with: ranged, short range (13A.3). Never runs out. |
| Ammo upgrade (temporary) | Temporary_Weapon | Special ammo picked up in a Room, with a limited quantity (for example rapid fire). When it runs out it is gone until the Player loots it again. |
| Special item | Special_Item | A held item with its own ammo or use, selected with SELECT (for example dynamite). |
| Ability | Ability | A traversal or movement skill (for example double jump, slide). |
Internal note: today a Special_Item is switched on by an Ability_ID bit through the `weapon_unlock` Ability effect (the Ability_Mask has 16 bits). That stays as the mechanism, but the guides and the catalog list Abilities (traversal) and Special_Items separately.
### Decided: removals and changes (the user's words: "dont want buckshot", "drop the pickaxe", "drop the flare")
- **Buckshot stays** (reversed by the user after 13A.2: "lets keep buckshot in the game, could be fun"). It remains a Temporary_Weapon with a 3-shot fan, armor piercing 1. It was first decided removed ("dont want buckshot").
- **The pickaxe is removed**, with its Ability Pickaxe_Skill (id 5, stays reserved).
- **The flare is removed**, with its Ability Torch (id 6, stays reserved).
- **Rapid fire becomes a rounds weapon:** it has a default number of rounds (a use limit, not seconds), and when the rounds are gone the Player loses it until it is looted again.
- **Starting weapon:** a short-range gun (13A.3). Special ammo with a limited quantity can be picked up, rapid fire first; "later versions" of ammo are TBD.
- **Kept without comment** (not mentioned by the user, so unchanged): Dynamite and the Lasso as Special_Items.
### Open (recommended answers, not yet confirmed)
1. **Spear (melee Temporary_Weapon) and sword (melee Main_Weapon of the demo).** Recommended: drop both from the game; the melee Weapon_Kind stays in the engine for Enemies. Then no Player weapon is melee.
2. **Rapid fire rounds.** Recommended: 30 rounds by default, at most 60 held; a second pickup while it is active adds 30 up to 60.
3. **Armor piercing.** With the pickaxe (2) gone and buckshot (1) kept, the sources are: pistol 0, rapid fire 0, buckshot 1, dynamite 1. Recommended: levels 2 and 3 come with the later ammo upgrades (TBD); until then the Reference_Game's armored Enemies use level 1 only.
4. **Slide.** There is no slide in the spec or the engine (only the Ability effects `extra_jump` and `weapon_unlock` exist). Double jump exists. Slide is a new Ability and needs its own definition: what it does, how far, whether it gives invincibility frames, whether it can be used in the air, and whether it fits under low ceilings. Recommended: decide it in 13B.1 and add a build task.
5. **Names.** Recommended: keep the engine terms (Main_Weapon, Temporary_Weapon, Special_Item, Ability) in the code and requirements, and use the user's words in the guides with the table above.
### Requirements that these decisions change (proposed; none edited)
- R48.6 (names Pickaxe), R48.47 (at least three Temporary_Weapons: one timed, one with a use limit, one with a shot pattern; and one Special_Item of each action including a melee Weapon), R48.40 (armor progression 0, 1, 2, 3), the glossary examples, and the weapon examples in R23.
- Fixtures and demos that use the removed items: 14 projects (arena, boss_probe, boss_sprites, boss_world, checkpoint_world, combat_probe, combat_world, flow_sound, gate_world, hook_demo, hud_boss, hud_demo, hud_item, message_demo) and about 60 files each mention pickaxe or torch, 39 mention buckshot, 34 mention flare. The removal follows the precedent of `feature-removals.md`: ids stay reserved, tables keep their numbering, pins move once on purpose.
### Melee and the whip (added by the user after the list above)
Decided:
- **The game has Player melee weapons.** The starting melee weapon is a **whip**.
- **The whip upgrades to the lasso** (the grapple of today). The lasso hits longer. Near a Grapple_Point the attack button does not attack: it performs the grapple exactly as today (R23.39: a Grapple_Point within 16 px horizontally, within the range, in the facing direction or above, at least 8 px above the bottom of the Player_Hitbox; the Player is pulled to the landing position). Anywhere else the same button swings the lasso as a melee attack.
- **Armor-piercing ammo is another ammo upgrade type** (a Temporary_Weapon with a use limit and an Armor_Piercing_Level).
Open (the orchestrator's recommended answer first):
1. **Does the Player start with the whip only, or with the short-range gun as well?** The user said earlier "a starting gun, short range" (and 13A.2 and 13A.3 are written for a ranged Main_Weapon). Recommended: the whip is the only starting weapon and the Main_Weapon. Ranged fire comes from ammo upgrades (rapid fire, armor-piercing ammo), which are Temporary_Weapons and are ranged weapons by themselves, so no gun is needed. 13A.2 (aim up or forward) still applies to those. 13A.3 changes: no short-range default gun and no range upgrade for it; the whip-to-lasso upgrade replaces the `range_upgrade` Item. If the user wants both, the gun would be a second weapon in the SELECT cycle.
2. **How the upgrade works.** Recommended: an Item effect that replaces the Main_Weapon definition (whip to lasso) once, permanent, kept by a Checkpoint respawn, a Continue and a save, as the `range_upgrade` flag was planned to be.
3. **Armor-piercing level of the first armor-piercing ammo.** Recommended: level 2 (dynamite is 1), level 3 later (TBD).
4. **Lasso as a Special_Item goes away** (it becomes the whip's upgrade), so the Special_Items left are Dynamite only, for now.
Effects on earlier decisions: the spear and sword question (open item 1 above) is replaced by this one; a melee Temporary_Weapon such as the spear can still exist as an ammo upgrade if the user wants it.
### Decided after the whip question (the user's answers)
- **The Player starts with the whip only.** It is the Main_Weapon. There is no starting gun.
- **Guns are special ammo pickups only** (Temporary_Weapons: rapid fire, armor-piercing ammo, later types). They have **maximum range**: the 48 pixel short-range rule of 13A.3 is dropped; the projectile lifetime of an ammo upgrade is long (the Room edge ends it).
- **Upgrades of the main weapon (ammo and the like) do not persist through death.** (See the open conflict below for the lasso.)
- **The first armor-piercing ammo is level 2** (dynamite 1); level 3 later.
- **The Lasso Special_Item goes away** (it becomes the whip's upgrade); Dynamite is the only Special_Item for now.
### Open after these answers (the orchestrator's recommended answer first)
1. **Does the lasso upgrade persist through death?** The user wrote that upgrades of the main weapon (ammo, etc.) do not persist. Ammo is lost on death already (R51.11). If the lasso upgrade is lost too, the Player returns to the whip and cannot use Grapple_Points until the lasso is found again, so a Checkpoint past a Grapple_Point gap could be impassable (a soft lock). Recommended: ammo upgrades are lost at death, the lasso upgrade is kept (it is traversal progress, kept by a Checkpoint respawn, a Continue and a save, like an Ability). If the user wants it lost, the Build_Tool must check that no Checkpoint lies beyond a Grapple_Point gap the Player cannot cross with the whip, and a Boss reward cannot be the lasso.
2. **Boss and arena rules change with a melee start.** The Player's reach is the whip (about 24 pixels, the lasso about 40; numbers in 13B.2), not 48. A melee swing goes forward in the facing direction only. So a Weak_Point box must be hittable by a forward swing at the Player's height, or a Boss must supply ammo for shots upward; the earlier rule "a Weak_Point box is at or above the Boss's level" is replaced by that. Recommended: yes.
3. **Slide** (a new Ability): defined below and confirmed; built in task 13A.9.
4. **Requirements and tasks that change** (none edited): R4.22, R48.6, R48.14 (the ranged pistol Main_Weapon), R48.40, R48.47; tasks 13A.3 (rewrite: whip, lasso upgrade, no short-range gun, no `range_upgrade`), 13A.7 (the lasso Special_Item also goes), and new tasks for the whip and lasso and for slide.
### Decided after the slide discussion (the user's answers)
- **The lasso upgrade is permanent and survives death** (kept by a Checkpoint respawn, a Continue and a save). Ammo upgrades are lost on death. Open item 1 above is closed; no soft-lock check is needed.
- **Slide has no invincibility.** The Player slides when holding Down and running (a horizontal direction held) and presses B. The slide goes in the running direction.
- **The Player's hitbox is smaller while sliding.** (The user asked why it would not be; the orchestrator's concern was the stand-up problem of the removed crawl, which the rule below answers.)
- **The Player can swing while jumping**, so a melee swing in the air reaches higher hitboxes. This replaces the earlier idea that a Weak_Point box needs ammo for upward shots.
### Slide: details (confirmed by the user)
1. **Hitbox:** 10 wide and 12 tall while sliding (standing: 10 x 24, bottom edge kept), so a slide passes through a one-Metatile-high gap. The Camera follows the Player_Position, not the current hitbox (13A.1 must say "the standing Player_Hitbox"), so the screen does not jump when the hitbox shrinks.
2. **Standing up under a low ceiling:** the slide lasts about 16 frames (about 40 pixels). At its end, if the standing hitbox would overlap a solid Metatile, the slide continues in the same direction until the Player can stand. If a wall stops the Player while it cannot stand, the Player stays low and can only slide back the other way (Down plus the other direction plus B). The Build_Tool rejects a low passage longer than the slide distance, so a slide always reaches a place to stand: a Config_Error naming the Room and the passage.
3. **Rules:** the Player cannot slide in the air, cannot attack or use an item during a slide, cannot start a slide on a ladder, and a slide that leaves a ledge turns into a fall. Contact damage and hazards apply as normal during a slide (no invincibility).
4. **Down alone or Down with no horizontal direction plus B** is a normal attack (there is no downward aim).
5. **Weak_Point rule (replaces the earlier one):** the box must be reachable by a forward swing from the ground or from the top of a Full_Jump without Double_Jump (the Physics_Report gives the jump height); the Build_Tool warns when it is not.
6. **Cost:** a new Player state (physics), a second hitbox, the slide animation, the low-passage check, and tests; every Player-hitbox user (doors, transitions, damage, the vertical Camera) is checked.
## 4. Key items: inventory flags (13B.1, task 13A.10)
Asked for by the user: items that exist only in the Player's inventory as an on/off flag, for example a canteen the Player either has or does not have; having the canteen lets the Player survive the harsh desert.
### Proposed (the orchestrator's recommendation, not yet confirmed)
1. **A key item is a flag in the Ability_Mask.** Add the Ability effect `key` (no parameters). It reuses the Item effect `grant_ability`, the pickup message, the HUD icon, the Ability_Gate check and the Save_Record, so there is no new RAM and little new code. Limit: the Ability_Mask has 16 bits (Ability_ID 0 to 15) shared with double jump, slide and Dynamite; ids 4, 5 and 6 are reserved by the removals. If the catalog needs more than 16, widen the mask to 24 or 32 bits (2 more bytes of RAM) in 13B.1.
2. **Gates:** an existing Ability_Gate can require a key item (a locked passage).
3. **Environment:** a new Room property `environment` (set in the Tiled map, with an Area default in `areas.yaml`): a name, the key item that protects against it, the Health lost each time and the interval in frames. Example: `desert`, protected by `canteen`, 1 Health every 240 frames. While the Player is in such a Room without the key item the Health drains; with it, nothing happens. The drain does not apply during a Message_Screen, a Room_Transition or the title.
4. **Feedback:** the Area_Intro or a HUD message tells the Player on the first entry (for example NEED WATER); the Player flashes on each loss and the damage sound plays.
5. **Death by the drain** counts as a normal death (lives, respawn at the Checkpoint, Health full).
### Open questions for the user
- Does the drain stop at 1 Health (it can only hurt, never kill) or can it kill? Recommended: it can kill.
- Is the rate the same everywhere, or set per Room? Recommended: per environment definition, so a desert and a mine can differ.
- Is the canteen the only key item for now, or are there others (a lantern, a key, a map)? The list is for 13B.1.
- Does the key item show on the HUD? Recommended: yes, the existing Ability icon.
### Decided after the key item questions (the user's answers)
- **The environment drain can kill** (and should); a death by the drain is a normal death.
- **The rate is set per environment definition** (a desert and a mine can differ).
- **The lantern is a second key item.** It brightens dark areas: without it a dark Room uses a dimmed palette set so the Player cannot see well; with it the normal palette. So an `environment` has two kinds: `drain` (Health loss, the canteen) and `dark` (the dimmed palette set, the lantern). The dark palette set is one more entry of `areas.yaml` / the palette file (R45 palettes); the Fade_Transition and Area_Intro use the Room's palette as today.
### Keys that open doors (asked by the user)
Today (the engine's Ability_Gate, R11.11 and R11.23 to R11.25 of the world requirements, built in task 11.4): a Door or a Doorway can be guarded by an Ability_Gate. It stays locked until the Player holds the Ability named by the gate. Pressing Up at a locked Door plays the blocked sound and shows the `locked_door` message. A gate can also cover a rectangle of a Room (a blocked passage). The Ability is a permanent flag: the Player is not using it up, so every gate that names it opens, and it stays open. The Build_Tool computes reachability from these flags. A per-gate message is deferred to task 14.1.
Proposed (not yet confirmed): permanent coloured keys. A key item (the Ability effect `key`) named for a lock, for example red key or saloon key, opens every Door or gate that requires it, is not consumed, and survives death and a save. No new engine code is needed beyond 13A.10; a Door that needs a key item is an Ability_Gate that names it. The alternative, a consumable key (a count, one per Door, the Door stays open), needs a per-Door opened flag, a key count on the HUD and a Build_Tool softlock check that cannot be proven (a key can be spent on the wrong Door); it is not recommended.
Open: the number of key items shares the 16-bit Ability_Mask (see section 4); every colour is one bit.
### Decided: key model
- **Permanent coloured keys** (the Ability effect `key`; each colour is one bit of the Ability_Mask; not consumed; open every Door or gate that requires them; survive death and a save).
## 5. HUD redesign (13B.1; a build task is added after the user answers)
Proposed by the user: a simple HUD that shows the Player Health bar labelled PLAYER; the Boss Health bar labelled BOSS; the current weapon as a Metatile-sized icon (the whip by default, changing when ammo is picked up); a row of Special_Item icons with the selected one highlighted (a selected Special_Item such as dynamite overrides the weapon while selected); and a row of other inventory items (keys, canteen, lantern) that appear once collected.
### Geometry the orchestrator found
- The HUD_Band is 32 pixels (4 Tile rows). The HUD_Safe_Area is only Tile rows 2 and 3 (pixels 16 to 31) and columns 1 to 30 (R45.24). So the essential HUD has 2 Tile rows, 16 pixels, of height.
- A Metatile icon is 16 x 16 pixels (2 x 2 Tiles) and uses the whole safe height. Two bars with labels need two Tile rows. They cannot all be Metatile-sized in one band.
- The HUD_Message_Line is Tile row 3, columns 2 to 29, and covers what lies there while a message shows (accepted in 13.1).
- The HUD Tile bank holds 128 Tiles: the font, the bars, and every icon (a 2 x 2 weapon icon is 4 Tiles; a highlighted Special_Item needs a second graphic).
### Recommended layout (not yet confirmed)
| Place | Content |
|---|---|
| Columns 1 to 2, rows 2 to 3 | the weapon icon, 2 x 2 Tiles (a Metatile), one graphic per weapon (whip, lasso, rapid fire, armor-piercing ammo, later types) |
| Columns 3 to 4, row 3 | the rounds left of an ammo upgrade (two digits), blank for the whip and lasso |
| Row 2, columns 6 to 21 | the word PLAYER and the Health bar |
| Row 3, columns 6 to 21 | the word BOSS and the Boss Health bar, drawn only while a Boss is active |
| Row 2, columns 23 to 30 | the Special_Items, 1 x 1 Tile icons, the selected one highlighted, with the ammo digit of the selected one |
| Row 3, columns 23 to 30 | the inventory icons (keys, canteen, lantern), 1 x 1 Tile, each drawn once held |
Only the weapon icon is a Metatile. The other icons are 8 x 8 Tiles. If the user wants every icon at 16 x 16, the HUD needs more height (a HUD_Band of 48 pixels, which makes the Playfield 192 pixels, 12 Metatile rows instead of 13, and changes every Room map, the Scroll_Split and the vertical Camera: not recommended), or the bars move into Tile rows 0 and 1, which the display may hide (the user's overscan test decides).
### Questions for the user
1. Is a Metatile weapon icon with 8 x 8 icons for the rest acceptable?
2. Is the top 16 pixels (Tile rows 0 and 1) visible on the user's display? If it is, those rows could hold the bars as non-essential text.
3. Where does the lives counter go (R51.9, today an element of the HUD)?
4. Does the message line stay on row 3 and cover the Boss bar or the inventory icons for its 120 frames?
### Revision after the user's question (the Special_Item row is redundant)
The weapon icon (a Metatile) already shows the selected Special_Item, so the separate row of Special_Item icons (row 2, columns 23 to 30) is dropped. Recommended layout now: the weapon icon (columns 1 to 2) shows the equipped weapon or the selected Special_Item; the rounds or ammo of the equipped item are the two digits at columns 3 to 4 of row 3; PLAYER and BOSS as before; the inventory icons (keys, canteen, lantern; 1 x 1 Tile, shown once held) use both Tile rows of columns 23 to 30 (up to 16). The player learns which Special_Items are held by cycling with SELECT. Option, not recommended unless asked: one small pip per held selectable item with the active one lit, in row 2 columns 3 to 4. The HUD Tile bank saves the highlighted graphic of every Special_Item (each item needs one 2 x 2 weapon icon of 4 Tiles).
### Decided after the HUD questions
- The user's display is not a constraint on the HUD (the safe area stays rows 2 and 3).
- No lives counter on the HUD: the remaining lives are shown on the Ready_Screen (R51.9's `lives_counter` element is dropped from the HUD proposal; a requirement edit awaits approval).
### Messages (the user asked what messages are shown)
- Today: one HUD message line text, `locked_door` (one line, row 3, 120 frames). Full-screen messages (a freeze): the Ability acquisition message (180 frames) and the Boss title card.
- Candidates from this session: the environment warning on first entry (NEED WATER, TOO DARK); the pickup of a key item (red key, canteen, lantern); a locked Door that names its key (per-gate message, deferred to task 14.1).
- Recommended: Abilities that change what the Player can do (double jump, slide, the lasso) keep the full-screen message; key items (keys, canteen, lantern) use the one-line HUD message ("GOT RED KEY") with no freeze; the message line stays on row 3 and covers the Boss bar or the inventory icons for its 120 frames (a pickup message appears when no Boss is active); the environment warning is one line. Open until the user answers.
### Decided: messages (the user's answers)
- **The one-line HUD message feature is dropped** (task 13A.11 removes it). A locked Door gives the blocked sound only.
- **Full-screen messages are used when a key item is picked up** (a key item is an Ability with the `key` effect, so the Ability message applies).
- **No environment warning message;** another way to alert the Player will be decided later.
- With no message line, row 3 is never covered: the Boss bar and the inventory icons are always visible.
## 6. Default numbers (13B.2): one table for one approval
Status: APPROVED by the user ("sure, fine"). These are the Reference_Game defaults; they are tuned in play-testing. What the user approved earlier: armor-piercing ammo at Armor_Piercing_Level 2, dynamite at 1, the cannon at 2, the slide at about 16 frames and 40 pixels, ammo range at least 256 pixels. The rapid-fire 30 and 60 was offered as a recommendation and not answered; it is in the table. The other values were never proposed until now. Every value is a Game_Config default the user can tune later during play-testing.
| Item | Values |
|---|---|
| Player | Health 20; invincibility after damage 120 frames (2 seconds, R48.14) |
| Whip (Main_Weapon) | melee, damage 2, reach 24 px (Melee_Hitbox 24 x 8, offset x 8, offset y 8), startup 2, active 6, recovery 8 frames, Armor_Piercing_Level 0 |
| Lasso (upgrade) | melee, damage 2, reach 40 px (Melee_Hitbox 40 x 8), the same frames, level 0; grapple range 64 px, pull speed 4.0 px a frame |
| Rapid fire (ammo) | 30 rounds a pickup, at most 60 held, damage 1, fire interval 6 frames, 4 shots on screen, speed 4 px a frame, level 0 |
| Armor-piercing ammo | 10 rounds a pickup, at most 20 held, damage 3, fire interval 15 frames, 2 shots on screen, speed 4 px a frame, level 2 |
| Dynamite (Special_Item) | damage 8, fuse 120 frames (R48.6: 2 seconds), radius 2 Metatiles, start 3, at most 9, level 1 |
| Slide | 16 frames, 2.5 px a frame (40 px) |
| Desert drain | 1 Health every 240 frames (4 seconds) |
| Enemies (Health / contact damage) | rattlesnake 2 / 2 with a bite of 2; outlaw 4 / 2, bullet 2; vulture 2 / 2; jackrabbit 3 / 2; bat 2 / 2; cannon 6 / 2, shot 3, Armor_Level 2; tumbleweed 3 / 1 |
| Armored variants | an outlaw at Armor_Level 1 (Health 4), a vulture at 2 (Health 3), the cannon at 2 |
With Health 20 and damage 2, the Player survives 10 hits. The whip kills a vulture or a bat in one hit and an outlaw in two; rapid fire needs two to four rounds; an Armor_Level 2 Enemy needs armor-piercing ammo.

### Decided: knife and lasso (the user, after the 13A.2 session; replaces the whip and lasso upgrade above)
- A weapon that doubles as a grapple is dropped. The **starting Main_Weapon is a pocketknife** (small, melee, forward). The upgrade is the **Bowie knife** (longer melee), by the `upgrade_main_weapon` Item effect (permanent, survives death, Continue and a save). Reach numbers are placeholders for 13B.2 (the table below calls them whip 24 px and lasso 40 px; read them as pocketknife and Bowie knife). A cavalry saber was the alternative name.
- **The lasso stays a Special_Item** (chosen with SELECT) and is only a grapple, still gated by its Ability (id 4, stays). No Main_Weapon has the `grapple` property; the attack press never grapples; R23.39 is not amended. The lasso gets a drawn rope while the pull runs (13A.3).
- This supersedes the lines above that say the whip upgrades to the lasso, the Lasso Special_Item goes away, and the grapple range and pull speed belong to a lasso upgrade row. Dynamite and the lasso are the Special_Items. Wherever the tables and the HUD proposal say "whip" read pocketknife, and "lasso (upgrade)" read Bowie knife; the weapon icon list becomes pocketknife, Bowie knife, rapid fire, armor-piercing ammo, buckshot and later types.

## 7. Abilities, flags and options (13B.1)
Status: APPROVED by the user. Answers: Slide is a Boss reward (the Player no longer starts with it); Double_Jump is in the Reference_Game and is a Boss reward; the four coloured keys are fine for now; Melee_Skill and Zap_Skill stay out of the game (test fixtures only).
### Abilities (the 16-bit Ability_Mask, no new RAM)
| Id | Name | Effect | How the Player gets it |
|---|---|---|---|
| 0 | free | | |
| 1 | Slide | `slide` (16 frames, 2.5 px a frame, hitbox 12 px tall) | Boss reward (which Boss: 13B.4) |
| 2 | Double_Jump | `extra_jump` | Boss reward (which Boss: 13B.4) |
| 3 | Dynamite | `weapon_unlock` (Special_Item) | pickup |
| 4 | Lasso | `weapon_unlock` (Special_Item, grapple only) | pickup |
| 5, 6 | Pickaxe, Torch | removed, ids reserved | |
| 7, 8 | Melee_Skill, Zap_Skill | test fixtures only, not in the Reference_Game | |
| 9 | free (the fixtures use it for Boots) | | |
| 10 | Canteen | `key`, protects against the desert drain | pickup |
| 11 | Lantern | `key`, lifts the dark palette | pickup |
| 12 to 15 | Red_Key, Blue_Key, Yellow_Key, Saloon_Key | `key`, open every gate that names them | pickup |
### Flags
- Key items are Ability_Mask bits: permanent, not consumed, kept through death, a Continue and a save.
- The Bowie knife upgrade (`upgrade_main_weapon`) is permanent and kept through death and saves. Ammo upgrades are lost at death and never saved.
- Boss defeat uses the 32 Defeated_Flags, unchanged.
### Options (Game_Config defaults, tuned in play-testing)
- Player Health 20; invincibility after damage 120 frames. `games/template/config/starting_state.yaml` says `max_health: 50` and is corrected in task 14.1.
- Starting weapon: pocketknife. No starting Abilities: `starting_state.yaml` of the template lists none.
- Environments: desert (`drain`, Canteen, 1 Health every 240 frames) and mine (`dark`, Lantern, dimmed palette set). Limits 16 environments and 8 dimmed sets.
- Numbers of weapons, ammo and Dynamite are in section 6.
### What this changes
- Requirements: none new. The Reference_Game list above is applied in 13B.5 (glossary examples, the Slide start of R18.12 to R18.16 if it says the Player has it from the start).
- Carried to later tasks: 13B.4 names the Boss that gives Slide and the Boss that gives Double_Jump; the Build_Tool reachability check already treats them as Ability gates; `games/slide_demo` keeps its starting Slide as a fixture.

## 8. Boss roster and numbers (13B.4)
Status: APPROVED by the user ("this is fine for now"; the values are Game_Config defaults, tuned in config files later). Answers: the roster and order stand; no sixth Boss (no Weak_Point giant rattlesnake); the Saloon_Key is a Boss reward; the custom finale is the Skeleton Outlaw; the Health values and phases stand; one shared Boss track for Bosses 1 to 4 and a separate final track; armor on Bosses 3 and 4 stays. This closes the open roster item of section 2.
| Area | Boss | Archetype | Health / contact | Armor | Structure and attacks | Reward |
|---|---|---|---|---|---|---|
| Frontier Town | Bandit Chief | Phase_Runner | 24 / 2 | 0 | Phase 1 (24 to 13): Shooter, bullet damage 2, speed 16, range 8 Tiles. Phase 2 (12 or less): the same Shooter, speed 28. | Slide |
| Desert Canyon | The Train | Segmented | 6 per part / 2 | 0 | 4 parts (engine and 3 cars), spacing 16, follow lag 4, speed 20. Bar is the sum (24). | Double_Jump |
| Abandoned Mine | Rock Golem | Background_Boss | 3 Weak_Spots of 8 / 2 | 1 | Cycle 180, open 60, starts 0, 60 and 120; each spot moves between 2 positions; the right spot fires an aimed Turret shot (damage 2) while open; `boss_defeated` layer opens the passage. | Health Upgrade (+25 max) |
| Saloon | The Gunslinger | Duelist | 30 / 2 | 1 | Telegraph 40, recovery 60 (vulnerable); attacks in order: straight shot, arc shot, double shot, 20 frames each, bullet damage 2. | Saloon_Key |
| Bone Gulch | Skeleton Outlaw | Custom_Boss_Archetype | 36 / 2 | 2 | Phases at 36, 24, 12. Phase 1: slow walk, aimed bone throw. Phase 2: adds Hopper-style leaps. Phase 3: both at higher speed. Needs armor-piercing ammo (12 hits of 3; 20 rounds held). | none (the ending) |
### Rules and consequences
- **Music:** one Boss track shared by Bosses 1 to 4, one final track for the Skeleton Outlaw (R48.15 asks for one; this adds one).
- **Boss Rooms hold only the Boss (R44):** the Player must bring Dynamite or armor-piercing ammo. A Build_Tool warning when Boss 3, 4 or 5 can be reached without a source of the needed level on the route is carried to 13B.5 as a build task.
- **Built-in types used:** Phase_Runner, Segmented, Duelist, Background_Boss (four of seven, meets R48.27) and one Custom (R48.28). Weak_Point and Arena_Hazard stay in test projects; Summoner is unused. R48.27's suggested assignment (train Segmented, gunslinger Duelist) holds; its saloon Arena_Hazard and giant rattlesnake Weak_Point are replaced, which 13B.5 edits.
- **Rewards:** Slide and Double_Jump are the Ability rewards of section 7; the Canteen is a pickup in Frontier Town, the Lantern a pickup before the mine.
- **Sprite_Budget:** the Boss sprites are checked against the Bosses category in 13B.5 when sized.
