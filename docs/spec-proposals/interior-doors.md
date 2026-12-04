# Proposal: interior Doors (not applied)

Status: APPLIED on 2026-12-04 with the user's answers: (1) a new press of up, grounded only; (2) a locked Door plays the blocked sound and shows a message (the `locked_door` text key). Changed later the same day: the message is a one-line HUD_Message_Line in the HUD_Band (R45.27), not a full-screen display, so gameplay is not interrupted; (3) a Door may lead to another Area; (4) interior Rooms get their own Minimap positions, drawn as small separate cells (R45.26). Door size is 16 to 64 pixels per side (R11.22).

## 1. What the user asked for

A door in the middle of a Room, for example a house in a field. The Player walks to it and presses **Up**. The screen fades out and in, and the Player is in another Room. That Room can be of any type, so a Door can also lead "into the background" of the world. A Door can be locked until the Player holds an Ability.

## 2. What exists today

* A Doorway (R11) lies only on a Room edge (R11.14). A transition starts by walking into it (R11.4).
* Fade_Transition (R13) is used only between two different Areas (glossary), and every Fade_Transition shows an Area_Intro and changes the music (R13.6, R13.7) and sets a Checkpoint (R13.8).
* An Ability_Gate guards Doorways and Placed_Items (R39.3). The reachability analysis treats a locked gate as a barrier (R39.13).
* Up has a use already: it starts climbing on a ladder (R20.3).

## 3. Decisions of the user (2026-12-04)

* The Player opens a Door with the up button.
* A Door uses the Fade_Transition.
* The destination Room can be any Room_Type.
* A Door can be locked, and for now a lock needs an Ability.

## 4. Proposed design

### 4.1 Definitions (glossary)

* **Door**: A Tiled object on a rectangle of Metatiles (width and height each 16, 32, 48 or 64 pixels, aligned to the Metatile grid) anywhere inside a Room, defined in the Room's Tiled_Map with an identifier, a destination Room and Door named in the Game_Config Room connections file, and an Entry_Position. The Player uses it by pressing up while standing in front of it. Unlike a Doorway it has no Transition_Direction and does not lie on a Room edge.
* **Fade_Transition** (changed): the Room_Transition used between two different Areas and through a Door. Wording: "...used between two different Areas and through a Door, that fades the playfield to black, ...".

### 4.2 Requirement 11, new criteria 22 to 31

22. THE Game_Project SHALL define each Door in its Tiled_Map as an object of class Door with an identifier, a trigger region whose width and height are each 16, 32, 48 or 64 pixels and whose position is aligned to the Metatile grid (a Door for a 16 by 32 Player is 16 wide and 32 tall), and an Entry_Position for the Player arriving through the Door; THE Game_Config Room connections file SHALL name, for each Door, the destination Room, the destination Door identifier, and an optional one-way flag.
23. WHEN the up button is newly pressed while the Player is in the grounded state (standing, not crawling, not climbing, not swimming), the horizontal center of the Player_Hitbox lies inside the Door's trigger region and the Player_Hitbox overlaps the region vertically, and the Door is not locked, THE Engine SHALL begin a Fade_Transition to the destination Room on that frame and SHALL fire no attack on that frame.
24. WHILE a Room_Transition is in progress, or a Boss Room's or Miniboss Room's exits are sealed, or the Player_State is frozen, THE Engine SHALL begin no Room_Transition through any Door.
25. WHILE an Ability_Gate that guards a Door is locked, THE Engine SHALL begin no Room_Transition through that Door, and WHEN the up button is newly pressed in front of the locked Door THE Engine SHALL play the blocked sound effect of the audio file.
26. WHEN a Fade_Transition through a Door completes, THE Engine SHALL place the Player standing at the Entry_Position, with zero velocity, in the destination Room (any Room_Type); the Entry_Position of a reciprocal Door lies on the destination Door's trigger region.
27. IF a Door has no one-way flag and the destination Room has no Door that names the source Room and the source Door, THEN THE Build_Tool SHALL emit a Config_Error naming the Room connections file and the reciprocal Door field.
28. IF a Door's trigger region lies outside the Room bounds, is not aligned to the Metatile grid, has a width or height other than 16, 32, 48 or 64 pixels, overlaps a solid Metatile or a ladder Metatile, or overlaps a Doorway trigger region or another Door, THEN THE Build_Tool SHALL emit a Config_Error naming the Tiled_Map file and the Door.
29. IF the standing Player_Hitbox placed at a Door's Entry_Position overlaps a solid Metatile, THEN THE Build_Tool SHALL emit a Config_Error naming the Tiled_Map file and the Entry_Position field.
30. THE Build_Tool SHALL emit a warning naming the Room and the Door WHEN a Door lies inside the Action_Safe_Margin of Requirement 10, criterion 22, and SHALL require every Door identifier to be unique within its Room together with the Doorway identifiers of that Room.
31. THE Engine documentation SHALL tell designers that a Door uses the Fade_Transition, that the Player opens it with up while standing at the Door, that a Door must not be placed on a ladder, and that a house interior or a "background" Room is an ordinary Room of any Room_Type.

### 4.3 Requirement 13 (Fade_Transition), changes

* Criterion 6: "...(every Fade_Transition between two different Areas...)" becomes: the Area_Intro, the stop of the outgoing music and the start of the destination music apply only WHEN the destination Room lies in a different Area. A Fade_Transition through a Door to a Room of the same Area shows no Area_Intro and the music keeps playing without restarting.
* Criterion 8: the entry Checkpoint is recorded only WHEN the Area changes. A Door within an Area records no Checkpoint.
* Criteria 1 to 5 and 7 stay. The fade duration is the one of criterion 1, so a Door takes 16 frames out, 13 frames of setup and 16 frames in by default.
* Requirement 14 applies unchanged: both hooks fire, the Player has no input and takes no damage during the fade, the Player is standing with zero velocity afterwards (R14.23).

### 4.4 Requirement 39 (progression), changes

* Criterion 3: the guards list of an Ability_Gate may also name Door identifiers.
* Criterion 12: an Ability_Gate that names a Door the Room does not define is a Config_Error.
* Criterion 13: a Door is reachable when no locked Ability_Gate guards it, and the destination Room is then reachable.
* A locked Door is drawn with the replacement Metatiles of its gate over the whole trigger region, as a locked Doorway is today (design 6.1 Gates).

### 4.5 Other changes

* Requirement 48 (Reference_Game), new criterion: at least one Room has a Door to a house interior that is a Non_Scrolling Room, and one Door is locked by an Ability.
* Requirement 29 and others need no change: Enemies spawn on arrival by the existing Room load.
* Minimap: an interior Room needs the optional minimap position of its Room_Header, so that the Minimap can mark it explored (R10.4). Rooms without a position are not drawn. This is an assumption stated for review.

### 4.6 Design and task changes

* Design 5.19: add a Door trigger paragraph (up pressed, grounded, center inside the region and a vertical overlap, gate unlocked, no seal). Design 6.1: Room blob gains a Doors section (id, x, y, w, h, dest_room, dest_door, entry_x, entry_y, flags one-way and gate index); the Room_Header counts gain doors. Design 6.3: a Door always uses Fade_Transition.
* Task 7.2: the validators of criteria 27 to 30 and the Door tables. Because 6.2 and 6.3 are done, 7.2 also adds the object class `Door` to `tiledload.py` and the `doors` section to the connections Schema.
* Task 9.1: the Door trigger test (up pressed or held, grounded or airborne, center inside or outside, locked or unlocked). Task 9.3 (Fade_Transition): the same-Area case without Area_Intro, music restart or Checkpoint.
* Task 16.1: the reachability analysis includes Doors.

## 5. Open questions

1. A Door that is entered while the Player holds up from a ladder top or while walking: the proposal requires a new press of up (not a held button) and the grounded state, so the Player cannot enter a Door while climbing or jumping. Is that right?
2. Locked Door feedback: only a blocked sound (criterion 25). Should a message string appear?
3. Should a Door be allowed to lead to a Room of another Area? The proposal says yes, and then the Area_Intro and the music change apply as for any Area change.
4. Minimap for interior Rooms (section 4.5): hide them, or draw them as small separate cells?
