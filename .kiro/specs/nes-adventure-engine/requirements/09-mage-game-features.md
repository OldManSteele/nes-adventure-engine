# Mage Game Engine Features
Part of the NES Adventure Engine requirements. Terms are defined in [00-introduction-and-glossary.md](00-introduction-and-glossary.md). Decided with the user in docs/spec-proposals/mage-game-engine-features.md (2026-12).

---

### Requirement 56: Mana and spells

**User Story:** As a game designer, I want spells that spend a shared mana pool, so that a game can have a free basic attack and limited stronger ones.

#### Acceptance Criteria

1. THE Game_Config SHALL accept an optional `mana` entry in the game file with `max` (1 to 255), `start` (0 to `max`, default `max`) and `regen_frames` (0 to 255, default 0, meaning none); WHILE no `mana` entry exists, THE Build_Tool SHALL build no mana code.
2. THE Engine SHALL keep one Mana value that is stored as one Item_Ammo entry with its maximum, SHALL restore both at CONTINUE with the other Item_Ammo values, and SHALL never write the Mana outside the range 0 to its maximum.
3. THE Game_Config SHALL accept on a Special_Item row `pool: mana` and `cost` (1 to 255); THE Build_Tool SHALL emit a Config_Error WHEN `cost` is above the highest Mana a Player can reach; WHEN that Special_Item fires, THE Engine SHALL reduce the Mana by `cost`; the Main_Weapon SHALL spend none.
4. WHEN a spell is fired with a Mana value below its `cost`, THE Engine SHALL fire no projectile, SHALL give the Ammo_Warning, and SHALL equip the Main_Weapon (as Requirement 23, criterion 13).
5. WHERE `regen_frames` is above 0, THE Engine SHALL add 1 Mana every `regen_frames` frames WHILE the Mana is below its maximum and the Player is in gameplay (not in a Room_Transition, a Message_Screen, a pause or a menu).
6. THE Engine SHALL raise the Mana maximum with a raise-maximum Item of the effect `raise_max_mana` (Requirement 39, criterion 9) and SHALL refill Mana with an Item effect `mana` (an amount, capped at the maximum).
7. THE HUD SHALL draw the Mana as a bar of the HUD element `mana_bar` (position, width, segment size, Tile), redrawn only when the value changes, within the same HUD row budget as the Health bar.
8. AFTER CONTINUE, THE Engine SHALL equip the Main_Weapon; THE Save_Record SHALL hold no selected spell.
9. FOR ALL sequences of fires, pickups and refills, THE Mana value SHALL stay between 0 and its maximum (invariant property).

---

### Requirement 57: Levitate

**User Story:** As a game designer, I want a hover ability with a time limit, so that a player can cross gaps and still feel gravity.

#### Acceptance Criteria

1. THE Game_Config SHALL accept an Ability effect `levitate` with `frames` (1 to 255); an Ability of that effect SHALL be held in the Ability_Mask like any other.
2. WHILE the Player is airborne, holds the Ability, has spent every extra jump (Requirement 18, criterion 1), and makes a new jump press that stays held, THE Engine SHALL start the hover.
3. WHILE the hover runs, THE Engine SHALL hold the vertical speed at 0, SHALL apply the normal horizontal control, and SHALL count down `frames`.
4. WHEN the jump button is released, or the count reaches 0, or the Player lands, is hit or enters a Room_Transition, THE Engine SHALL end the hover and resume gravity; THE hover SHALL start at most once per airtime.
5. THE hover SHALL spend no Mana.
6. WHILE no Ability has the effect `levitate`, THE Build_Tool SHALL build no hover code, and the Physics_Report SHALL print the hover duration WHEN one exists.
7. FOR ALL input sequences, THE hover SHALL last no more than `frames` frames in one airtime (invariant property).

---

### Requirement 58: Lights and unlit rooms

**User Story:** As a game designer, I want spells that light the area around them, so that dark and interior rooms can be explored.

#### Acceptance Criteria

1. THE Game_Config SHALL accept the Environment kind `unlit` in the areas file or a Room's map property, and `lights` in the game file with `max` (1 to 3, default 3), `max_bytes_per_frame` (1 to 5, default 1) and `player_radius` (0 to 2, default 0).
2. WHILE a Room is unlit, THE Engine SHALL draw every cell with the Dim_Palette (background palette 2) except the cells inside a Light, which SHALL use the palette of the map; THE Build_Tool SHALL emit a Config_Error naming the Room WHEN the map of an unlit Room uses palette 2 or 3.
3. THE Game_Config SHALL accept on a weapon `light_radius` (0 to 2), lit while its projectile is alive, and a utility Special_Item with `light_frames` (1 to 255) that turns the Player's Light on for that time.
4. THE Engine SHALL recompute the attribute bytes of a Light from the Metatile_Map and the Light list, SHALL queue at most `max_bytes_per_frame` bytes each frame through the generic PPU buffer, and SHALL leave the Streaming entry untouched; a Light that moves further than the budget allows SHALL catch up on the following frames.
5. WHEN a Room is loaded, a Transition_Scroll slides, or the Camera streams a column or a row, THE attribute bytes written SHALL agree with the Light list, so that no cell is lit that is outside every Light.
6. WHEN a Light ends, leaves the Room or the Room unloads, THE Engine SHALL restore the Dim_Palette to its cells.
7. WHILE no Room is unlit and no Light is configured, THE Build_Tool SHALL build no light code and every other ROM SHALL keep its bytes.
8. THE frame with the most Lights, projectiles and Enemies that the content allows SHALL show no lag frame in the Emulator_Test_Harness.

---

### Requirement 59: Study rooms and teleport

**User Story:** As a player, I want to save at a study and teleport to the studies I have visited, so that I can travel a large world.

#### Acceptance Criteria

1. THE Game_Config SHALL accept a placement `desk` in a Room and a list `studies` in the game file of at most 16 Rooms with a name each; THE Build_Tool SHALL emit a Config_Error naming the Room WHEN a study Room has no desk or a desk is not in a listed study, and WHEN `saves` is false while a desk exists.
2. WHEN the Player stands at a Desk and presses Up, THE Engine SHALL open the Teleport_Menu with SAVE and TELEPORT; THE Player and the Enemies SHALL wait while it shows.
3. WHEN SAVE is chosen, THE Engine SHALL set the Saved flag of that Study, refill Health and Mana, set the Respawn_Location to the Desk, and write a Save_Record (Requirement 52, criterion 5).
4. THE Teleport_Menu SHALL list under TELEPORT the Studies whose Saved flag is set, in the order of `studies`; WHEN one is chosen, THE Engine SHALL move the Player to that Study's Desk by a Fade_Transition, with no Area_Intro.
5. A Desk SHALL be the only place that writes a Save_Record in a game that sets its Save_Points through Desks alone (a game may still set the other Save_Points of Requirement 52, criterion 12).
6. FOR ALL sequences of Desk uses, a Study SHALL appear in the TELEPORT list exactly when its Saved flag is set, and the Saved flags SHALL equal their values after a Save_Record is written and read (round trip, as Requirement 52, criterion 9).
