# Abilities, Items, and Flags

Part of the NES Adventure Engine requirements. Terms are defined in [00-introduction-and-glossary.md](00-introduction-and-glossary.md).

### Requirement 39: Ability and Progression System

**User Story:** As a game designer, I want to define Abilities and the gates they open in data, so that I can design progression for my own game.

#### Acceptance Criteria

1. THE Game_Config SHALL define each Ability with a unique name, an Ability_ID, an Ability_Effect_Archetype, the Archetype's parameters, and an acquisition message string.
2. THE Engine SHALL track the Abilities the Player holds in an Ability_Mask stored in RAM.
3. THE Game_Config SHALL define each Ability_Gate with the Ability_ID the gate requires and a guards list (Doorway identifiers, Door identifiers and Placed_Item identifiers of the same Room) that names what the gate blocks. The required Ability_ID MAY be the Ability_ID of a key item; every Ability_Gate that names it opens when the bit is set and stays open.
4. WHEN the Player collects an Ability Item, THE Engine SHALL set the corresponding Ability_ID bit in the Ability_Mask, SHALL set the Item's Collected_Flag in RAM on the same frame WHERE the Item is a Placed_Item or a Boss reward, and SHALL display the Ability's configured acquisition message in a full-screen display.
5. WHILE the Ability_Mask lacks the Ability_ID required by an Ability_Gate, THE Engine SHALL render the gate as impassable and treat the gate as solid in the Collision_System.
6. WHILE the Ability_Mask contains the Ability_ID required by an Ability_Gate, THE Engine SHALL render the gate as passable and allow the Player to traverse the gate.
7. IF the Starting_State Room and every Room reachable from the Starting_State Room with the Starting_State Abilities contain an Ability_Gate, THEN THE Build_Tool SHALL verify that at least one Item in that reachable region grants an Ability that opens a gate (progression-soundness check).
8. THE Engine SHALL support a game in which no Ability is required to reach the first Room of the Starting_State.
9. (Removed: swimming and water were dropped from the project.)
10. (Removed: swimming and water were dropped from the project.)
11. IF an Enemy with an Armor_Level above 0 is placed in the Starting_State Room or in a Room reachable from it with the Starting_State Abilities, and no available Weapon has an Armor_Piercing_Level at or above that Armor_Level, THEN THE Build_Tool SHALL emit a warning naming the Enemy, the Room, the Armor_Level, and the highest available Armor_Piercing_Level (armor progression check); the available Weapons are the Main_Weapon, every Temporary_Weapon that an Item reachable in the fixpoint of criterion 13 can give, and every Special_Item whose Ability is reachable.
12. IF an Ability_Gate guards no Doorway, no Door and no Placed_Item, or names a Doorway, Door or Placed_Item that the Room does not define, THEN THE Build_Tool SHALL emit a Config_Error naming the Tiled_Map file and the Ability_Gate field.
13. THE Build_Tool SHALL compute the reachable Rooms and the collectable Items as a fixpoint over the held Abilities: starting from the Starting_State Room and Abilities, a Doorway, Door or Placed_Item is reachable when no locked Ability_Gate and no Grapple_Point whose lasso upgrade (the Item effect `upgrade_main_weapon`) is not collected guards it, a Boss reward is reachable when its Room is reachable, and each Item that grants an Ability adds that Ability, until no further Room or Item becomes reachable.
14. THE Tiled_Map SHALL place a Grapple_Point with a position, the Collected_Flag of the lasso upgrade Item that uses it, and an optional guards list (Doorway and Placed_Item identifiers of the Room), and no landing position: THE Build_Tool SHALL compute the landing position as the standing Player_Hitbox centered horizontally on the Grapple_Point with its bottom on the Grapple_Point (engine fix list item 7); THE Build_Tool SHALL treat the Grapple_Point as an Ability_Gate for the reachability analysis (criterion 13), and SHALL emit a Config_Error naming the Tiled_Map file and the Grapple_Point WHEN the Grapple_Point is not on the edge of a ledge (the top corner of the end Metatile of a solid or platform run: x and y multiples of 16, and of the two Metatiles under the point exactly one solid or platform), the Grapple_Point has a landing property, the landing position puts the standing Player_Hitbox on a solid Metatile or outside the Room, or a guards entry names no Doorway or Placed_Item of the Room.
15. THE Game_Config MAY define an Ability with the Ability_Effect_Archetype `key` (no parameters), the permanent coloured key item (for example red key, canteen, lantern). THE Engine SHALL set its Ability_ID bit when the Player collects its Item (criterion 4, with the full-screen acquisition message), SHALL NOT consume it, and the bit SHALL be kept by a death, a Checkpoint respawn, a Continue and a save. THE HUD SHALL draw its icon as an Ability icon (Requirement 45, criterion 22).

---

### Requirement 40: Health and Ammo Resources

**User Story:** As a game designer, I want resource values and their Item effects defined in config, so that each game can balance its own economy.

#### Acceptance Criteria

1. THE Game_Config Starting_State SHALL define the Player's initial maximum Health and starting lives (Requirement 51, criterion 7).
2. IF the Player's Health reaches zero, THEN THE Engine SHALL apply Requirement 51, criteria 10 and 11.
3. WHEN the Player collects a restore-Health Item, THE Engine SHALL restore the Item's configured amount of Health, capping the Player's Health at the current maximum Health.
4. WHEN the Player collects an add-temporary-weapon Item, THE Engine SHALL apply Requirement 23, criterion 28, and WHEN the Player collects an add-item-ammo Item, THE Engine SHALL add the Item's amount to the named Special_Item's Item_Ammo, capped at that Special_Item's maximum.
5. WHEN the Player collects a raise-maximum-Health Item, THE Engine SHALL permanently increase the Player's maximum Health by the Item's configured amount.
6. Removed in this version: there is no raise-maximum-Ammo Item; the maxima of Temporary_Weapons and Item_Ammo are set in the weapons file.
7. (Removed: swimming and water were dropped from the project.)
8. THE Engine SHALL apply the use limits and the Ammo_Warning as specified in Requirement 23, criteria 13 to 15 and 27 to 33.
9. THE Engine SHALL hold Health, maximum Health, the remaining uses of a Temporary_Weapon, and Item_Ammo as unsigned 8-bit values, and THE Build_Tool SHALL emit a Config_Error naming the Game_Config file and the field WHEN a Starting_State value, an Item amount, or the sum of a maximum and its raise Items exceeds 255.

---

### Requirement 41: Items and Item Classification

**User Story:** As a game designer, I want Items defined with an effect and a persistence class, so that important Items never expire and minor pickups free their Sprites.

#### Acceptance Criteria

1. THE Game_Config SHALL define each Item with a unique name, an effect type (restore Health, add temporary weapon, add item ammo, raise maximum Health, grant Ability, extra life, or upgrade Main_Weapon), an effect amount (for add temporary weapon, a number of uses or seconds) or Ability_ID, the name of a Temporary_Weapon or Special_Item for the effects add temporary weapon and add item ammo, and the optional field requires Ability (Requirement 42, criterion 21).
2. THE Engine SHALL treat each Item as a Protected_Item WHEN the Item's effect type is grant Ability, upgrade Main_Weapon or raise maximum Health, WHEN the Item is a Placed_Item, or WHEN the Item is the reward of a Boss.
3. THE Engine SHALL treat each Drop whose Item has the effect type restore Health, add temporary weapon, add item ammo, or extra life as an Evictable_Drop.
4. THE Engine SHALL keep each Protected_Item on screen until the Player collects the Protected_Item, without expiry and without Drop_Eviction. A Protected_Item that is a Placed_Item or a Boss reward follows the persistence rules of Requirement 43; a Protected_Item that is an Enemy Drop of effect type grant Ability or raise maximum Health is removed when the Room unloads, as specified in Requirement 42, criterion 9.
5. IF the Sprite count of an Item definition exceeds the drops and Items category value of the Sprite_Budget, THEN THE Build_Tool SHALL emit a Config_Error naming the Item, its sprite reference, and the drops and Items Sprite_Budget field.
6. (Removed: saves were dropped from the project.)
7. THE Engine SHALL treat an Item as collected by the Player on the first frame on which the hitbox of the Item's Sprite_Definition (Requirement 3, criterion 15) overlaps the Player_Hitbox, and every rule of Requirements 39 to 43 that says the Player collects an Item SHALL mean this overlap.

---

### Requirement 42: Enemy Drops, Drop Lifetime, and Drop_Eviction

**User Story:** As a game designer, I want Enemy drops that expire and make room for important Items, so that respawn farming works and the drops and Items Sprite budget is never exceeded.

#### Acceptance Criteria

1. WHEN an Enemy of any Enemy_Archetype is defeated, including a respawned Enemy, THE Engine SHALL roll the Enemy's configured drop probability, drawing the roll from Enemy_Random as specified in Requirement 27, criterion 10, and, WHEN the roll succeeds, SHALL create the Item named in the Enemy's drop settings as a Drop at the Enemy's position, subject to the Sprite availability rules of criteria 11 to 15.
2. IF a Game_Config drop probability lies outside 0 to 100 percent, THEN THE Build_Tool SHALL emit a Config_Error naming the Enemy and the field.
3. WHEN an Evictable_Drop has existed for the number of frames defined by the Drop_Lifetime, THE Engine SHALL remove the Evictable_Drop and free its Sprites in the drops and Items category of the Sprite_Budget.
4. WHILE the remaining lifetime of an Evictable_Drop is no greater than the Drop_Blink_Period, THE Engine SHALL omit the Sprites of the Evictable_Drop from the OAM_Shadow_Buffer on alternating frames.
5. WHEN the Player collects an Evictable_Drop, THE Engine SHALL apply the Item's effect and free the Evictable_Drop's Sprites, independent of the remaining lifetime.
6. THE Game_Config physics file SHALL define the Drop_Lifetime in frames, with a default of 480 frames, and the Drop_Blink_Period in frames, with a default of 120 frames.
7. IF the Drop_Lifetime or the Drop_Blink_Period is not a positive integer no greater than 65535, THEN THE Build_Tool SHALL emit a Config_Error naming the Game_Config file, the field, and the permitted range.
8. IF the Drop_Blink_Period is greater than the Drop_Lifetime, THEN THE Build_Tool SHALL emit a Config_Error naming the Game_Config file, both fields, and both values.
9. THE Engine SHALL keep each Drop in the Room that created it, and WHEN a Room unloads, THE Engine SHALL remove every Drop of that Room, including a Drop that is a Protected_Item, and SHALL leave every Collected_Flag unchanged.
10. WHEN an Enemy Drop with effect type grant Ability or raise maximum Health is created, THE Engine SHALL create the Drop without a Collected_Flag and SHALL keep the Drop until the Player collects it or the Room unloads.
11. WHEN a new Drop needs Sprites and the drops and Items category of the Sprite_Budget has fewer free OAM entries than the Item's Sprite count, THE Engine SHALL remove the Evictable_Drop with the earliest spawn order, repeating the removal until enough OAM entries are free, and SHALL then create the new Drop.
12. THE Engine SHALL apply Drop_Eviction in every Room_Type.
13. IF the free OAM entries of the drops and Items category plus the OAM entries of all Evictable_Drops are fewer than the Item's Sprite count of a new Drop, THEN THE Engine SHALL remove no Evictable_Drop, SHALL create no new Drop, and SHALL consider the Enemy's drop roll consumed without a re-roll.
14. WHEN a Protected_Item needs Sprites and the drops and Items category has fewer free OAM entries than the Protected_Item's Sprite count, THE Engine SHALL remove Evictable_Drops in order of earliest spawn order until enough OAM entries are free.
15. IF the free OAM entries of the drops and Items category plus the OAM entries of all Evictable_Drops are fewer than the Sprite count of a Protected_Item that needs Sprites, THEN THE Engine SHALL keep the Protected_Item pending and retry on each following frame, so that no Protected_Item is lost.
16. THE Engine SHALL complete Drop_Eviction and Drop expiry within a frame before writing the drops and Items category to the OAM_Shadow_Buffer in that frame.
17. THE Engine SHALL leave the armed state of Enemy_Placements unchanged by Drop_Eviction and Drop expiry, so that respawn farming of Drops remains supported.
18. THE Engine SHALL give Protected_Items priority over Evictable_Drops within the drops and Items category, and SHALL remove a Protected_Item only upon collection by the Player or upon unloading of the Room, where unloading removes the instance of a Placed_Item or Boss reward without setting its Collected_Flag, so that the Item is created again when the Room next loads as specified in Requirement 43.
19. THE Build_Tool SHALL compute, for each Room, the worst-case total Sprite count of Protected_Items within the Camera_View expanded by the Spawn_Margin, and IF the total exceeds the drops and Items category value of the Sprite_Budget, THEN THE Build_Tool SHALL emit a warning naming the Room, the Camera position, and the total.
20. FOR ALL sequences of Drop creations, expiries, collections, and Protected_Item creations, the Sprites in use by the drops and Items category SHALL NOT exceed the drops and Items category value of the Sprite_Budget, and every Protected_Item SHALL remain until collection or Room unload, and every uncollected Placed_Item and Boss reward SHALL exist again after the Room next loads (invariant property).
21. THE Game_Config SHALL accept for an Item the optional field requires Ability (an Ability_ID); WHEN a drop roll succeeds for an Enemy whose Item requires an Ability that the Ability_Mask lacks, THE Engine SHALL draw the roll as usual and SHALL create no Drop.
21. FOR ALL Drop creations that trigger Drop_Eviction, the removed Evictable_Drops SHALL be the Evictable_Drops with the earliest spawn order among all Evictable_Drops (ordering property).
22. FOR ALL Evictable_Drops, the number of frames between creation and removal by expiry SHALL equal the Drop_Lifetime (invariant property).

---

### Requirement 43: Placed_Items, Rewards, and Flag Persistence

**User Story:** As a player, I want collected Items and Boss rewards to stay collected, and uncollected ones to wait for me, so that progress is reliable and nothing important is lost.

#### Acceptance Criteria

1. THE Game_Config SHALL give each Placed_Item exactly one Collected_Flag, identified by a Flag_Index, with the Collected_Flag clear at the start of a new game.
2. WHEN a Room loads, THE Engine SHALL create every Placed_Item of that Room whose Collected_Flag is clear, at the Placed_Item's position defined in the Tiled_Map, and SHALL create no Placed_Item whose Collected_Flag is set.
3. THE Game_Config SHALL define each Boss's reward Item and MAY define a Reward_Position as a screen position within the Boss Room; each Boss reward SHALL have exactly one Collected_Flag identified by a Flag_Index.
4. WHERE a Boss defines no Reward_Position, THE Engine SHALL use as the Reward_Position the defeat position recorded in the Room's Tiled_Map reward marker, and IF the Tiled_Map defines no reward marker, THEN THE Engine SHALL use the Boss's position at defeat.
5. WHEN a Room loads with the Boss's Defeated_Flag set and the reward Item's Collected_Flag clear, THE Engine SHALL create the reward Item at the Reward_Position, so that a reward that the Player left uncollected persists across Room exit, death, and reload.
6. THE Engine SHALL create no Item whose Collected_Flag is set, so that a collected Placed_Item or Boss reward never reappears until a new game begins.
7. WHILE a Boss reward Item exists in the Room, THE Engine SHALL create no second instance of that reward Item, whether through Boss defeat or Room load.
8. WHEN the Player collects a Protected_Item that is a Placed_Item or a Boss reward, THE Engine SHALL set that Protected_Item's Collected_Flag in the RAM Flag_Bitfield on the frame of collection, apply the Item's effect (including an Ability grant) on the same frame, and remove the Protected_Item, with the same rules for a reward that is an Ability Item as for every other reward.
9. WHEN the Player leaves a Room, dies, or reloads a Room, THE Engine SHALL leave each uncollected Placed_Item's Collected_Flag clear, so that the Placed_Item exists again when the Room next loads.
10. WHEN the Room containing an uncollected Placed_Item unloads, THE Engine SHALL remove the Placed_Item's Sprites and instance from the Room and keep its Collected_Flag unchanged.
11. IF a Room loads with an Item whose effect type is grant Ability and the Ability_Mask already contains the Ability_ID, THEN THE Engine SHALL still create the Item when its Collected_Flag is clear and SHALL set the Collected_Flag on collection.
12. IF the Reward_Position of a Boss lies outside the Boss Room bounds or on a solid Metatile, THEN THE Build_Tool SHALL emit a Config_Error naming the Boss, the Room, and the Reward_Position field.
13. FOR ALL Bosses, the number of reward Item instances in the Room SHALL be at most one at every frame (invariant property).
14. FOR ALL Bosses, the reward Item SHALL be collected at most once between two consecutive New Game events (invariant property).
15. FOR ALL Placed_Items, loading the Room N times without collecting the Placed_Item SHALL leave exactly one instance of the Placed_Item in the Room after each load (idempotence property).
16. FOR ALL Placed_Items and Boss rewards whose Collected_Flag is set, loading the Room SHALL create zero instances of that Item (invariant property).

---

### Requirement 44: Checkpoints
**User Story:** As a player, I want to return to the most recent Checkpoint after a death, so that I do not have to replay a long stretch of the game.
#### Acceptance Criteria
1. (Removed: saves were dropped from the project.)
2. (Removed: saves were dropped from the project.)
3. (Removed: saves were dropped from the project.)
4. (Removed: saves were dropped from the project.)
5. (Removed: saves were dropped from the project.)
6. WHEN the Player enters a Room containing a Checkpoint, THE Engine SHALL record that Checkpoint as the active respawn location in RAM.
7. (Removed: saves were dropped from the project.)
8. (Removed: saves were dropped from the project.)
9. (Removed: saves were dropped from the project.)
10. (Removed: saves were dropped from the project.)
11. THE Engine SHALL hold the Flag_Bitfield as a statically allocated RAM array of 32 bytes for Collected_Flags, one bit per Placed_Item and Boss reward, plus 4 bytes for Defeated_Flags, one bit per Boss (36 bytes in total).
12. (Removed: saves were dropped from the project.)
13. (Removed: saves were dropped from the project.)
14. (Removed: saves were dropped from the project.)
15. (Removed: saves were dropped from the project.)
16. (Removed: saves were dropped from the project.)
17. WHEN the Player dies, THE Engine SHALL leave the Flag_Bitfield, the Ability_Mask, and maximum Health in RAM unchanged, and SHALL restore them from the Starting_State only on New Game; a Continue (Requirement 51, criterion 20) also leaves them unchanged; the title CONTINUE (Requirement 52, criterion 6) restores them from the Save_Record.
18. (Removed: saves were dropped from the project.)
19. (Removed: saves were dropped from the project.)
20. (Removed: saves were dropped from the project.)
21. FOR ALL Placed_Items and Boss rewards, WHEN the Player collects the Item and dies, THE Item SHALL stay collected (flag persistence property).
22. (Removed: saves were dropped from the project.)
23. (Removed: saves were dropped from the project.)
24. (Removed: saves were dropped from the project.)
25. (Removed: saves were dropped from the project.)
26. (Removed: saves were dropped from the project.)
27. (Removed: saves were dropped from the project.)
28. (Removed: saves were dropped from the project.)
29. (Removed: saves were dropped from the project.)
30. WHEN the Player enters a Room containing a Checkpoint, THE Engine SHALL use that Checkpoint as the active respawn location until the Player enters a Room containing another Checkpoint.
31. IF a Checkpoint position places the standing Player_Hitbox on a solid Metatile or a Doorway trigger region, THEN THE Build_Tool SHALL emit a Config_Error naming the Tiled_Map file and the Checkpoint.
