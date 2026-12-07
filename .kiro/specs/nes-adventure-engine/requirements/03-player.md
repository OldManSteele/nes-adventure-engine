# Player Physics, Movement, and State

Part of the NES Adventure Engine requirements. Terms are defined in [00-introduction-and-glossary.md](00-introduction-and-glossary.md).

### Requirement 15: Player Physics Units, Ranges, and Configuration

**User Story:** As a game designer, I want to tune the Player's movement in config with exact fixed-point units and checked ranges, so that each game can have its own feel and the build catches impossible values.

#### Acceptance Criteria

1. THE Game_Config physics file SHALL define the Player's walking speed, terminal fall velocity, landing-animation duration, Gravity, Initial_Jump_Velocity, Release_Gravity_Multiplier, ground acceleration, ground deceleration, air acceleration, Coyote_Time, Jump_Buffer, Drop_Through duration, Player_Knockback, hazard damage, climb up speed, climb down speed, water horizontal speed, water Gravity, water terminal fall velocity, water jump velocity, drowning damage, and drowning interval, using the units, ranges, and defaults of this requirement.
2. THE Engine SHALL represent the Player's velocity and acceleration values as Fixed_Point_8_8 numbers and the Player_Position on each axis as a 16-bit integer pixel part plus an 8-bit fraction part, and SHALL use no floating-point arithmetic for Player physics.
3. THE Engine documentation SHALL document the Fixed_Point_8_8 format, its range, its resolution of 1/256, its two's-complement sign handling, and the truncation rule that the Engine applies to the fraction part.
4. THE Game_Config physics file SHALL express velocities in pixels per frame and accelerations in pixels per frame squared as decimal numbers with a resolution of 1/256, and THE Build_Tool SHALL convert each value into its Fixed_Point_8_8 ROM_Data_Table value.
5. THE Engine SHALL support the physics ranges: walking speed 0.25 to 8.0 pixels per frame; terminal fall velocity 1.0 to 16.0 pixels per frame; Gravity 0.0625 to 1.0 pixel per frame squared; Initial_Jump_Velocity 1.0 to 8.0 pixels per frame; Release_Gravity_Multiplier 1.0 to 8.0; ground acceleration, ground deceleration, and air acceleration 0.0625 to 16.0 pixels per frame squared; Coyote_Time and Jump_Buffer 0 to 15 frames; Drop_Through duration 2 to 30 frames; Player_Knockback horizontal and vertical velocity 0.0 to 16.0 pixels per frame and duration 0 to 60 frames; hazard damage 1 to 255; climb up speed and climb down speed 0.25 to 8.0 pixels per frame; water horizontal speed 0.25 to 8.0 pixels per frame; water Gravity 0.0625 to 1.0 pixel per frame squared; water terminal fall velocity 0.5 to 16.0 pixels per frame; water jump velocity 0.5 to 8.0 pixels per frame; drowning damage 1 to 255; drowning interval 15 to 255 frames; and base maximum breath 60 to 65535 frames.
6. WHERE the physics file or Starting_State omits an optional value, THE Build_Tool SHALL apply the defaults: ground acceleration, ground deceleration, and air acceleration each equal to the walking speed (instant start, instant stop, and instant air control, the tight feel of a classic platformer), Gravity 0.25, Initial_Jump_Velocity 5.0, Release_Gravity_Multiplier 2.0, Coyote_Time 4 frames, Jump_Buffer 4 frames, Drop_Through duration 8 frames, Player_Knockback horizontal velocity 1.5, vertical velocity 2.5, duration 12 frames, hazard damage 10, climb up speed 1.0, climb down speed 1.0, water horizontal speed 1.0, water Gravity 0.125, water terminal fall velocity 1.0, water jump velocity 2.5, drowning damage 5, drowning interval 60 frames, and base maximum breath 600 frames.
7. IF a Game_Config physics value falls outside the range of criterion 5, THEN THE Build_Tool SHALL emit a Config_Error naming the field and the supported range.
8. IF a physics value (including a climb speed, water horizontal speed, water Gravity, water terminal fall velocity, or water jump velocity) is not an exact multiple of 1/256 or falls outside the Fixed_Point_8_8 range, THEN THE Build_Tool SHALL emit a Config_Error naming the field, the value found, and the two nearest representable values or the supported range.
9. IF a configured Player velocity (walking speed, terminal fall velocity, Initial_Jump_Velocity, an Ability jump or leap velocity, a crawl speed, a Player_Knockback velocity, a climb speed, water horizontal speed, water terminal fall velocity, or water jump velocity) exceeds 16 pixels per frame, THEN THE Build_Tool SHALL emit a Config_Error naming the field, the value found, and the per-frame displacement bound of 16 pixels.
10. IF the Full_Jump height computed for the physics file is below 1 Metatile (16 pixels) or above 6 Metatiles (96 pixels), THEN THE Build_Tool SHALL emit a Config_Error naming the Gravity field, the Initial_Jump_Velocity field, the computed height, and the permitted range of 16 to 96 pixels.
11. WHEN a build succeeds, THE Build_Tool SHALL print in the Physics_Report the maximum jump height of a Full_Jump in pixels and in Metatiles, the minimum jump height of a Tap_Jump in pixels, the horizontal distance of a Full_Jump at the walking speed in pixels, and, for each Ability whose Ability_Effect_Archetype grants extra airborne jumps, the extra height in pixels that each additional jump adds when performed at the apex of the previous jump, each computed by simulating the per-frame Physics_Step of Requirement 17, criteria 2 and 3.
12. FOR ALL decimal values that are exact multiples of 1/256 within the Fixed_Point_8_8 range, converting the value to Fixed_Point_8_8 and then back to decimal SHALL return the original value (round-trip property).
13. FOR ALL valid physics files, the height reached by a Full_Jump from a standing start SHALL equal the Full_Jump height of the Physics_Report within 1 pixel (metamorphic property).
14. THE Build_Tool SHALL compute the released-jump gravity as the product of Gravity and the Release_Gravity_Multiplier, in raw Fixed_Point_8_8 units, shifted right by 8 bits (the result truncated toward negative infinity), SHALL store that one Fixed_Point_8_8 constant in the ROM_Data_Table, and THE Engine and the Build_Tool Physics_Step model SHALL use that constant and no run-time multiplication.

---

### Requirement 16: Player Ground Movement and Jumping

**User Story:** As a player, I want responsive walking and jumping with forgiving timing, so that movement feels fair and precise.

#### Acceptance Criteria

1. THE Player SHALL move left and right at the walking speed defined in Game_Config on flat ground.
2. WHILE the Player stands on a solid Metatile or a Platform_Metatile and a horizontal direction is held, THE Engine SHALL change the Player's horizontal velocity toward the walking speed in the held direction by the ground acceleration on each frame, without exceeding the walking speed.
3. WHILE the Player stands on a solid Metatile or a Platform_Metatile and no horizontal direction is held, THE Engine SHALL change the Player's horizontal velocity toward zero by the ground deceleration on each frame, without passing through zero.
4. WHILE the Player is airborne and not in Player_Knockback, THE Engine SHALL change the Player's horizontal velocity toward the walking speed in the held direction, or toward zero when no direction is held, by the air acceleration on each frame, without exceeding the walking speed and without passing through zero.
5. WHERE an acceleration value is at or above the walking speed per frame, THE Engine SHALL bring the Player's horizontal velocity to the walking speed within one frame.
6. WHEN the jump button is pressed while the Player stands on a solid Metatile or a Platform_Metatile, THE Player SHALL start a jump by setting the vertical velocity to the Initial_Jump_Velocity directed upward.
7. WHILE the Player's vertical velocity is directed upward and the jump button is not held, THE Engine SHALL apply Gravity multiplied by the Release_Gravity_Multiplier, in place of Gravity, to the vertical velocity on each frame, enabling variable jump height.
8. THE Player SHALL fall at no more than the terminal fall velocity defined in Game_Config.
9. WHEN the Player lands on a solid Metatile or a Platform_Metatile after falling, THE Engine SHALL play the landing animation frame for the configured duration before returning to the idle state, counting the landing frame as the first frame of that duration, and a jump or a fall SHALL end the landing frame early.
10. WHEN the Player walks off the edge of a platform without jumping, THE Player SHALL enter the falling state on the frame on which the Player loses ground support, a jump pressed on that same frame SHALL NOT start directly, and THE Engine SHALL continue to accept a jump for the configured Coyote_Time as specified in criterion 11, so that Coyote_Time N allows a jump in each of the N frames after the frame on which support is lost, and not on the loss frame itself; a jump press on the loss frame SHALL be remembered as specified in criterion 14 and start the jump on the next frame, not on the loss frame.
11. WHEN the Player loses ground support without jumping, starting Drop_Through, or receiving Player_Knockback, THE Engine SHALL permit a jump for the configured Coyote_Time in frames and SHALL treat that jump as a ground jump that does not consume an extra airborne jump; a loss of ground support caused by a running Drop_Through SHALL load no Coyote_Time.
12. WHEN a jump starts, THE Engine SHALL set the remaining Coyote_Time to zero, so that Coyote_Time grants at most one jump for each loss of ground support, and WHEN the Player lands, THE Engine SHALL also set the remaining Coyote_Time to zero.
13. WHERE the configured Coyote_Time is 0, THE Engine SHALL permit no jump after the Player loses ground support.
14. WHEN the jump button is pressed and no jump, extra airborne jump, or wall leap executes on that frame, THE Engine SHALL remember the press for the configured Jump_Buffer in frames, and WHEN the Player stands on a solid Metatile or a Platform_Metatile within that time, THE Engine SHALL start a jump on that frame. THE Engine SHALL count Coyote_Time as standing for this criterion, so that a remembered press also starts a ground jump during Coyote_Time. WHEN a remembered press is used on a landing on a Platform_Metatile while the down button is held and no solid Metatile lies below, THE Engine SHALL start Drop_Through as specified in criterion 14 of Requirement 17, as a new down plus jump press would, and SHALL start no jump. A press on the landing frame SHALL be remembered WHERE the configured Jump_Buffer is 1 or more, because the Player is still airborne at the start of that frame.
15. WHEN a remembered jump press starts a jump or expires, THE Engine SHALL clear the remembered press, so that a remembered press starts at most one jump; and WHERE the configured Jump_Buffer is 0, THE Engine SHALL remember no jump press.
16. WHEN the Player stands on a solid Metatile and presses down together with the jump button, THE Player SHALL start a jump as specified in criterion 6.
17. FOR ALL input sequences, the number of jumps started through Coyote_Time between one loss of ground support and the next landing SHALL be at most one (invariant property).
18. FOR ALL input sequences, each jump press SHALL start at most one jump through the Jump_Buffer (invariant property).
19. FOR ALL Physics_Steps, the Player's downward vertical velocity SHALL be at most the terminal fall velocity (invariant property).
20. FOR ALL valid physics files, the height reached by a Tap_Jump SHALL be at most the height reached by a Full_Jump (metamorphic property).
21. THE Engine SHALL treat the jump button as held on the frame in which a jump starts, so that the first frame of every jump applies Gravity and the Release_Gravity_Multiplier applies from the next frame on WHEN the jump button is no longer held (a tap jump therefore uses Gravity on its first frame and the released-jump gravity on every later frame while the vertical velocity is directed upward).

---

### Requirement 17: Player Collision and Physics_Step

**User Story:** As a game designer, I want the Player to collide predictably with solid and platform Metatiles in a fixed step order, so that movement is deterministic and the Player never ends up inside a wall.

#### Acceptance Criteria

1. WHEN the Engine runs a Physics_Step, THE Engine SHALL execute in this order: read the controller input, move and resolve the horizontal axis, move and resolve the vertical axis, and update the Player state (Player state, hazard contact, Coyote_Time, Jump_Buffer, Drop_Through, and Player_Knockback).
2. WHEN the Engine runs the vertical movement of a Physics_Step, THE Engine SHALL apply a pending jump start, then add Gravity (or Gravity multiplied by the Release_Gravity_Multiplier as specified in Requirement 16, criterion 7) to the vertical velocity, then limit the downward vertical velocity to the terminal fall velocity, then move the Player by the vertical velocity.
3. WHEN the Engine runs a Physics_Step, THE Engine SHALL move and resolve the Player on the horizontal axis first and then on the vertical axis, once each.
4. THE Engine SHALL run exactly one Physics_Step in each frame in which gameplay is active, using no value that depends on the Camera position or the frame rate.
5. THE Engine SHALL use no Enemy_Random value in any Physics_Step.
6. THE Engine SHALL limit the Player's displacement on each axis in one Physics_Step to at most 16 pixels.
7. THE Collision_System SHALL prevent the Player from passing through solid Metatiles in any direction.
8. WHEN the Player's horizontal movement would make the Player_Hitbox overlap a solid Metatile, THE Collision_System SHALL place the Player_Hitbox edge flush against the Metatile edge and set the Player's horizontal velocity to zero.
9. WHEN the Player moves downward and the Player_Hitbox overlaps a solid Metatile after the vertical movement, THE Collision_System SHALL place the Player_Hitbox bottom edge flush against the top edge of the highest overlapped Metatile, set the vertical velocity to zero, and mark the Player as standing, including when the overlap is with a single corner of the Metatile.
10. WHEN the Player moves upward and the Player_Hitbox overlaps a solid Metatile after the vertical movement, THE Collision_System SHALL place the Player_Hitbox top edge flush against the bottom edge of the Metatile and set the upward vertical velocity to zero.
11. THE Collision_System SHALL use the Player_Hitbox for every Player test against solid, platform, and hazard Metatiles, Doorway trigger regions, Enemies, and enemy projectiles.
12. WHILE the Player is moving downward or standing, WHEN the Player_Hitbox bottom edge was at or above the top edge of a Platform_Metatile before the vertical movement and overlaps the Platform_Metatile after the vertical movement, THE Collision_System SHALL treat the Platform_Metatile as solid for that vertical movement.
13. WHILE the Player moves upward or horizontally, THE Collision_System SHALL let the Player_Hitbox pass through Platform_Metatiles.
14. WHEN the Player stands on a Platform_Metatile with no solid Metatile beneath the Player_Hitbox and the Player presses down together with the jump button, THE Engine SHALL start Drop_Through and SHALL start no jump on that frame. THE Engine SHALL also start Drop_Through on the landing frame from a remembered jump press while the down button is held and no solid Metatile lies below, as specified in criterion 14 of Requirement 16.
15. WHILE a Drop_Through is in progress, THE Collision_System SHALL let the Player_Hitbox pass through every Platform_Metatile for the configured Drop_Through duration in frames.
16. FOR ALL Physics_Steps, the Player_Hitbox SHALL overlap no solid Metatile after the Physics_Step completes (invariant property).
17. FOR ALL Physics_Steps, the absolute displacement of the Player on each axis SHALL be at most 16 pixels (invariant property).

---

### Requirement 18: Player Ability Movement

**User Story:** As a game designer, I want Abilities that change how the Player jumps, climbs walls, and crawls, so that Abilities can gate traversal.

#### Acceptance Criteria

1. WHERE the Player holds an Ability whose Ability_Effect_Archetype is extra airborne jumps, THE Player SHALL perform the number of additional airborne jumps defined by the Ability's parameters.
2. WHERE an Ability that grants extra airborne jumps omits a jump velocity parameter, THE Engine SHALL use the Initial_Jump_Velocity for each extra airborne jump.
3. WHERE the Player holds an Ability whose Ability_Effect_Archetype is wall grab and wall leap, THE Player SHALL grab vertical walls and slide down at the slide speed defined by the Ability's parameters.
4. WHERE the Player holds an Ability whose Ability_Effect_Archetype is wall grab and wall leap, WHEN the Player presses jump while grabbing a wall, THE Player SHALL leap away from the wall at the angle defined by the Ability's parameters.
5. WHERE the Player holds an Ability whose Ability_Effect_Archetype is Crawl, WHEN the Player presses down while standing, THE Engine SHALL switch the Player to the Crawl_State, using the crawl hitbox width and height and the crawl speed defined by the Ability's parameters.
6. WHEN the Engine switches the Player between the standing state and the Crawl_State, THE Engine SHALL keep the bottom edge and the horizontal center of the Player_Hitbox unchanged.
7. WHILE the Player is in the Crawl_State, WHEN the down button is released and the standing Player_Hitbox at the current position overlaps no solid Metatile, THE Engine SHALL return the Player to the standing state.
8. WHILE the Player is in the Crawl_State and the standing Player_Hitbox would overlap a solid Metatile, THE Engine SHALL keep the Player in the Crawl_State even when the down button is released.
9. WHILE the Player is in the Crawl_State, THE Engine SHALL start no jump and remember no jump press.
10. WHILE the Player is in the Crawl_State, THE Engine SHALL accept the attack button and fire the equipped weapon as specified in Requirement 23, criterion 2, with the attacking qualifier held as a Player_State_Flag.
11. IF a Crawl Ability defines a crawl hitbox height that is not less than the Player_Hitbox height, a crawl hitbox width outside 4 to 16 pixels, or a crawl speed outside 0.25 to 8.0 pixels per frame, THEN THE Build_Tool SHALL emit a Config_Error naming the Ability, the field, and the permitted range.

---

### Requirement 19: Player Damage, Knockback, Hazards, and Bottomless Pits

**User Story:** As a player, I want clear, fair feedback when I take damage, so that I can recover and keep playing.

#### Acceptance Criteria

1. WHEN the Player collides with an Enemy or an enemy projectile, THE Engine SHALL reduce the Player's Health by the Enemy's contact damage value for body contact, or by the Enemy_Weapon's damage value for an enemy projectile or a melee hit, and, WHEN the Player's Health remains above zero, SHALL set the Player's horizontal velocity to the Player_Knockback horizontal velocity directed away from the center of the damage source (away from the direction the Player faces when the centers are equal), set the vertical velocity to the Player_Knockback vertical velocity directed upward, and start the Player_Knockback duration timer.
2. WHEN the Player takes damage, THE Engine SHALL grant the number of invincibility frames defined in Game_Config, during which subsequent damage is ignored.
3. WHILE the Player_Knockback duration timer is running, THE Engine SHALL ignore horizontal direction input and jump presses, while Gravity and collision resolution continue to apply.
4. IF the Player_Knockback duration exceeds the number of invincibility frames defined for criterion 2, THEN THE Build_Tool SHALL emit a Config_Error naming both fields and both values.
5. WHEN the Player_Hitbox overlaps a hazard Metatile during the state update of a Physics_Step and invincibility frames are not active, THE Engine SHALL reduce the Player's Health by the configured hazard damage, fire the Player damaged hook event, and, WHEN the Player's Health remains above zero, apply Player_Knockback as specified in criterion 6 and start the invincibility frames of criterion 2.
6. WHEN a hazard Metatile applies Player_Knockback, THE Engine SHALL direct the vertical velocity upward and SHALL direct the horizontal velocity away from the horizontal center of the overlapped hazard Metatile or, when the Player_Hitbox overlaps several hazard Metatiles, away from the mean horizontal center of the overlapped hazard Metatiles, and SHALL move the Player to the right when the horizontal centers are equal and the Player faces left, and to the left otherwise, using the tie-break of Requirement 26, criterion 3.
7. WHILE invincibility frames are active, THE Engine SHALL apply no hazard damage and no Player_Knockback when the Player_Hitbox overlaps a hazard Metatile.
8. IF a hazard Metatile reduces the Player's Health to zero, THEN THE Engine SHALL follow the Player death path of Requirement 40, criterion 2 and SHALL apply no Player_Knockback.
9. WHEN the Player_Hitbox top edge moves below the bottom edge of the Room while the Player_Hitbox overlaps no down Doorway trigger region, THE Engine SHALL set the Player's Health to zero, regardless of invincibility frames, and SHALL follow the Player death path of Requirement 40, criterion 2 with no Player_Knockback.
10. THE Engine documentation SHALL state in the developer guide that hazard contact causes damage and Player_Knockback and no respawn, that the level design of a Game_Project is responsible for making every hazard pit escapable by the Player using the Player's Abilities, and that a Bottomless_Pit kills the Player as specified in criterion 9.
11. WHERE the configured Player_Knockback duration is 0, THE Engine SHALL apply no Player_Knockback (no velocity change and no knocked back state) when the Player takes damage under criteria 1 and 5, and SHALL still reduce the Player's Health and start the invincibility frames of criterion 2.

---

### Requirement 20: Ladders

**User Story:** As a player, I want to climb ladders without needing an Ability, so that vertical traversal is available throughout the world.

#### Acceptance Criteria

1. THE Collision_System SHALL let the Player_Hitbox pass through ladder Metatiles on every axis, except that WHILE the Player is not climbing, THE Collision_System SHALL treat each Ladder_Top as solid from above under the rules of Requirement 17, criteria 12 and 13, and SHALL apply neither Drop_Through (Requirement 17, criteria 14 and 15) nor a pass-through of the Ladder_Top by pressing down together with jump.
2. WHEN the Player stands on a Ladder_Top and presses down, THE Engine SHALL switch the Player to the climbing state, set the Player's velocity to zero, align the Player_Hitbox horizontal center to the center of the Ladder_Top column, and move the Player_Hitbox down by the climb down speed on that frame, and SHALL start neither the Crawl_State, a Drop_Through, nor a jump on that frame.
3. WHILE the Player is grounded or airborne, WHEN the up button is pressed and the horizontal center of the Player_Hitbox lies within the horizontal extent of a ladder Metatile that the Player_Hitbox overlaps vertically, THE Engine SHALL switch the Player to the climbing state, set the Player's velocity to zero, align the Player_Hitbox horizontal center to the center of that ladder column, restore the extra airborne jumps of the Player's Abilities, and set the Coyote_Time and Jump_Buffer to zero.
4. WHILE the Player is climbing, THE Engine SHALL apply no Gravity, SHALL move the Player_Hitbox up at the climb up speed while up is held and down at the climb down speed while down is held (and not at all when neither or both are held), SHALL keep the Player_Hitbox horizontal center at the center of the ladder column and the horizontal velocity at zero regardless of horizontal input, SHALL ignore the attack button, and SHALL resolve vertical movement against solid Metatiles under Requirement 17, criteria 9 and 10, in place of the vertical movement order of Requirement 17, criterion 2.
5. WHEN the Player climbs upward and the Player_Hitbox bottom edge reaches the top edge of a Ladder_Top, THE Engine SHALL place the Player_Hitbox bottom edge flush on the top edge of the Ladder_Top and switch the Player to the grounded state with zero velocity.
6. WHEN the Player climbs downward and the Player_Hitbox bottom edge lands on a solid Metatile, THE Engine SHALL place the Player_Hitbox bottom edge flush on the top edge of that Metatile and switch the Player to the grounded state.
7. WHILE the Player is climbing, WHEN the jump button is pressed, THE Engine SHALL switch the Player to the airborne state with zero vertical velocity and zero horizontal velocity, with no jump impulse, no consumed extra airborne jump, no Coyote_Time, and no remembered jump press.
8. WHILE the Player is climbing, WHEN the Player_Hitbox no longer overlaps any ladder Metatile of the ladder column (assumption stated for review), THE Engine SHALL switch the Player to the airborne state with zero velocity.
9. WHILE the Player is climbing, WHEN the Player takes damage and the Player's Health remains above zero, THE Engine SHALL apply Player_Knockback as specified in Requirement 19, criterion 1 or criteria 5 and 6 and SHALL switch the Player to the knocked back state, which takes the Player off the ladder.
10. FOR ALL Physics_Steps in which the Player is climbing, the horizontal center of the Player_Hitbox SHALL equal the center of the ladder column (invariant property).

---

### Requirement 21: Swimming and Breath

**User Story:** As a player, I want to swim through water and manage my breath, so that flooded areas add a distinct traversal challenge.

#### Acceptance Criteria

1. WHILE the Player is grounded or airborne, WHEN the Player_Hitbox horizontal center overlaps a water Metatile, THE Engine SHALL switch the Player to the swimming state, and WHILE the Player is swimming, WHEN the Player_Hitbox center overlaps no water Metatile, THE Engine SHALL switch the Player to the airborne state, with water Metatiles blocking no movement.
2. WHILE the Player is swimming, THE Engine SHALL use the water Gravity in place of Gravity (with no Release_Gravity_Multiplier), the water terminal fall velocity in place of the terminal fall velocity, and the water horizontal speed in place of the walking speed, with the accelerations of Requirement 16, criterion 4, in the vertical movement order of Requirement 17, criterion 2.
3. WHILE the Player is swimming, WHEN the jump button is pressed, THE Engine SHALL set the vertical velocity to the water jump velocity directed upward (a stroke), including when the Player_Hitbox top edge is out of water, so that a Player leaving the surface uses the water jump velocity, and SHALL consume no extra airborne jump and set no Coyote_Time.
4. WHILE the Player is swimming, WHEN the attack button is pressed, THE Engine SHALL fire the equipped weapon as specified in Requirement 23, criterion 2.
5. WHILE the Player_Hitbox top edge lies inside a water Metatile, THE Engine SHALL decrease the Breath_Timer by 1 on each Physics_Step, and WHEN the Player_Hitbox top edge lies outside every water Metatile, THE Engine SHALL set the Breath_Timer to the Maximum_Breath and the Drowning_Interval_Timer to zero.
6. WHILE the Breath_Timer is zero and the Player_Hitbox top edge lies inside a water Metatile, THE Engine SHALL reduce the Player's Health by the configured drowning damage on the frame the Breath_Timer reaches zero and again each time the configured drowning interval in frames has elapsed, regardless of invincibility frames, with no Player_Knockback and no start of invincibility frames, and SHALL fire the Player damaged hook event for each application.
7. IF the Player's Health reaches zero through drowning damage, THEN THE Engine SHALL follow the Player death path of Requirement 40, criterion 2.
8. WHEN a Direct_Load completes, THE Engine SHALL set the Breath_Timer to the Maximum_Breath and the Drowning_Interval_Timer to zero.
9. FOR ALL Physics_Steps, the Breath_Timer SHALL be between 0 and the Maximum_Breath (invariant property).

---

### Requirement 22: Player State Machine

**User Story:** As an engine developer, I want the Player to run as a documented state machine driven by one state byte, so that Player behavior is explicit, testable, and cheap on the cc65 toolchain.

#### Acceptance Criteria

1. THE Engine SHALL hold the Player_State in one State_Byte and SHALL store the Player_State_Flags beside the State_Byte, both within the Player physics RAM of Requirement 6, criterion 28.
2. THE Engine SHALL define a Player_State set that covers at least the categories grounded, airborne, crawling (the Crawl_State of Requirement 18), climbing (Requirement 20), swimming (Requirement 21), knocked back (the Player_Knockback of Requirement 19), dead, frozen (criteria 8 to 10), and in Room_Transition (Requirement 14).
3. THE Engine documentation SHALL list in the developer guide the complete Player_State set, the State_Transition_Table of the Player, and the Player_State_Flags, with the detailed set to be refined from the categories of criterion 2.
4. THE State_Transition_Table of the Player SHALL list each Blocked_Transition together with its blocking condition, including at least the transition from crawling to grounded while the standing Player_Hitbox would overlap a solid Metatile (Requirement 18, criterion 8), a jump start while crawling (Requirement 18, criterion 9), the switch to crawling while climbing or swimming, the attack while climbing (Requirement 20, criterion 4), horizontal movement while climbing (Requirement 20, criterion 4), and every input-driven transition while knocked back (Requirement 19, criterion 3), dead, frozen (criterion 9), or in Room_Transition (Requirement 14, criteria 2 and 3).
5. THE Engine SHALL treat Coyote_Time, Jump_Buffer, Drop_Through, the Player_Knockback timer, the Breath_Timer, and the Drowning_Interval_Timer as timers and flags that qualify Player_States, SHALL treat the attacking qualifier as a Player_State_Flag, and SHALL NOT represent any of them as a Player_State.
6. WHEN the Engine runs the state update of a Physics_Step (Requirement 17, criterion 1), THE Engine SHALL evaluate the Player's State_Transition_Table and apply at most one Player_State transition in that Physics_Step.
7. WHEN a requested Player_State transition is a Blocked_Transition, THE Engine SHALL leave the Player_State unchanged.
8. THE Engine SHALL enter the frozen Player_State WHEN the Player acquires an Item that has an Ability-acquired pickup fanfare, WHEN the Player interacts with a Save_Point, and WHEN a Boss or Miniboss title card is displayed.
9. WHILE the Player_State is frozen, THE Engine SHALL run no Physics_Step, SHALL ignore controller input, and SHALL leave the Player's velocity and timers unchanged.
10. WHEN the cause of the frozen Player_State ends, THE Engine SHALL leave the frozen Player_State and SHALL resume Physics_Steps on the following frame.
11. FOR ALL frames, the Player_State SHALL be a member of the documented Player_State set, and each change of the Player_State between consecutive frames SHALL be a transition that the State_Transition_Table of the Player permits (invariant property).
12. THE Engine SHALL map the controller as follows: the A button jumps, the B button attacks, the Select button cycles the equipped Weapon (Requirement 23, criterion 16), the Start button pauses, and the directional pad gives the direction inputs.
13. WHEN the Start button is pressed in normal play, THE Engine SHALL enter the pause mode, in which the Engine runs no Physics_Step and updates no Enemy, Boss, projectile, or gameplay timer, keeps the HUD_Band visible, keeps the music playing, and displays the pause text string of the Game_Config text file; WHEN the Start button is pressed again, THE Engine SHALL leave the pause mode and SHALL resume gameplay on the following frame.
