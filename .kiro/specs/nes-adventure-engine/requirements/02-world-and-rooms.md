# World Map, Rooms, and Room Transitions

Part of the NES Adventure Engine requirements. Terms are defined in [00-introduction-and-glossary.md](00-introduction-and-glossary.md).

### Requirement 10: World Map and Room Structure

**User Story:** As a player, I want to explore a large, interconnected world, so that I feel a sense of discovery and adventure similar to classic Metroid games.

#### Acceptance Criteria

1. THE Engine SHALL load the Areas, Rooms, doorways, and Room connections of the World_Map from Game_Config and Tiled_Maps.
2. THE Engine SHALL assign each Area its own tileset and color palette from Game_Config.
3. WHEN the Player moves into a Doorway trigger region in the Doorway's Transition_Direction, THE Engine SHALL move the Player to the adjacent Room as specified in Requirements 11 to 14, without returning the Player to a title screen or menu.
4. WHEN the Player enters a Room for the first time, THE Minimap SHALL permanently mark that Room as explored.
5. WHEN two Areas are connected, THE Engine SHALL load the adjacent Area's tile data without corrupting currently displayed graphics.
6. THE Game_Config SHALL assign every Room exactly one Room_Type of Non_Scrolling, Horizontal_Scrolling, or Vertical_Scrolling, recorded in the Room_Header.
7. THE Engine SHALL fix each Room's Scroll_Axis according to its Room_Type: none for Non_Scrolling, horizontal for Horizontal_Scrolling, and vertical for Vertical_Scrolling.
8. THE Engine SHALL keep a Room's Room_Type unchanged for the entire time the Room is loaded.
9. THE Engine SHALL define each Non_Scrolling Room as a single Playfield screen of 32×26 Tiles measuring 16×13 Metatiles (256×208 pixels).
10. THE Engine SHALL define each Horizontal_Scrolling Room as 13 Metatiles tall and between 32 and 256 Metatiles wide.
11. THE Engine SHALL define each Vertical_Scrolling Room as 16 Metatiles wide and between 26 and 240 Metatiles tall.
12. WHILE a Non_Scrolling Room is active, THE Camera SHALL hold a fixed position showing the entire Room.
13. WHILE a Horizontal_Scrolling Room is active, THE Camera SHALL change only its horizontal position and keep the Player within the central third of the screen width.
14. WHILE a Vertical_Scrolling Room is active, THE Camera SHALL change only its vertical position and keep the Player within the central third of the Playfield height, measured against the 208-scanline Playfield (the visible area below the HUD_Band) and not against the full 240-scanline screen.
15. WHILE the Camera is at the left or top bound of a scrolling Room, THE Camera SHALL hold position at 0 on the Scroll_Axis even if the Player moves toward that bound.
16. WHILE the Camera is at the right or bottom bound of a scrolling Room, THE Camera SHALL hold position at the Room's extent minus one screen on the Scroll_Axis even if the Player moves toward that bound.
17. WHEN the Player reaches a Room bound where the Camera is clamped, THE Player SHALL continue moving until reaching the Room edge or a doorway.
18. WHILE a Horizontal_Scrolling Room is active, THE Engine SHALL use vertical-mirroring nametable arrangement through the MMC3 mirroring register; WHILE a Vertical_Scrolling Room is active, THE Engine SHALL use horizontal-mirroring nametable arrangement through the MMC3 mirroring register.
19. WHILE a scrolling Room is active, WHEN the Camera crosses a 16-pixel boundary on the Scroll_Axis, THE Engine SHALL stream the newly visible Metatile column or row, with its Attribute_Table bytes, into the PPU nametable during the same vertical blank period.
20. THE Engine SHALL store every Room's Metatile_Map in cartridge ROM and read scrolling Room data directly from ROM during Streaming.
21. THE Engine SHALL support Game_Projects that contain dead-end Rooms holding Items.
22. THE Build_Tool SHALL emit a warning naming the Room and the placement WHEN an Item, a Save_Point, a Checkpoint, an Ability_Gate, a Grapple_Point, or an Entry_Position lies inside the Action_Safe_Margin of a Non_Scrolling Room, or inside the bottom 16 pixels of a Horizontal_Scrolling Room; THE Engine documentation SHALL tell designers to keep every walkable surface at or above the top of the bottom Metatile row and to keep essential objects out of the outer 8 pixels at the left and right.
23. THE Build_Tool SHALL emit a warning naming the Room and the Metatile position WHEN a Metatile that the Player can enter (a Metatile that is not solid) lies in the outermost Metatile column at the left end or the right end of a Room, or in the bottom Metatile row of the bottom end of a Room, outside every Doorway trigger region; THE Engine documentation SHALL tell designers to close these Metatiles with solid wall or decoration, so that the Player never stands in the Action_Safe_Margin of a television, which is 8 pixels at the sides and 16 pixels at the bottom (a floor is the bottom Metatile row, and the Player stands on top of it).
24. IF a hazard Metatile in a Metatile_Map has no solid Metatile directly below it (a Platform_Metatile, a ladder, water, an empty Metatile, another hazard Metatile, or the bottom edge of the Room does not count), THEN THE Build_Tool SHALL emit a Config_Error naming the Room, the column and the row of the hazard Metatile, and the Collision_Type found below it (or the bottom edge of the Room); a hazard Metatile does not block movement, so the Player can walk through it, and a hazard Metatile needs a solid Metatile below it so that the Player stands on it and cannot fall through it.
25. IF a Doorway in the Transition_Scroll mode leaves a Horizontal_Scrolling Room of odd width to the right, or enters a Horizontal_Scrolling Room of odd width from its right end (a Doorway whose Transition_Direction is left and whose destination is that Room), THEN THE Build_Tool SHALL emit a Config_Error naming the Room, the Doorway, the width found and the rule, in the form `Room <room>: Doorway <doorway>: a Transition_Scroll <to the right from|into Room <destination> from the right end of> a Horizontal_Scrolling Room of odd width <width> is not allowed (the Room after it would share colour-attribute bytes with it); make the width even or use a Fade_Transition`, because an Attribute_Table byte covers two Metatile columns, so the Room after an odd width would start at an odd column of the nametable ring, its first column would share an Attribute_Table byte with the last column of the outgoing Room, and every later column would be paired wrongly; the check applies to a Non_Scrolling or a Horizontal_Scrolling neighbour alike, and a Fade_Transition Doorway and the left end of an odd-width Room are not affected.

---

### Requirement 11: Doorways and Room Connections

**User Story:** As a game designer, I want to define doorways in my maps and connect them in config, so that Rooms link into a World_Map and each connection uses the correct transition mode.

#### Acceptance Criteria

1. THE Game_Project SHALL define each Doorway in its Tiled_Map with an identifier, a rectangular trigger region on one Room edge, a Transition_Direction, and an Entry_Position, which is the position in the destination Room at which the Player stands when a Room_Transition through this Doorway completes (the Entry_Position of the Doorway names a place in the destination Room, not in the Room that holds the Doorway).
2. THE Game_Config Room connections file SHALL name, for each Doorway, the destination Room, the destination Doorway identifier, and an optional one-way flag.
3. THE Content_Pipeline SHALL convert each Doorway into a ROM_Data_Table entry holding the trigger region, Transition_Direction, destination Room index, destination Doorway index, Entry_Position, and transition mode (Transition_Scroll or Fade_Transition).
4. WHEN the Player overlaps a Doorway trigger region and moves in the Doorway's Transition_Direction, THE Engine SHALL begin a Room_Transition to the destination Room named in Game_Config. The Player moves in the Transition_Direction when the Player's velocity has a component in that direction; for a left or right Doorway, a held d-pad button in that direction also counts, because the Physics_Step zeroes the sideways speed when the Player is clamped at the Room edge; an up or down Doorway uses the velocity only.
5. WHILE a Room_Transition is in progress, THE Engine SHALL ignore every Doorway trigger region.
6. IF the outgoing Room is a Horizontal_Scrolling Room or a Vertical_Scrolling Room and the Transition_Axis differs from that Room's Scroll_Axis, THEN THE Build_Tool SHALL emit a Config_Error naming the Tiled_Map file, the Doorway, the Scroll_Axis, and the Transition_Axis, and stating that a Horizontal_Scrolling Room and a Vertical_Scrolling Room connect only through a Non_Scrolling Room.
7. IF the destination Room is a Horizontal_Scrolling Room or a Vertical_Scrolling Room and the Transition_Axis differs from that Room's Scroll_Axis, THEN THE Build_Tool SHALL emit the Config_Error of criterion 6 for the destination Room, so that a Horizontal_Scrolling Room has only left and right Doorways, a Vertical_Scrolling Room has only up and down Doorways, and a Non_Scrolling Room may have Doorways on every edge.
8. IF the outgoing Room's Area and the destination Room's Area are different Areas, THEN THE Build_Tool SHALL assign the Doorway the Fade_Transition mode, which includes the Area_Intro of Requirement 13.
9. WHEN the Build_Tool assigns no Fade_Transition condition to a Doorway, THE Build_Tool SHALL assign the Doorway the Transition_Scroll mode.
10. WHILE a Boss Room's or Miniboss Room's exits are sealed, THE Engine SHALL begin no Room_Transition through any Doorway of that Room.
11. WHILE an Ability_Gate that guards a Doorway is locked, THE Engine SHALL begin no Room_Transition through that Doorway.
12. IF a Doorway has no one-way flag and the destination Room has no Doorway that names the source Room and the source Doorway with the opposite Transition_Direction, THEN THE Build_Tool SHALL emit a Config_Error naming the Room connections file and the reciprocal Doorway field.
13. IF a Doorway has a Transition_Direction that is not left, right, up, or down, THEN THE Build_Tool SHALL emit a Config_Error naming the Tiled_Map file and the direction field.
14. IF a Doorway's trigger region does not lie on the Room edge that matches the Doorway's Transition_Direction, THEN THE Build_Tool SHALL emit a Config_Error naming the Tiled_Map file and the Doorway field.
15. IF a Doorway's Entry_Position lies outside the destination Room bounds, THEN THE Build_Tool SHALL emit a Config_Error naming the Tiled_Map file and the Entry_Position field.
16. IF a standing Player_Hitbox placed at a Doorway's Entry_Position overlaps a solid Metatile or a Doorway trigger region of the destination Room, THEN THE Build_Tool SHALL emit a Config_Error naming the Tiled_Map file and the Entry_Position field.
17. IF the Entry_Position of a Doorway in a Transition_Scroll mode lies outside the destination Room's screen that adjoins the destination Doorway, THEN THE Build_Tool SHALL emit a Config_Error naming the Tiled_Map file and the Entry_Position field.
18. IF a Doorway connected to a reciprocal Doorway has an Entry_Position outside the perpendicular span of the reciprocal Doorway's trigger region, THEN THE Build_Tool SHALL emit a Config_Error naming the Tiled_Map file and the Entry_Position field.
19. IF two reciprocal Doorways do not cover exactly the same span along the Scroll_Axis of the transition (for a left or right pair, the same y and the same height; for an up or down pair, the same x and the same width), THEN THE Build_Tool SHALL emit a Config_Error naming both Tiled_Map files, both Doorways and both spans. IF any cell of the destination Room across the whole span, at the Entry_Position column (left or right pair) or row (up or down pair), is a solid Metatile, THEN THE Build_Tool SHALL emit a Config_Error naming the Tiled_Map file, the Doorway and the cell, so that every position at which the Player can leave is free on arrival.
20. WHEN a build succeeds, THE Build_Tool SHALL list in the Limit_Report each Doorway that uses the Fade_Transition mode, naming the source Room, the destination Room, the Doorway identifier, and the condition that required the Fade_Transition.
21. THE Game_Project SHALL draw each Doorway trigger region exactly 8 pixels deep, flush with the Room edge that matches the Doorway's Transition_Direction; IF a Doorway trigger region is any other depth than 8 pixels or is not flush with that Room edge, THEN THE Build_Tool SHALL emit a warning naming the Tiled_Map file, the Doorway, and the depth found; THE Engine documentation SHALL tell designers that a Room_Transition begins when the Player_Hitbox first overlaps this region, so that the Player is at most 8 pixels from the Room edge when the transition begins.
22. THE Game_Project SHALL define each Door in its Tiled_Map as an object of class Door with an identifier, a trigger region whose width and height are each 16, 32, 48 or 64 pixels and whose position is aligned to the Metatile grid (a Door for a 16 by 32 Player is 16 wide and 32 tall), and an Entry_Position, which is the position in the destination Room at which the Player stands when the Fade_Transition through this Door completes; THE Game_Config Room connections file SHALL name, for each Door, the destination Room, the destination Door identifier, and an optional one-way flag; THE destination Room MAY be of any Room_Type and MAY lie in another Area.
23. WHEN the up button is newly pressed while the Player is in the grounded state (standing, not crawling, not climbing, not swimming), the horizontal center of the Player_Hitbox lies inside the Door's trigger region and the Player_Hitbox overlaps the region vertically, and the Door is not locked, THE Engine SHALL begin a Fade_Transition to the destination Room on that frame and SHALL fire no attack on that frame.
24. WHILE a Room_Transition is in progress, or a Boss Room's or Miniboss Room's exits are sealed, or the Player_State is frozen, THE Engine SHALL begin no Room_Transition through any Door.
25. WHILE an Ability_Gate that guards a Door is locked, THE Engine SHALL begin no Room_Transition through that Door, and WHEN the up button is newly pressed in front of the locked Door THE Engine SHALL play the blocked sound effect of the audio file and SHALL display the locked-Door message string of the text file (the key `locked_door`, which an Ability_Gate MAY override with its own message key) in the HUD message line of Requirement 45, criterion 27, with no interruption of gameplay.
26. WHEN a Fade_Transition through a Door completes, THE Engine SHALL place the Player standing at the Entry_Position, with zero velocity, in the destination Room; the Entry_Position of a reciprocal Door lies on the destination Door's trigger region.
27. IF a Door has no one-way flag and the destination Room has no Door that names the source Room and the source Door, THEN THE Build_Tool SHALL emit a Config_Error naming the Room connections file and the reciprocal Door field.
28. IF a Door's trigger region lies outside the Room bounds, is not aligned to the Metatile grid, has a width or height other than 16, 32, 48 or 64 pixels, overlaps a solid Metatile or a ladder Metatile, or overlaps a Doorway trigger region or another Door, THEN THE Build_Tool SHALL emit a Config_Error naming the Tiled_Map file and the Door.
29. IF the standing Player_Hitbox placed at a Door's Entry_Position overlaps a solid Metatile, THEN THE Build_Tool SHALL emit a Config_Error naming the Tiled_Map file and the Entry_Position field.
30. THE Build_Tool SHALL emit a warning naming the Room and the Door WHEN a Door lies inside the Action_Safe_Margin of Requirement 10, criterion 22, and SHALL require every Door identifier to be unique within its Room together with the Doorway identifiers of that Room.
31. THE Engine documentation SHALL tell designers that a Door uses the Fade_Transition, that the Player opens it with up while standing at the Door, that a Door must not be placed on a ladder, and that a house interior or a "background" Room is an ordinary Room of any Room_Type.
32. IF the span of a Doorway's trigger region along the axis across its Transition_Direction is shorter than the Player_Hitbox along that axis (a left or right Doorway shorter than the Player_Hitbox height, an up or down Doorway narrower than the Player_Hitbox width), THEN THE Build_Tool SHALL emit a Config_Error naming the Room, the Doorway, the span found and the Player_Hitbox size, because the Player could not overlap the whole region.

---

### Requirement 12: Transition_Scroll

**User Story:** As a player, I want to walk through a doorway and see the screen scroll smoothly into the next Room while my character is carried along, so that exploring the world feels continuous, as in classic Metroid games.

#### Acceptance Criteria

1. THE Game_Config physics file SHALL define the Transition_Speed in pixels per frame, with a default of 4 pixels per frame, and the maximum Room_Transition duration in frames, with a default of 64 frames, which does not count the Area_Intro time of Requirement 13, criterion 6.
2. IF the Transition_Speed is not one of 1, 2, 4, or 8 pixels per frame, THEN THE Build_Tool SHALL emit a Config_Error naming the Game_Config file, the field, and the permitted values.
3. IF the Transition_Scroll duration at the configured Transition_Speed exceeds the configured maximum Room_Transition duration, THEN THE Build_Tool SHALL emit a Config_Error naming the Game_Config file, the field, the duration required, and the configured maximum.
4. WHEN a Room_Transition begins, THE Engine SHALL record the Player's screen position on that frame as the exit position.
5. WHEN a Transition_Scroll begins, THE Engine SHALL scroll the screen along the Transition_Axis at the constant Transition_Speed on every frame until the screen has scrolled 256 pixels (horizontal Transition_Axis) or 208 pixels (vertical Transition_Axis).
6. THE Transition_Scroll SHALL last exactly 256 divided by the Transition_Speed frames on the horizontal Transition_Axis and exactly 208 divided by the Transition_Speed frames on the vertical Transition_Axis.
7. WHILE a Transition_Scroll is in progress, THE Engine SHALL draw the outgoing Room's Enemy and projectile Sprites at their world positions so that the Sprites scroll out with the outgoing Room.
8. WHILE a Transition_Scroll is in progress, THE Engine SHALL display the outgoing Room's visible content scrolling out and the destination Room's content scrolling in, adjacent to each other, with no visible seam, gap, or blank frame.
9. WHILE a Transition_Scroll is in progress, THE Engine SHALL keep PPU rendering enabled on every frame.
10. WHILE a Transition_Scroll is in progress, THE Engine SHALL move the Player Sprite on every frame along the Transition_Axis only, so that the Player's screen coordinate on the Transition_Axis changes linearly from the exit position to the destination Entry_Position and equals the Entry_Position on the final frame of the Transition_Scroll, while the other coordinate stays at the exit position clamped into the span of the destination Doorway.
11. WHILE a Transition_Scroll is in progress, WHEN the screen scrolls across a 16-pixel boundary on the Transition_Axis, THE Engine SHALL stream the newly visible Metatile column or row of the destination Room, with its Attribute_Table bytes, into the PPU nametable during vertical blank, using the Streaming rules of Requirement 10, criterion 19.
12. WHEN a Room_Transition performed as a Transition_Scroll uses a Transition_Axis, THE Engine SHALL use vertical nametable mirroring for the horizontal Transition_Axis and horizontal nametable mirroring for the vertical Transition_Axis.
13. WHEN a Room_Transition begins from a Non_Scrolling Room and the mirroring required by the Transition_Axis differs from the current mirroring, THE Engine SHALL switch the MMC3 mirroring register and set the base nametable select and scroll registers within one vertical blank so that the visible screen is unchanged, before the first frame of the Transition_Scroll.
14. WHEN a Transition_Scroll begins from a scrolling Room whose Scroll_Axis equals the Transition_Axis, THE Engine SHALL leave the nametable mirroring unchanged.
15. WHEN a Transition_Scroll ends in a scrolling Room whose Scroll_Axis equals the Transition_Axis, THE Engine SHALL leave the nametable mirroring unchanged.
16. WHEN a Transition_Scroll ends, THE Engine SHALL set the Camera of the destination Room to the bound of the destination Room that adjoins the destination Doorway on the Transition_Axis.
17. FOR ALL valid Doorways using the Transition_Scroll mode, the Player's screen position on the final frame of the Transition_Scroll SHALL equal the Doorway's Entry_Position on the Transition_Axis and the exit position, clamped into the span of the destination Doorway, on the other axis (invariant property).

---

### Requirement 13: Fade_Transition

**User Story:** As a player, I want a clean fade when a scroll between two Rooms is impossible, so that Room changes between incompatible Rooms look intentional and show no graphical corruption.

#### Acceptance Criteria

1. THE Game_Config physics file SHALL define the Fade_Transition fade duration in frames, with a default of 16 frames for each of fade-out and fade-in, and the Area_Intro time (60 to 600 frames, default 180 frames, which is 3 seconds).
2. WHEN a Fade_Transition begins, THE Engine SHALL fade the playfield to black over the configured fade duration.
3. WHEN the playfield is fully black during a Fade_Transition, THE Engine SHALL, before the first fade-in frame, set the nametable mirroring and scroll registers for the destination Room_Type, load the destination Room's screen and Attribute_Table into the nametable, load the destination Area's CHR banks and palettes, initialize the Camera as specified in Requirement 14, criterion 17, and place the Player at the Entry_Position.
4. WHEN the playfield has been set up for the destination Room during a Fade_Transition, THE Engine SHALL fade the destination Room in over the configured fade duration.
5. THE Engine SHALL write the destination Room's screen during the black frames of a Fade_Transition at a rate of one Metatile column or row per frame, which takes 17 frames at most (a Horizontal_Scrolling Room 17, a one-screen Room 16, a Vertical_Scrolling Room 14), and IF twice the fade duration plus 17 frames (without the Area_Intro time) exceeds the maximum Room_Transition duration of Requirement 12, criterion 1, THEN THE Build_Tool SHALL emit a Config_Error naming the Game_Config file, the fade duration field, the duration required, and the configured maximum.
6. WHEN the playfield is fully black during a Fade_Transition WHEN the destination Room lies in a different Area, THE Engine SHALL stop the outgoing Area's music, show the Area_Intro for the Area_Intro time before the first fade-in frame (the destination Area's name from the text file centered on the black playfield, the HUD_Band unchanged, and the Area intro jingle of the audio file playing), and SHALL show the Area_Intro on every Fade_Transition into a different Area, including a repeat visit (assumption stated for review: the outgoing music keeps playing during the fade-out and stops when the playfield is black); WHEN the destination Room lies in the same Area (a Fade_Transition through a Door), THE Engine SHALL show no Area_Intro and SHALL keep the music playing without restarting it.
7. WHEN the fade-in of a Fade_Transition into a different Area begins, THE Engine SHALL start the destination Area's music track.
8. WHEN a Fade_Transition completes, THE Engine SHALL record the destination Room and the Entry_Position as the active Respawn_Location in RAM, as a Checkpoint of Requirement 44, criterion 6 (the entry to an Area is its own Checkpoint), WHEN the destination Room lies in a different Area (a Door within one Area records no Checkpoint), and SHALL write nothing to SRAM.
9. IF the Area_Intro time lies outside 60 to 600 frames, or the text file defines no name for an Area, or the audio file defines no Area intro jingle, THEN THE Build_Tool SHALL emit a Config_Error naming the Game_Config file, the Area or the field, and the permitted range.

---

### Requirement 14: Room Transition Common Rules and Direct_Load

**User Story:** As a player, I want the game to stay consistent while I move between Rooms and when the game loads a Room directly, so that no state changes, damage, or saves happen at the wrong moment.

#### Acceptance Criteria

1. WHEN a Room_Transition begins, THE Engine SHALL fire the Room exit hook event for the outgoing Room before the first frame of the Transition_Scroll or Fade_Transition.
2. WHILE a Room_Transition is in progress, THE Engine SHALL accept no gameplay input from the controller and SHALL remember no jump press.
3. WHILE a Room_Transition or a Direct_Load is in progress, THE Engine SHALL run no Player Physics_Step and SHALL leave unchanged the Player's Health, the Temporary_Weapon, Item_Ammo, Ability_Mask, equipped Weapon, velocity, Player_State, Player_Knockback timer, Coyote_Time, Jump_Buffer, Drop_Through timer, Breath_Timer, Maximum_Breath, and Drowning_Interval_Timer, with the Player Sprite carried along as specified in Requirement 12, criterion 10 and not as a result of Player physics.
4. WHILE a Room_Transition is in progress, THE Engine SHALL leave without update the Enemies, Bosses, projectiles, gameplay timers (invincibility, fuse, stun, and Boss phase timers), the remaining Stun and Knockback frames of every Enemy, the remaining lifetime of every Evictable_Drop, and the Enemy_Random state.
5. WHILE a Room_Transition is in progress, THE Engine SHALL apply no damage to the Player and no damage to any Enemy.
6. WHILE a Room_Transition is in progress, THE HUD_Band SHALL remain unscrolled and visible at the top of the screen, the Scroll_Split SHALL apply on every frame of the Room_Transition, only the Playfield SHALL scroll or fade, and THE Engine SHALL continue to update the APU music and sound effects on every frame without restarting the current music track, except where a Fade_Transition changes the music as specified in Requirement 13, criteria 6 and 7.
7. WHILE a Room_Transition is in progress, THE Engine SHALL ignore the pause button.
8. WHILE a Room_Transition is in progress, THE Engine SHALL leave Save_Points unavailable and write nothing to SRAM.
9. THE Engine SHALL complete every Room_Transition, whether a Transition_Scroll or a Fade_Transition, within the configured maximum Room_Transition duration, not counting the Area_Intro time of a Fade_Transition.
10. WHEN a Room_Transition completes, THE Engine SHALL restore gameplay input to the Player on the first frame after the final frame of the Transition_Scroll or Fade_Transition.
11. WHEN a Room_Transition completes, THE Engine SHALL have the Camera within the destination Room bounds and the Player at the Entry_Position on the Transition_Axis (and, after a Transition_Scroll, at the kept exit position on the other axis, R12.10).
12. WHEN a Room_Transition completes, THE Engine SHALL spawn the destination Room's Enemies according to the spawn rules of Requirement 29, and SHALL present an undefeated Boss or Miniboss as specified in Requirement 32, criterion 4.
13. WHEN a Room_Transition completes, THE Engine SHALL fire the Room enter hook event for the destination Room.
14. WHEN a Fade_Transition into a Room of a different Area begins its fade-in, THE Engine SHALL start the destination Area's music track.
15. WHEN a Room_Transition completes, THE Engine SHALL keep the destination Room's Room_Type unchanged until the Player leaves the Room.
16. WHEN a Room_Transition completes or a Direct_Load completes, THE Engine SHALL set the Coyote_Time, Jump_Buffer, and Drop_Through timers to zero and SHALL resume Physics_Steps on the first frame after completion.
17. WHEN the destination Room's Camera is initialized for a Fade_Transition or a Direct_Load, THE Engine SHALL set the Camera position on the destination Room's Scroll_Axis so that the Player's Entry_Position is visible and the Camera lies within the destination Room bounds.
18. WHEN the Player respawns after death at a Save_Point or Checkpoint, THE Engine SHALL perform a Direct_Load of the respawn Room, after the fade out and the Ready_Screen of Requirement 51, criteria 10 and 11, with no Transition_Scroll, no Fade_Transition, and no Area_Intro.
19. WHEN the Player selects "Continue" or "New Game", THE Engine SHALL perform a Direct_Load of the saved Room or the Starting_State Room, after the fade out and the Ready_Screen of Requirement 51, criterion 5, with no Transition_Scroll, no Fade_Transition, and no Area_Intro.
20. WHEN a Direct_Load completes, THE Engine SHALL set the nametable mirroring and scroll registers for the destination Room_Type before rendering the first frame of the destination Room and SHALL fire the Room enter hook event.
21. WHEN a Direct_Load completes, THE Engine SHALL place the Player in the standing state with zero velocity.
22. THE Engine SHALL hold all Room_Transition state in statically allocated RAM within the 2048-byte RAM budget of Requirement 9, criterion 2, and SHALL perform every Room_Transition without dynamic memory allocation.
23. WHEN a Fade_Transition or a Direct_Load completes, THE Engine SHALL set the Player to the standing state with zero velocity, and WHEN a Transition_Scroll completes, THE Engine SHALL keep the Player's velocity and Player state (standing stays standing, airborne stays airborne, so a jump arc continues), except that WHEN a Transition_Scroll completes while the Player is crawling, swimming or in Player_Knockback, THE Engine SHALL place the Player standing with zero velocity, and except that WHEN the Player was in the climbing state and the Player_Hitbox at the Entry_Position overlaps a ladder Metatile, THE Engine SHALL keep the climbing state with zero velocity; the Player's Health, Ammo, and other values of criterion 3 SHALL stay unchanged.

