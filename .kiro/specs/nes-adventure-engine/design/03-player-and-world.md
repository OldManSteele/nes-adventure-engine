# Design Part 3: Player, Collision, Camera and Doorways

Part of the NES Adventure Engine design. The overview, key decisions, issues, decision record and coverage matrix are in [../design.md](../design.md). Terms are defined in [../requirements/00-introduction-and-glossary.md](../requirements/00-introduction-and-glossary.md). Requirement references use the form "R23.8".

---

## 5. Components (player, collision, Camera and Doorways)

### 5.1 Fixed_Point_8_8 and positions (R15.2, R15.3)

- Velocity and acceleration: `int16_t`, high byte integer, low byte fraction.
- Player position per axis: 16-bit pixel plus 8-bit fraction, as three bytes. `position += velocity` is a 24-bit add with the velocity sign-extended. This rounds toward negative infinity, and that is the documented truncation rule.
- Enemy speeds are configured in 1/16 pixel per frame. The Build_Tool multiplies by 16 to get the exact 8.8 value (R24.4).
- The Physics_Step is the only code that touches Player position. It is the same function in every mode that runs gameplay (R17.4).

### 5.2 Collision_System and Metatile_Table (R9.10 to R9.17, R17)

**Metatile_Table** (fixed bank, up to 256 entries, structure-of-arrays): `tile_tl[256]`, `tile_tr[256]`, `tile_bl[256]`, `tile_br[256]`, `props[256]`. That is 1280 bytes.

`props` layout: bits 0-2 Collision_Type (empty 0, solid 1, platform 2, hazard 3, ladder 4, 5 reserved), bits 3-4 palette attribute, bit 5 `dynamic` flag, bits 6-7 reserved.

**Room map access.** The Room blob stores row-major Metatile indices (R9.10). Index is `row × width + col`. Vertical and Non_Scrolling Rooms have width 16, so the index is `(row << 4) | col`. Horizontal Rooms have 13 rows. `col_set_room` builds a 13-entry row-pointer table in general RAM at Room load (an indexed read costs the same as in zero page; the lookup reuses `stream_map` and `stream_w`). The lookup is then `row_pointer[row][col]`. All of this is assembly with the C interface `uint8_t tile_at(uint16_t x, uint16_t y)`.

**Player collision** follows R17.1 to R17.15 literally: horizontal move and resolve, vertical move and resolve. Resolution scans the cells that an edge crosses: the first pixel, every 16 pixels and the last. The hitbox size is read from the Player's Sprite_Definition, and a scan makes one lookup per 16 pixels of the edge plus one for the last pixel, so a hitbox 16 pixels or less across (such as the 10×24 template hero) needs at most 2 lookups on a width and 3 on a height. A step makes at most 5 lookups in all: 3 on the column of the leading edge and 2 on a row of the hitbox, or 2 on the support row and 2 on the landing or ceiling row (measured worst path, `engine/docs/cpu-budget.md`). A taller hitbox adds one lookup per 16 pixels of height and a wider one one per 16 pixels of width. Platform, Drop_Through, ladder Ladder_Top and corner-landing rules are implemented as flags on the lookup result.

**Entities** use a smaller routine, `entity_move_solid()`, with the same lookup. Enemies with the Solid_Collision_Flag use it and others skip it (R24.7). The box of an Enemy, Boss, Item or projectile is the hitbox of its Sprite_Definition (R3.15), mirrored about the object's position when it faces left; the Player's is the Player_Hitbox, the hitbox of the Sprite_Definition that `player_sprite` names. Enemies ignore ladder Metatiles (R24.22). A grounded Enemy falls with its own gravity and terminal fall velocity (R24.21).

### 5.3 Dynamic Metatiles: Ability_Gates and Arena_Hazard (D9, R39.5, R35.5, R35.6)

The Room map is read-only ROM, but gates open and hazards change tiles. The design keeps the lookup cheap:

1. The Build_Tool finds every Metatile position that a gate or an Arena_Hazard Hazard_Marker can change. It gives each affected Metatile a **twin** table entry with the same graphics and collision plus the `dynamic` bit. The map stores the twin at those positions.
2. The Collision_System and Streaming check the `dynamic` bit. Only then do they consult the Room's **override list**: up to 4 rectangles per Room, each `(x, y, w, h, replacement_index, condition)`, 7 bytes, 28 bytes of RAM. The condition is "Ability N held" for gates and "timer active" for hazards.
3. On a state change the Engine updates the override list and queues a re-stream of the affected rectangle.
4. The twin entries count against the 256 Metatile_Table entries (R6.2). The Limit_Report prints the twin count.
5. Unloading a Room clears the override list, so the Room reloads with its original map (R35.7).

`MAX_OVERRIDES_PER_ROOM = 4` is a new Engine_Limit. See §11, item 7.

### 5.4 Player state machine (R22)

- `player_state` is one byte. `player_flags` holds facing, attacking and invincible bits.
- States: GROUNDED, AIRBORNE, 2 reserved, CLIMBING, 4 reserved, KNOCKED_BACK, DEAD, FROZEN, IN_TRANSITION, GRAPPLING, SLIDING (R22.2). SLIDING takes the next free id and the bit matrix below grows by one row and column. Detailed sub-states (idle, walking, landing) are animation values derived from the main state and the flags, not additional State_Bytes.
- A `switch` on `player_state` runs the input response and the state update. The State_Transition_Table is a document (`docs/player-states.md`) and also a machine-readable table in `test_harness/` used by the invariant check R22.11.
- A transition request goes through `request_state(new)`, which looks up the bit matrix (one row and column per state) in ROM. A blocked request leaves the state unchanged (R22.7). The Blocked_Transitions of R22.4 include the attack while SLIDING, the slide while AIRBORNE, CLIMBING or attacking, and every input-driven transition out of KNOCKED_BACK, DEAD, FROZEN and IN_TRANSITION (R18.15). At most one transition is applied per Physics_Step (R22.6).

**Physics_Step order** (R17.1):

```
read input
horizontal: accelerate -> move -> resolve (solid, and ladder side effects)
vertical:   jump start -> gravity -> terminal clamp -> move -> resolve
state update: state transition, hazard contact, timers (Coyote, Jump_Buffer, Drop_Through, Knockback)
```

**Slide (R18.12 to R18.16).** The Ability effect `slide` starts SLIDING when down, a horizontal direction and a new B press arrive while GROUNDED and running; down alone with B is an attack (R18.12). A slide lasts `duration` frames (8 to 32, default 16) in the held direction, gives no invincibility, and applies contact damage, hazards and Knockback as normal. While SLIDING the Collision_System uses a 10×12 Player_Hitbox with its bottom edge on the bottom edge of the standing 10×24 hitbox, so a slide passes a one-Metatile gap (R18.13). The Camera and the Doorway and Door tests keep using the standing Player_Hitbox position. When the duration ends under a solid Metatile where the standing hitbox does not fit, the slide continues until it fits; a slide stopped by a wall leaves the Player low, and only a slide in the other direction is accepted (R18.14). A slide off a ledge switches to AIRBORNE (R18.15). The Build_Tool rejects a Room passage lower than the standing hitbox and longer than the slide distance (R18.16).

The Ability effects (extra jumps, the slide, the key item with no parameters (R39.15); the wall grab and wall leap effect id is reserved) are `switch` cases on the Ability_Effect_Archetype index in the Ability table. Each is a fixed C function in the fixed bank. Custom Ability effects go through hooks (R7.11).

### 5.15 Player movement, damage and ladders (R16 to R20)

**Ground and air movement (R16).**

- One helper, `approach(v, target, step)`, moves a velocity toward a target without passing it. Ground acceleration, deceleration and air acceleration all use it, which gives R16.2 to R16.5. When `step` is at or above the target speed, the result is the target in one call.
- A jump sets vertical velocity to `-Initial_Jump_Velocity`. While the velocity is upward and jump is not held, the gravity step uses `Gravity × Release_Gravity_Multiplier`. The Build_Tool stores that product as a ready-made 8.8 constant (R16.7).
- The downward velocity is clamped to the terminal fall velocity after gravity and before the move (R16.8, R17.2).
- **Coyote_Time** and **Jump_Buffer** are two one-byte down-counters. Coyote is loaded when ground support is lost without a jump, Drop_Through or Knockback. It is zeroed when a jump starts or the Player lands. A loss caused by a running Drop_Through loads none. Coyote_Time N allows a jump in the N steps after the loss step, not in it, and a press in the loss step is kept by the Jump_Buffer (R16.10 to R16.13). Jump_Buffer is loaded by a press that cannot execute, cleared when it starts a jump or expires, and never loaded when the configured value is 0 (R16.14, R16.15). A remembered press also jumps during Coyote_Time, which counts as standing, and a press in the landing step is remembered when the Jump_Buffer is 1 or more. A remembered press that lands on a platform with down held and no solid below starts Drop_Through.
- Landing starts a landing-animation counter that counts the landing step as its first step; a jump or a fall ends it early. Down plus jump on a solid Metatile jumps. Down plus jump on a Platform_Metatile with no solid below starts Drop_Through (R16.9, R16.16, R17.14).
- Properties P8 and P9 test these invariants.

**Ability movement (R18).**

- Extra airborne jumps: a counter loaded with the Ability's count on landing or on grabbing a ladder. Each extra jump uses the Ability's jump velocity or, when omitted, `Initial_Jump_Velocity` (R18.1, R18.2).
- (Removed: wall grab and wall leap were dropped from the project.) The Ability effect id that followed extra jumps is reserved, so the ids after it do not move.

**Damage, Knockback and hazards (R19).**

- One function, `damage_player(amount, source_x)`, serves Enemy contact, melee hits, projectiles and hazards. When invincibility is not active it reduces Health, loads the invincibility counter and the Knockback counter, and sets the horizontal velocity away from `source_x`. The tie-break on equal centers follows R19.1. Health at zero takes the death path (R40.2) with no Knockback (R19.1, R19.2).
- During Knockback, horizontal input and jump presses are ignored while gravity and collision continue (R19.3). The Build_Tool rejects a Knockback duration above the invincibility duration (R19.4).
- Hazard contact is tested in the state-update phase of the Physics_Step. The overlapped hazard Metatiles form a contiguous column span, so the source X is the center of that span, which equals the mean center of R19.6. The same tie-break applies. Invincibility blocks hazard damage and Knockback (R19.5 to R19.8).
- A Bottomless_Pit is detected when the hitbox top edge passes the bottom of the Room and no down Doorway region overlaps. It sets Health to zero regardless of invincibility and applies no Knockback (R19.9). The developer guide states the hazard and pit rules (R19.10).

**Ladders (R20).**

- Ladder Metatiles block nothing except the Ladder_Top rule: while the Player is not climbing, a Ladder_Top acts as a Platform_Metatile without Drop_Through (R20.1). The `props` byte marks a ladder; the Ladder_Top test is the Metatile above.
- Entering the climbing state from a Ladder_Top (down, R20.2) or from the ground or air (up inside a ladder column, R20.3) zeroes velocity, centers the hitbox on the column, and restores extra jumps.
- Climbing disables gravity and attacks, moves by the climb speeds, and resolves vertical movement against solid Metatiles. It exits to GROUNDED at a Ladder_Top or a solid floor, to AIRBORNE on jump (zero velocity, no impulse) or when no ladder Metatile remains under the hitbox, and to KNOCKED_BACK on damage (R20.4 to R20.9). P10 checks the centering.

**Swimming and breath (R21).** (Removed: swimming and breath were dropped from the project.)
### 5.19 Camera, Doorways and transition rules (R10, R11, R14)

- **Camera.** Non_Scrolling Rooms use a fixed Camera. Scrolling Rooms move on the Scroll_Axis only. The Camera keeps the horizontal centre of the standing Player_Hitbox at pixel 128 on a horizontal Scroll_Axis (R10.13), or its vertical centre at the centre of the 208-scanline Playfield (below the HUD_Band, not the full 240-scanline screen) on a vertical Scroll_Axis (R10.14). It uses the Player_Position, not the smaller hitbox of a slide. It clamps at 0 and at `extent − one screen`, and moves at most 16 pixels per frame. Where the Camera is clamped the Player can walk to the Room edge, so the Build_Tool warns when the outermost Metatile column at either end of a Room, or the bottom Metatile row, is passable outside a Doorway (R10.23); displays hide up to 8 pixels at the sides and 16 at the bottom. The Player keeps moving to the Room edge or a Doorway when the Camera is clamped (R10.12 to R10.17).
- **Environments and key items (R10.26, R39.15, R6.3).** The Ability_Mask has 16 bits (Ability_ID 0 to 15), shared by Abilities, key items and the Abilities of Special_Items; the Engine reserves no id (the Reference_Game keeps some reserved). A key item is an Ability with the effect `key`; the Player collects its Item, the bit is set and kept by a death, Checkpoint, Continue and save. An Area (`areas.yaml`) or a Room (Tiled_Map override) may carry an `environment`. A `drain` environment takes `amount` Health every `interval` frames from the Physics_Step while the Ability_Mask lacks the key item. It flashes the Player, plays the damage sound, and does nothing during a Message_Screen, Room_Transition, the title or FROZEN. A `dark` environment makes the Room use the dimmed palette set (`dark_palette`) until the key item is held. The Fade_Transition and the Area_Intro use the Room's own palette. A loss to zero Health is a normal death (R51.10).
- **Mirroring.** Horizontal Rooms set vertical mirroring and vertical Rooms set horizontal mirroring through `$A000` (R10.18).
- **Doorway trigger.** Each frame the Physics_Step end tests the hitbox against the Doorway regions of the Room. Each region is 8 pixels deep and flush with its Room edge, and the Build_Tool warns otherwise (R11.21), so a transition starts when the hitbox overlaps the region and the Player moves in its direction, with the Player at most 8 pixels from the Room edge. The test is skipped during a Room_Transition, while a Boss seal is on, and while a locked gate guards the Doorway (R11.4, R11.5, R11.10, R11.11).
- **Door trigger.** A Door is a rectangle of 16 to 64 pixels per side anywhere in a Room (R11.22). The Physics_Step end tests it when the up button is newly pressed, the Player is grounded, the horizontal center of the hitbox lies inside the region and the hitbox overlaps it vertically. The test is skipped during a Room_Transition, while a Boss seal is on and while the Player is frozen (R11.23, R11.24). A locked gate plays the blocked sound only and shows no message (R11.25). The Build_Tool rejects a Door on a ladder or a solid Metatile so that up keeps its climbing use (R11.28). Every Door starts a Fade_Transition without an Area_Intro when the Area stays the same (R13.6, R13.8).
- **Transition rules.** While a Room_Transition runs, the main loop calls only the transition routine. Enemies, Bosses, projectiles, gameplay timers, drop lifetimes and `Enemy_Random` are not updated, no damage is dealt, input and pause are ignored (R14.2 to R14.8). The audio update and the HUD split continue (R14.6). The Room exit hook fires before the first transition frame and the Room enter hook after the last (R14.1, R14.13). Area music starts when the Area changes (R14.14). The transition always completes inside the configured maximum duration (R14.9).
- **Room load.** Loading a Room reseeds `Enemy_Random` from the Room index, resets the flicker counter, arms every placement, creates the Boss and Placed_Items according to their flags, and clears the override list (R27.9, R30.13, R29.13, R32.4, R43.2).
- **Area change.** A different Area switches CHR banks and palettes without touching the displayed graphics, either at a Fade_Transition or at a Direct_Load (R10.5, R11.8).

**Drifting Metatiles (R54).** The drift code is assembled only under the build switch `-D DRIFT`, set when a Metatile of the project has a `drift`, so every ROM without a drift keeps its bytes. The tick runs inside the physics row of the frame budget. After the Player's or a grounded Enemy's own horizontal move, the drift velocity of the Metatile under its feet is applied as one extra move through the same Collision_System resolution, so nothing is pushed into a wall; a push into a Room edge behaves as walking into it. Flying Enemies, Projectiles, Items and Bosses are not moved. The push depends only on the tile, so the Save_Record does not change. The art for a stream is two Metatiles: the water is drawn in the bottom pixels of the empty Metatile above the drifting floor, and the water animation uses the Tile_Animation of task 13A.13.

### 5.23 Levitate (R57)
Decided in docs/spec-proposals/mage-game-engine-features.md (D6 to D8). A branch in the Physics_Step on the second airborne press, in the place of the extra jump (the `@extra` path of `physics.s`): a Player that holds the Ability and has spent every extra jump starts a hover while jump stays held. Three bytes (`ph_lev_ok`, `ph_lev_t`, `ph_lev_used`: allowed, frame counter, used this airtime); the vertical speed is held at 0, the horizontal control is the normal air control, and the hover ends on release, at 0, on landing, a hit or a Room_Transition; once per airtime. No Mana. The duration is `frames` of the Ability (1 to 255) and appears in the Physics_Report. Content symbol `LEVITATE` from an Ability of that effect. The three bytes come from the free RAM (built in task 28.8; the code is in bank 0 with the Physics_Step). The extra-jump bytes `ph_xmax` and `ph_xleft` are not yet written by the game ROM, so the D7 order is tested at the Physics_Step only (wiring deferred to task 29.2).

### 5.24 Lights and unlit rooms (R58)
Decided in docs/spec-proposals/mage-game-engine-features.md (D9 to D11). The Environment kind `unlit` is separate from `dark` (whole-screen dimming by a palette set, which is unchanged): the cells of an unlit Room use background palette 2 as the Dim_Palette, and a cell inside a Light goes back to its map palette. The Build_Tool does the dimming (task 28.4): every Metatile that an unlit Room uses, Metatile 0 included, gets a dim twin (a Metatile_Table entry with the same Tiles, collision and props and palette 2, name suffix `#unlit`, no dynamic bit; the twins come after the gate twins of 5.3 and count against the 256 entries), and the Room's map stores the twins, so the Streaming builders draw the Room dim with no Engine change and no cycles; a map that uses palette 2 or 3 is a Config_Error (palette 3 is the HUD's, 5.10). A list of up to 3 Lights (cell column, cell row, radius, previous cell) is built each frame from the Player and the live projectiles. When a Light crosses a cell boundary, the attribute bytes of the cells that enter or leave are rebuilt through `attr_calc` and the override list, the path of `gate_patch` (5.3), and queued through the generic PPU buffer at most `max_bytes_per_frame` at a time (an attribute byte costs 7 queue units; a scrolling column leaves 40 of 80); the Streaming builders read the Light list so a column or row that scrolls in is built lit or dim. A worn light is a utility Special_Item with `light_frames`. Built in task 28.5: while an Enemy is live, `light_frame` builds no attribute byte on the frames that run the spawn scan or the despawn test (every other frame), so a Light can trail a fast shot and catches up (R58.4); a Transition_Scroll Doorway waits until the lit cells are dim before the slide starts (0 frames with nothing lit, about 6 with three radius-2 Lights); a Room load clears the Player's Light. Content symbol `LIGHTS` from the kind `unlit` or any `light_radius`. Costs to measure in tasks 28.2, 28.5 and 28.10: cycles per rebuilt byte, the worst frame with three Lights, the new RAM, and the bank each routine lands in (bank 7 has 4,274 bytes free, bank 6 1,217).
