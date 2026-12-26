# Engine features for the mage game (task 28.1)

> Renamed later (decided with the user): the keys `ammo_pool` and `ammo_cost` below are now `pool` and `cost`.
Status: approved by the user with every recommendation (2026-12) and applied: Requirements 56 to 59 in `requirements/09-mage-game-features.md`, the glossary terms, design 5.22 to 5.25 and the content symbols of design 1.3, the rows of requirements.md and design.md, and the tasks.md edits. R56.8 (CONTINUE equips the Main_Weapon, from D4) was added to the requirements text, so R56 has 9 criteria; the study rule that only a Desk saves is R59.5. Written from the user's design (2026-12) and from reading the code and the spec; where a statement depends on code I did not read closely, it says "to confirm in task N". Related: `mage-game-milestone.md` (applied), `engine-features-for-every-game.md` (R2.10: every feature is config or content only).
## The game, as the user described it
A mage frees the realm from an evil wizard. He starts with one spell, arcane blast (short range, minimum damage, no mana). He finds more spells in the areas. SELECT cycles the spells, shown as HUD icons. Every spell except arcane blast spends mana from a shared mana bar. Levitate: jump, then press and hold again to hover left and right for a set time, then gravity returns; no mana. Some spells light the background around the light, which matters in dark and interior rooms; the light can come from the mage, from a projectile, or from both. Save rooms look like a mage's study; the desk is the only place to save, and a study is also a teleport room to every study already visited.
## What already exists (so it is not rebuilt)
| Need | What the Engine has today | Where |
|---|---|---|
| Spell select | SELECT cycles the Main_Weapon, then each held Special_Item in weapons-file order, skipping a Special_Item whose Ability is not held (R23.9, R23.16) | `weapon.s` `wpn_select`, `game.c` |
| Spell icon in the HUD | The `weapon_icon` HUD element with a `weapon_icons` table (weapon to Tile); the Main_Weapon has an icon too | `hud.yaml` |
| Spell unlock | An Ability with the effect `weapon_unlock`, granted by an Item or a Boss | `abilities.yaml` |
| Refusal with no ammo | An attack with an empty Special_Item gives the Ammo_Warning, fires nothing and equips the Main_Weapon (R23.13) | `weapon.s` |
| Saves | Two alternating Save_Records with a checksum and torn-write safety; they hold the Flag_Bitfield, Ability_Mask, Item_Ammo, maximum values and the Respawn_Location; 8 KB battery PRG-RAM | R52, `save.c` |
| Whole-room darkness | The `dark` Environment: a dimmed palette set on the PPU until the Player holds a key item | `env.c` |
| Attribute bytes rebuilt from the map plus an override list | Used by gates; queued through the generic PPU buffer | `stream.s` `gate_patch`, `attr_calc` |
| A second Item_Ammo-style counter | Item_Ammo with a maximum, stored in the Save_Record | R23, R52.3 |
| Extra airborne jump | An Ability effect `extra_jump` with a count (R18.1, R18.2) | `physics.s` |
## Decisions
Every row is decided on approval. "Recommend" is my choice; the user may change any row.
| # | Question | Recommend | Why |
|---|---|---|---|
| D1 | How mana is stored | One shared pool kept as one extra Item_Ammo entry (with its maximum), so the Save_Record format stays; the record grows by the bytes of one entry | Saves, maxima and the "raise maximum" Items already handle Item_Ammo |
| D2 | How a spell spends mana | A Special_Item row gets `ammo_pool: mana` and `ammo_cost: N` (1 to 255); arcane blast is the Main_Weapon, so it never spends | Reuses the spend routine and the refusal of R23.13 |
| D3 | Mana refill | Mana pickups (an Item effect), the study desk refills Health and mana, and an optional `mana.regen_frames` (0 = none, the default) for a slow trickle | Pickups and a desk work with no per-frame cost; the trickle is one counter and is off unless a game asks |
| D4 | Does SELECT survive a save | No. After CONTINUE the Main_Weapon (arcane blast) is equipped, as R52 already restores | Keeps the Save_Record unchanged; R52.3 lists no selection |
| D5 | Spells against the 16-bit Ability_Mask | Plan at most 8 spells, 1 for levitate, and 5 for key and utility items; the Build_Tool already refuses more than 16 | The mask is shared by Abilities, key items and Special_Item Abilities |
| D6 | Levitate trigger and end | The second press in the air starts it while jump is held; it ends when jump is released or the frames run out; once per airtime; vertical speed is held at 0 and horizontal control is the normal air control | The simplest reading of "press and hold again" |
| D7 | Levitate with `extra_jump` | A Player who holds both spends the extra jumps first, then levitates on the next press | Keeps the existing Double_Jump rules unchanged |
| D8 | Levitate duration | A key `frames` on the Ability (1 to 255), default none; the mage game starts at 90 (1.5 seconds) and tunes it in 29.5 | The user said X seconds |
| D9 | Light sources | Both: a projectile light (`light_radius` on a weapon, lit while the projectile lives) and a worn light (a utility spell that turns the mage's light on for `light_frames`); at most 3 lights at once (the mage plus two projectiles); radius 0 to 2 cells | The user wants both and is unsure which; the cap bounds the cost |
| D10 | How unlit rooms look | New Environment kind `unlit`, separate from today's `dark` (global dimming): a room marks cells unlit; they use background palette 2 as a shared dim palette, and a lit cell goes back to its map palette. A room that uses palette 2 in its map is a Config_Error | A room has 3 background palettes (palette 3 is the HUD's); this keeps 2 real ones |
| D11 | Light update budget | At most `lights.max_bytes_per_frame` attribute bytes per frame (range 1 to 5, default 1: set by the 28.2 measurement, `docs/maintainer-notes/task-28/28.2-measurements.md`, because one byte costs about 1,200 cycles against 1,339 spare on the worst slice frame, and the queue takes 5 on a column frame); a light's edge may lag a frame | The generic PPU queue has 40 units while a column scrolls, 7 per attribute byte; the worst slice frame has 1,339 spare cycles |
| D12 | Study rooms | A `desk` placement in an ordinary one-screen Room (no shared layout feature). Using the desk opens a menu: SAVE, TELEPORT | I earlier said a shared layout would save a lot of ROM. A one-screen Room costs about 275 bytes, so 16 studies are about 4.4 KB of a 393 KB ROM, and no sharing is built |
| D13 | Visited studies | The Build_Tool gives each study a Saved flag; using its desk sets it; `game.yaml` `studies:` lists them (at most 16, a Config_Error above that); the teleport menu lists the studies whose flag is set | The Flag_Bitfield is already in the Save_Record; no format change |
| D14 | Save and teleport rules | The desk is the only Save_Point that is not a Checkpoint or a Boss: a game sets `saves: true` and uses `desk` placements only; teleport needs no mana | The user said saves happen only at desks |
| D15 | Teleport destination and screen | A Fade_Transition to the chosen study's Room and the desk spawn point; the Area_Intro does not show | Same path a Door uses; no new transition |
| D16 | Study menu UI | The Message_Popup band (HUD-bank font, box) with a cursor; the Player and Enemies wait while it shows; to confirm in 28.9 that the popup supports a cursor and Up/Down selection, else a small menu routine in bank 7 | The title menu is in the flow ROM only |
| D17 | Work RAM (task 28.3) | Build it only if the free RAM after 28.8 is under 16 bytes. My estimate of the new RAM is 20 bytes (mana regen counter, levitate timer and state, three lights with position and radius, light dirty state, menu cursor) against 40 free and 2 zero page free | Avoids a linker change that may not be needed |
| D18 | Budgets (28.10), starting values | Zero lag frames in the worst-case recordings; at least 1,500 cycles spare on the worst frame; generic PPU entries at most 40 units while a column scrolls; worst NMI at most 6,600; at least 16 bytes of RAM and 2 of zero page free; no bank above 98 percent full | The measured slice worst is 28,441 of 29,780 cycles; 28.10 replaces these with measured figures |
## Requirements text (new; numbers continue after R55)
### Requirement 56: Mana and spells
**User Story:** As a game designer, I want spells that spend a shared mana pool, so that a game can have a free basic attack and limited stronger ones.
1. THE Game_Config SHALL accept an optional `mana` entry in `game.yaml` with `max` (1 to 255), `start` (0 to `max`, default `max`) and `regen_frames` (0 to 255, default 0, meaning none); WHILE no `mana` entry exists, THE Build_Tool SHALL build no mana code.
2. THE Engine SHALL keep one mana value that is stored as one Item_Ammo entry with its maximum, SHALL restore both at CONTINUE with the other Item_Ammo values, and SHALL never write mana outside the range 0 to the maximum.
3. THE Game_Config SHALL accept on a Special_Item row `ammo_pool: mana` and `ammo_cost` (1 to 255); WHEN that Special_Item fires, THE Engine SHALL reduce the mana by `ammo_cost`; the Main_Weapon SHALL spend none.
4. WHEN a spell is fired with a mana value below its `ammo_cost`, THE Engine SHALL fire no projectile, SHALL give the Ammo_Warning, and SHALL equip the Main_Weapon (as R23.13).
5. WHERE `regen_frames` is above 0, THE Engine SHALL add 1 mana every `regen_frames` frames WHILE the mana is below its maximum and the Player is in gameplay (not in a Room_Transition, a Message_Screen, a pause or a menu).
6. THE Engine SHALL raise the mana maximum with a raise-maximum Item (R39.9) and SHALL refill mana with an Item effect `mana` (an amount, capped at the maximum).
7. THE HUD SHALL draw the mana as a bar of the HUD element `mana_bar` (position, width, segment size, Tile), redrawn only when the value changes, in the same HUD row budget as the Health bar.
8. FOR ALL sequences of fires, pickups and refills, THE mana value SHALL stay between 0 and its maximum (invariant property).
### Requirement 57: Levitate
**User Story:** As a game designer, I want a hover ability with a time limit, so that a player can cross gaps and still feel gravity.
1. THE Game_Config SHALL accept an Ability effect `levitate` with `frames` (1 to 255); an Ability of that effect SHALL be held in the Ability_Mask like any other.
2. WHILE the Player is airborne, holds the Ability, has spent every extra jump (R18.1) and presses jump (a new press) and holds it, THE Engine SHALL start the hover.
3. WHILE the hover runs, THE Engine SHALL hold the vertical speed at 0, SHALL apply the normal horizontal control, and SHALL count down `frames`.
4. WHEN the jump button is released, or the count reaches 0, or the Player lands, is hit or enters a Room_Transition, THE Engine SHALL end the hover and resume gravity; THE hover SHALL start at most once per airtime.
5. THE hover SHALL spend no mana.
6. WHILE no Ability has the effect `levitate`, THE Build_Tool SHALL build no hover code, and the Physics_Report SHALL print the hover duration WHEN one exists.
7. FOR ALL input sequences, THE hover SHALL last no more than `frames` frames in one airtime (invariant property).
### Requirement 58: Lights and unlit rooms
**User Story:** As a game designer, I want spells that light the area around them, so that dark and interior rooms can be explored.
1. THE Game_Config SHALL accept the Environment kind `unlit` in `areas.yaml` or a Room's map property, and `lights` in `game.yaml` with `max` (1 to 3, default 3), `max_bytes_per_frame` (1 to 5, default 1) and `player_radius` (0 to 2, default 0).
2. WHILE a Room is unlit, THE Engine SHALL draw every cell with the dim palette (background palette 2) except the cells inside a light, which SHALL use the palette of the map; THE Build_Tool SHALL emit a Config_Error naming the Room WHEN the map of an unlit Room uses palette 2 or 3.
3. THE Game_Config SHALL accept on a weapon `light_radius` (0 to 2), lit while its projectile is alive, and a utility Special_Item with `light_frames` (1 to 255) that turns the Player's light on for that time.
4. THE Engine SHALL recompute the attribute bytes of a light from the Metatile_Map and the light list, SHALL queue at most `max_bytes_per_frame` bytes each frame through the generic PPU buffer, and SHALL leave the Streaming entry untouched; a light that moves further than the budget allows SHALL catch up on the following frames.
5. WHEN a Room is loaded, a Transition_Scroll slides, or the Camera streams a column or a row, THE attribute bytes written SHALL agree with the light list, so that no cell is lit that is outside every light.
6. WHEN a light ends, leaves the Room or the Room unloads, THE Engine SHALL restore the dim palette to its cells.
7. WHILE no Room is unlit and no light is configured, THE Build_Tool SHALL build no light code and every other ROM SHALL keep its bytes.
8. THE frame with the most lights, projectiles and Enemies the content allows SHALL show no lag frame in the Emulator_Test_Harness.
### Requirement 59: Study rooms and teleport
**User Story:** As a player, I want to save at a study and teleport to the studies I have visited, so that I can travel a large world.
1. THE Game_Config SHALL accept a placement `desk` in a Room and a list `studies` in `game.yaml` of at most 16 Rooms with a name each; THE Build_Tool SHALL emit a Config_Error naming the Room WHEN a study Room has no desk or a desk is not in a listed study, and WHEN `saves` is false while a desk exists.
2. WHEN the Player stands at a desk and presses Up, THE Engine SHALL open a menu with SAVE and TELEPORT; THE Player and the Enemies SHALL wait while it shows.
3. WHEN SAVE is chosen, THE Engine SHALL set the Saved flag of that study, refill Health and mana, set the Respawn_Location to the desk, and write a Save_Record (R52.5).
4. THE menu SHALL list under TELEPORT the studies whose Saved flag is set, in the order of `studies`; WHEN one is chosen, THE Engine SHALL move the Player to that study's desk by a Fade_Transition, with no Area_Intro.
5. THE desk SHALL be the only place that writes a Save_Record in a game that sets `saves` through desks alone (a game may still set the other Save_Points of R52.12).
6. FOR ALL sequences of desk uses, a study SHALL appear in the TELEPORT list exactly when its Saved flag is set, and the flags SHALL equal their values after a Save_Record is written and read (round trip, as R52.9).
## Design text (new; goes into design/05 and design/03, written when approved)
- **Mana.** One more Item_Ammo entry (the pool), spent by the fire routine in `weapon.s` through `ammo_pool` and `ammo_cost`; the HUD `mana_bar` is drawn like the Health bar from a dirty flag. The regen counter is one byte. Content symbol `MANA` from `game.yaml` `mana` (design 1.3).
- **Levitate.** A branch in the Physics_Step on the second airborne press (the same place as the extra jump, `physics.s` around the `@extra` path), a one-byte timer and a state bit; no change to the 33-byte Player physics row beyond that byte. Content symbol `LEVITATE` from an Ability of that effect.
- **Lights.** A list of up to 3 entries (cell column, cell row, radius, previous cell) built each frame from the Player and the live projectiles; when an entry crosses a cell boundary the attribute bytes of the cells that enter or leave are rebuilt through `attr_calc` and the override list (the path of `gate_patch`) and queued in the generic buffer at most `max_bytes_per_frame` at a time; the Streaming builders read the light list so a column or row that scrolls in is built lit or dim. An unlit Room builds every attribute byte dim except the lit cells. Content symbol `LIGHTS` from the Environment kind `unlit` or any `light_radius`.
- **Studies.** The desk is a trigger cell with a menu. The studies' Saved flags live in the Flag_Bitfield; the order and the names come from `game.yaml`. Teleport is a Direct_Load through the Fade_Transition path. Content symbol `STUDIES` from a `desk` placement.
- **Costs to measure in 28.2, 28.5 and 28.10** (not known yet): cycles per rebuilt attribute byte, the worst frame with three lights, the new RAM, and the bank each new routine lands in (bank 7 has 4,274 bytes free, bank 6 1,217; banks 2 and 8 and the fixed `$E000` half are full).
## Edits to tasks.md if approved
| Task | Now | Proposed |
|---|---|---|
| 28.3 | Only if 28.1 and 28.2 show the free bytes are not enough | Only if the free RAM after 28.8 is under 16 bytes (D17) |
| 28.4 | Dark rooms driven by a spell or a light, reusing the `dark` kind | The `unlit` Environment kind (D10, R58.1, R58.2); the existing `dark` kind is unchanged |
| 28.5 | At most the cap of 28.2 per frame | `max_bytes_per_frame` (D11, R58.4); lights from the Player, projectiles and a light spell (D9) |
| 28.6 | Shared mana pool | R56; the pool is an Item_Ammo entry (D1) and the refill and the raised maximum are Items |
| 28.7 | Spell select with HUD icons ... the selection is saved | The select and the icons already exist; this task is the test that 8 spells cycle in order with arcane blast first, the `weapon_icons` rows, and that CONTINUE equips arcane blast (D4); the Verify line no longer says the selection survives a save |
| 28.8 | Levitate | R57; takes the second press after the extra jumps (D7) |
| 28.9 | Study rooms: ... one copy in a common bank | R59; no shared layout (D12); the desk, the studies list and the Saved flags (D13) |
## Effect on ROMs and tests
Every feature is off unless the config uses it (content symbols `MANA`, `LEVITATE`, `LIGHTS`, `STUDIES`). Every existing ROM keeps its bytes. A game that sets none of them builds as today. The new tests belong to tasks 28.2 to 28.10; none runs here.
## For the user
- Approve the decisions D1 to D18 and the requirements text, or name what to change.
- When approved, I apply R56 to R59 to `requirements/` (a new file for them, or the end of `08`, as you prefer), the design text to `design/05` and `design/03`, the tasks.md edits above, and `requirements.md`'s table, in the same way as the last proposal. I would then write the task guide, the engineering note and the plan of 28.1 in the format of task 10.4.
