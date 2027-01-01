; Physics_Step of the Player (tasks 8.2 and 8.3; R16.1 to R16.21, R17.1 to R17.17; design 5.1, 5.2, 5.4, 5.15). Documented in engine/docs/asm-routines.md.
;
;   void __fastcall__ physics_step(unsigned char pad)      A = the buttons held this frame (frame.h pad_read bits)
;
; The step runs in the order of R17.1: input, the horizontal axis (move, then resolve), the vertical axis (jump start, Gravity, terminal limit, move,
; then resolve), and the state update. It is the only code that touches the Player_Position (design 5.1). The code is in code bank 0 (the $8000
; window, DR5); the caller reaches it through the bank trampoline (physics.h). It calls the Collision_System (`col_find`, collide.s, fixed bank).
;
; What is here and what the next tasks add:
;   - 8.2: a jump starts on a new A press while standing; Gravity, the released-jump Gravity and the terminal fall velocity; Drop_Through; the collision
;     rules of R17.7 to R17.15.
;   - 8.3: the horizontal velocity approaches its target by the ground acceleration, the ground deceleration or the air acceleration (`approach`, R16.2 to
;     R16.5; the default values make it instant, R15.6); Coyote_Time (R16.10 to R16.13, R16.17); Jump_Buffer (R16.14, R16.15, R16.18); the landing counter
;     (R16.9). They are three counters and an event byte (`_ph_ev`) that the vertical phase sets and the state update (R17.1) turns into counter loads.
;   - 8.4: the State_Byte, the state machine, the pause, the controller read.
;   - 8.5: extra airborne jumps (a new press in the air with `ph_xleft` above 0 starts one: `ph_start_extra`, R18.1, R18.2); `damage_player` (Health, Knockback away from
;     the source, the Knockback timer and the state KNOCKED_BACK, invincibility, death at 0 Health: R19.1 to R19.3); the state update runs the invincibility counter
;     and the Knockback timer down and ends KNOCKED_BACK in the step in which the timer reaches 0. Hazards and the Bottomless_Pit are task 18.2.
;
; Counters. Each is "steps left": a load of N means the next N steps still count. The state update runs them down by one first and then loads the ones that
; this step's events call for, so a counter loaded in a step is not reduced in the same step. Coyote_Time is loaded when support is lost without a jump or a
; Drop_Through (EV_LOST); it is zeroed by a jump and by a landing. Jump_Buffer is loaded by a new press that nothing used (EV_PRESS stays set); it is zeroed
; by a jump or a Drop_Through. A jump needs a press now or a remembered one, and ground support or Coyote_Time. The landing counter is loaded with the
; landing frames on the landing step (the step counts as the first) and is zeroed by a jump or a loss of support. A count of 0 loads nothing.
;
; Position. Each axis is three bytes: the fraction (1/256 pixel), then the signed 16 bit pixel part, low byte first. `position += velocity` is a 24 bit
; add with the velocity sign extended: it rounds toward negative infinity (design 5.1). Every Metatile test uses the pixel part only. The y axis follows
; the x axis in memory, so an index of 3 selects y; the same holds for the velocities (vx, then vy, index 2).
;
; The Player_Hitbox is (hbx, hby, hbw, hbh) from the position. Its last pixel columns and rows are x + hbx .. x + hbx + hbw - 1 and y + hby .. y + hby + hbh - 1.
; A Metatile test is a scan of the cells that a line of the hitbox crosses: the line is cut into steps of 16 pixels, ending on its last pixel, so a hitbox
; that overlaps a Metatile by one pixel (a corner) still tests that Metatile (R17.9). The scan returns a mask: bit 0 a solid cell, bit 1 a platform cell.
;
; Rules (R17):
;   Horizontal. The new position is clamped to the Room (the Player never leaves it sideways); then, if the Player moved, the column of the leading edge
;   is scanned over the rows of the hitbox. A solid cell puts the edge flush against it and zeroes the horizontal velocity (R17.8). Platforms are ignored (R17.13).
;   Vertical, standing. The row just below the hitbox is scanned. A solid cell, or a platform whose top row it is (and no Drop_Through running), supports the
;   Player. A new A press then starts a jump (solid below, or a platform and down not held), or Drop_Through (down held, a platform below and no solid, R17.14).
;   Without support the Player falls on this same frame.
;   Vertical, airborne. Gravity (the released-jump Gravity while moving up with A not held, except on the frame the jump starts, R16.7, R16.21), the terminal
;   limit, a limit of 16 pixels on the velocity (R17.6), the move, and then: moving down, the row of the new bottom pixel is scanned; a solid cell puts the
;   bottom flush on its top and marks the Player standing, with vy = 0 (R17.9); a platform does the same when the bottom edge was above the platform's top
;   before the move and no Drop_Through is running (R17.12). Moving up, the row of the new top pixel is scanned; a solid cell puts the top flush under it
;   and zeroes vy (R17.10); platforms are passed (R17.13).
;
; A pixel outside the Room is empty (collide.s). The Player is clamped sideways, not vertically: above the top of the Room it moves freely, and below
; the bottom it falls on (a Bottomless_Pit, R19.9, is task 18.2; a Doorway is task 9).
;
; Scratch: ptr1, ptr2, ptr3, tmp1 are col_find's. Here: tmp2 (axis of a scan, then the pixels of a platform landing), tmp3 (scan mask), tmp4 (y pixel before the
; move), ptr4 (scan position), sreg (scan extent, flush offset); tmp2 and tmp3 also hold the difference in `approach`. The routines are never called from the NMI or the IRQ.
.export _physics_step, ph_step_rts
.export _pad_read_stable, ph_pad_rts
.export _request_state, ph_applied
.export _ph_state, _ph_resume, _ph_gp_index, _ph_paused, ph_trans, ph_mask
.export _ph_x, _ph_y, _ph_vx, _ph_vy, _ph_flags, _ph_drop, _ph_prev, _ph_hbx, _ph_hby, _ph_hbw, _ph_hbh
.export _ph_coyote, _ph_buffer, _ph_land, _ph_ev
.export _ph_xleft, _ph_xmax, _ph_xvel
.export _ph_inv, _ph_kb, _ph_health, _damage_player, ph_damage
.ifdef SLIDE
.export _ph_slide_ok, _ph_slide_t, _ph_sby, _ph_sbh
.import _phys_cfg_slide_frames, _phys_cfg_slide_speed, _phys_cfg_slide_h
.endif
.import col_find, _mt_props
.ifdef LEVITATE
.export _ph_lev_ok, _ph_lev_charge, _ph_lev_full, ph_lev_hover      ; ph_lev_hover is a harness hook: the first instruction of a hovering step
.import _phys_cfg_lev_frames
.ifdef GAME_SOUNDS
.import gs_levitate                                 ; task 29.2 sounds: sound.inc (fixed bank)
.endif
.endif
.ifdef DRIFT
.export _ph_drift, _ph_adv, _ph_adv_on, ph_drift_step, ph_drift_rts              ; the last two are harness timing hooks: the entry of the drift step and its `rts`
.import _drift_lo, _drift_hi                        ; task 13B.6: the drift velocity of each Metatile (Fixed_Point_8_8, low and high byte arrays; 0 = none)
.endif
.ifdef GATES
.import col_ov_props, col_dyn_mask
.endif
.import _phys_cfg, _phys_cfg_drop, _phys_cfg_coyote, _phys_cfg_buffer, _phys_cfg_land
.import _phys_cfg_kbx, _phys_cfg_kby, _phys_cfg_kbframes, _phys_cfg_inv
.if .defined(FREEZE) .or .defined(LADDER)
.export ph_ec, ph_hbr1, ph_hbb1                      ; task 29.2 part C: freeze_a.s (code bank 7) reads them; ph_hbr1 and ph_hbb1 (and _ph_hbx, _ph_hby) must stay in this order; ladder_a.s too
.import _call_bank
.endif
; R65 (moving platforms): the solid-box hooks of the Player's collision (frz_any, ph_frz_call and the checks of each axis) serve the frozen Enemies (-D FREEZE) and the Platforms (-D PLATFORM)
.if .defined(FREEZE) .or .defined(PLATFORM)
SOLIDBOX = 1
.endif
.ifdef SOLIDBOX
.import _enemy_pool_size, _enemy_flags
.import frz_phys                                    ; freeze_a.s: the frozen Enemies as solid boxes of the Player's collision (R60.4)
.ifdef PLATFORM
.export ph_frz                                      ; R65: platform_a.s sets bit 6 (a Platform moved)
.endif
.endif
.ifdef LADDER
.export ph_pad                                      ; task 18.3: ladder_a.s (code bank 6) reads the buttons of the step
.import ld_step                                     ; ladder_a.s: the grab and the climb (R20.2 to R20.8)
.endif
.import incsp2
.include "sound_hook.inc"                           ; SOUND_EVENT (task 13.4 part D1): empty without -D SOUND_EVENTS
.include "hook_asm.inc"                             ; HOOK_ASM (task 13.6; moved unchanged from here): empty without -D HOOKS
.importzp sp, ptr1, ptr2, ptr4, tmp2, tmp3, tmp4, sreg
.importzp _stream_w

JOY1      = $4016
PAD_READS_MAX = 8                                   ; the most reads of the controller that one call makes (task 8.4)
PAD_RIGHT = $01
PAD_LEFT  = $02
PAD_DOWN  = $04
PAD_UP    = $08
PAD_START = $10
PAD_SELECT = $20
PAD_B     = $40
PAD_A     = $80
PH_STANDING    = $01                                ; Player_State_Flags (_ph_flags, R22.1); bits 2 and 3 are named in physics.h and are used by 8.5 and task 10
PH_FACING_LEFT = $02
PH_INVINCIBLE  = $08                                ; invincibility frames run (ph_inv above 0, R19.2); bit 2 is PH_ATTACKING (task 10)
PH_ATTACKING   = $04                                ; set by weapon.s during an attack (task 13A.9 reads it: no slide starts during an attack)
PH_HOVER       = $10                                ; task 31.3 (R57): the Player hovers now (a bit of _ph_flags; under LEVITATE only)
; The Player_State set (R22.2, design 5.4). The value is the State_Byte. A new state is added at the end: give it the next number, raise ST_COUNT, add a
; row to ph_trans, a bit in the rows that may enter it, an entry to ph_mask, and a case to the switches of the step if it needs one (task 10.6: GRAPPLING = 9, added).
ST_GROUNDED      = 0
ST_AIRBORNE      = 1
ST_RESERVED_2    = 2                                ; reserved (the removed Crawl_State): no move enters it and no state is ever 2
ST_CLIMBING      = 3
ST_RESERVED_4    = 4                                ; reserved (the removed swim state): no move enters it and no state is ever 4
ST_KNOCKED_BACK  = 5
ST_DEAD          = 6
ST_FROZEN        = 7
ST_IN_TRANSITION = 8
ST_GRAPPLING     = 9                                ; the pull of the grapple (task 10.6, R23.39): grapple.s starts it and ends it
.ifdef SLIDE
ST_SLIDING       = 10                               ; the slide (task 13A.9): only a ROM whose project has an Ability with the `slide` effect (-D SLIDE) has this state
ST_COUNT         = 11
SLIDE_BIT        = (1<<ST_SLIDING)                  ; the SLIDING bit of a ph_trans row (0 without -D SLIDE, so the rows keep their bytes)
.else
ST_COUNT         = 10                               ; states in the set; the table rows are 16 bits, so up to 16 states fit without a change of layout
SLIDE_BIT        = 0
.endif
EV_JUMP   = $01                                     ; events of one step (_ph_ev)
EV_LOST   = $02                                     ; ground support lost without a jump or Drop_Through
EV_PRESS  = $04                                     ; a jump press that nothing has used (yet)
EV_LANDED = $08                                     ; the Player landed on a solid Metatile or a platform
EV_XJUMP  = $10                                     ; the jump of this step was an extra airborne jump (EV_JUMP is set as well, R18.1)
EV_KBEND  = $20                                     ; the Knockback timer ran out in this step (the state update ends KNOCKED_BACK, R19.3)
DMG_HIT    = 0                                      ; damage_player kinds (task 8.5): Enemy contact, an enemy projectile or a melee hit (R19.1)
DMG_HAZARD = 1                                      ; a hazard Metatile (R19.5); the caller gives the center of the overlapped span as the source (task 18.2)
DMG_KINDS  = 2                                      ; the number of kinds; task 18.2 adds the pit, which ignores invincibility and applies no Knockback
DAMAGE_NONE   = 0                                   ; damage_player results: nothing happened (invincible, no step runs in the state, a kind that is none, damage 0)
DAMAGE_HIT    = 1                                   ; Health was reduced and is above zero: Knockback and invincibility started
DAMAGE_KILLED = 2                                   ; Health reached zero: the state is DEAD, no Knockback
COL_SOLID    = 1
COL_PLATFORM = 2
COL_LADDER   = 4
COL_TYPE_MASK = 7
CFG_WALK = 0                                        ; byte offsets in phys_cfg (phys_cfg.c)
CFG_TERM = 2
CFG_GRAV = 4
CFG_JUMP = 6
CFG_REL  = 8
CFG_GACC = 10                                       ; ground acceleration, ground deceleration, air acceleration
CFG_GDEC = 12
CFG_AACC = 14

.segment "BSS"
.ifdef SOLIDBOX
ph_frz:     .res 1                                  ; task 29.2 part C: $80 when some Enemy is frozen in this step (frz_any), else 0: the quick test of every frozen-box check
.endif
_ph_x:      .res 3                                  ; fraction, pixel low, pixel high
_ph_y:      .res 3                                  ; (must follow ph_x)
_ph_vx:     .res 2                                  ; Fixed_Point_8_8, low byte first
_ph_vy:     .res 2                                  ; (must follow ph_vx)
_ph_flags:  .res 1
_ph_drop:   .res 1
_ph_prev:   .res 1
_ph_hbx:    .res 1
_ph_hby:    .res 1
_ph_hbw:    .res 1
_ph_hbh:    .res 1
_ph_coyote: .res 1                                  ; frames of Coyote_Time left (R16.10 to R16.13)
_ph_buffer: .res 1                                  ; frames of Jump_Buffer left (R16.14, R16.15)
_ph_land:   .res 1                                  ; frames of the landing animation left (R16.9)
_ph_ev:     .res 1                                  ; the events of the last step (EV_*); kept after the step so that tests and the state machine (8.4) can read them
_ph_xleft:  .res 1                                  ; extra airborne jumps still available in this flight (task 8.5, R18.1); refilled from ph_xmax while the Player stands
_ph_xmax:   .res 1                                  ; extra airborne jumps that the Player's Abilities grant (0 = none); written by the Ability code, which is not built yet (plan row "Player state")
_ph_xvel:   .res 2                                  ; the jump velocity of those extra jumps, Fixed_Point_8_8 and positive (upward); 0 = the Ability omits it: Initial_Jump_Velocity (R18.2)
_ph_inv:    .res 1                                  ; steps of invincibility left (task 8.5, R19.2): damage is ignored while it is above 0; PH_INVINCIBLE is set while it is
_ph_kb:     .res 1                                  ; steps of Player_Knockback left (R19.1, R19.3): the state KNOCKED_BACK ends on the step in which it reaches 0
_ph_health: .res 1                                  ; the Player's Health, 0 to 255 (plan row "Player state"); damage_player reduces it, the pick-up code of task 10 raises it
_ph_state:  .res 1                                  ; the State_Byte of the Player (ST_*, task 8.4, R22.1); 0 = GROUNDED at power on
_ph_resume: .res 1                                  ; the state a Player had when it became FROZEN: the state to leave FROZEN to (R22.10)
_ph_gp_index: .res 1                                ; the index of the Grapple_Point that the pull goes to, in the Room's Grapple_Point list (task 10.6; written by grapple.s)
_ph_paused: .res 1                                  ; 1 while the game is paused (R22.13); the main loop reads it to hold everything else and to show the pause text
ph_raw:     .res 1                                  ; the buttons of this step as the caller gave them (ph_pad is the part that the state lets through)
ph_pad:     .res 1                                  ; the buttons of this step
ph_hbr1:    .res 1                                  ; hbx + hbw - 1: offset of the last pixel column
ph_hbb1:    .res 1                                  ; hby + hbh - 1: offset of the last pixel row
ph_ec:      .res 2                                  ; the fixed coordinate of a scan
.ifdef SLIDE
_ph_slide_ok: .res 1                                ; task 13A.9: non-zero while the Player holds the slide Ability (the Ability code writes it; the tour and playtest loops from the Starting_State)
_ph_slide_t:  .res 1                                ; steps of the timed part of the slide left (loaded with the Ability's frames; 0: the slide goes on only while the Player cannot stand)
_ph_sby:      .res 1                                ; the standing hby while the hitbox is low
_ph_sbh:      .res 1                                ; the standing hbh while the hitbox is low; 0 = the hitbox is the standing one
.endif
.ifdef LEVITATE
_ph_lev_ok:   .res 1                                ; task 28.8: non-zero while the Player holds the levitate Ability (game.c each frame; the tour and playtest loops from the Starting_State)
_ph_lev_charge: .res 1                              ; task 31.3 (R57): the Levitate_Charge in frames, 0 to LEVITATE_FRAMES; the hover flag is PH_HOVER in _ph_flags
.endif
.ifdef DRIFT
_ph_adv:      .res 2                                ; task 13B.6: the drift velocity of the Metatile the Player last stood on (Fixed_Point_8_8)
_ph_adv_on:   .res 1                                ; 1 from a jump to the landing: the Player keeps that velocity in the air
_ph_drift:    .res 1                                ; task 13B.6: the drift of the Metatile under the Player in this step: 0 none, 1 right, 2 left (the Doorway test of world.s counts it as walking)
.endif

.segment "BANK0"

; ---- The controller read (task 8.4, R22.12). A DMC sample fetch that lands inside the eight reads of $4016 repeats one read and shifts the bits (the
; "DMC DMA" fault of the NES), so one read is not trusted. The routine reads the whole controller again and again until two consecutive reads are equal and
; returns that value. With a clean bus that is two reads (about 310 cycles). A fault that changes one read costs one more. The loop stops after
; PAD_READS_MAX reads in all and returns the last one, so a controller that never settles cannot hold the frame.
;   unsigned char pad_read_stable(void)      A = buttons (A $80, B $40, Select $20, Start $10, Up $08, Down $04, Left $02, Right $01), X = 0
; Never called from the NMI or the IRQ. Scratch: tmp2 (the previous read), tmp3 (the bits being shifted in), Y.
_pad_read_stable:
    jsr ph_pad_once
    sta tmp2
    ldy #(PAD_READS_MAX - 1)                        ; reads still allowed after the first
@again:
    jsr ph_pad_once
    cmp tmp2
    beq @done                                       ; two equal reads in a row
    sta tmp2
    dey
    bne @again
@done:
    ldx #0
ph_pad_rts:                                         ; harness timing hook: the rts below
    rts

; One read of controller 1: strobe, then eight reads of bit 0 of $4016, the first one being A. Out: A. Clobbers tmp3; keeps X and Y. The byte starts as 1:
; that marker bit reaches the carry with the eighth `rol`, which ends the loop without a counter.
ph_pad_once:
    lda #1
    sta JOY1
    sta tmp3
    lsr a
    sta JOY1                                        ; strobe off: the shift register now returns A first
@bit:
    lda JOY1
    lsr a                                           ; bit 0 into carry
    rol tmp3
    bcc @bit                                        ; (carry stays clear until the marker bit comes out)
    lda tmp3
    rts

; ---- The step. A = pad.
_physics_step:
    sta ph_raw
    ldx #0                                          ; the switch on the State_Byte (design 5.4, R31.18): X = 1 when the Player is held (dead, frozen or in a
    lda _ph_state                                   ; Room_Transition: no Physics_Step, no input, nothing changes: R22.9, R14.2, R14.3), else 0
    cmp #ST_DEAD
    beq @held
    cmp #ST_FROZEN
    beq @held
    cmp #ST_IN_TRANSITION
    bne @play
@held:
.ifdef LEVITATE
    lda _ph_flags                                   ; task 28.8: a Room_Transition (or death, or a freeze) ends the hover and keeps the charge (R57.4)
    and #<~PH_HOVER
    sta _ph_flags
.endif
    inx
@play:
    lda _ph_prev                                    ; Start pressed (held now, not before): pause or resume (R22.13, R14.7)
    eor #$FF
    and ph_raw
    and #PAD_START
    beq @no_start
    lda _ph_paused
    bne @resume
    cpx #0
    bne @idle_j                                     ; Start does not pause a held Player (not "normal play")
    inc _ph_paused                                  ; pause: no Physics_Step in this frame or in the frames that follow
    bne @idle_j
@resume:
    lda #0                                          ; resume: the first Physics_Step is in the following frame
    sta _ph_paused
    beq @idle_j
@no_start:
    lda _ph_paused
    bne @idle_j
    cpx #0
    beq @run
@idle_j:
    jmp @idle
@run:
    ldx _ph_state                                   ; the part of the buttons that the state lets through (R19.3, R18.9, R20.4, R22.4)
    lda ph_raw
    and ph_mask,x
    sta ph_pad
    cpx #ST_GRAPPLING                               ; GRAPPLING (task 10.6): no input, no ground check, no gravity; the pull velocity moves the Player
    bne @walk
    jsr ph_pull
    jmp @drop
@walk:
.ifdef SLIDE
    jsr ph_slide_start                              ; task 13A.9: Down, a direction and a new B press start a slide (or slide back), before the edges are derived
.endif
    lda _ph_hbx                                     ; 1. input: the pad is the argument; derive the hitbox edges
    clc
    adc _ph_hbw
    sec
    sbc #1
    sta ph_hbr1
    lda _ph_hby
    clc
    adc _ph_hbh
    sec
    sbc #1
    sta ph_hbb1
.ifdef LADDER
    jsr ph_ladder                                   ; task 18.3: the grab and the climb (ladder_a.s); carry set: the ladder did the step
    bcc @no_ladder
    jmp @drop
@no_ladder:
.endif
.ifdef SOLIDBOX
    jsr frz_any                                     ; task 29.2 part C: is any Enemy frozen (a frozen Enemy is solid for the Player, R60.4)
    sta ph_frz
.endif
    jsr ph_horizontal                               ; 2. horizontal move and resolve
    jsr ph_vertical                                 ; 3. vertical move and resolve
.ifdef DRIFT
    jsr ph_drift_step                               ; task 13B.6: the Metatile under the feet carries the Player (after both own moves)
.endif
@drop:
    lda _ph_drop                                    ; 4. state update: Drop_Through timer
    beq @no_drop
    dec _ph_drop
@no_drop:
    lda _ph_coyote                                  ; the counters run down by one, then this step's events load them (so a value loaded now
    beq @c_done                                     ; is the number of later steps in which it still counts)
    dec _ph_coyote
@c_done:
    lda _ph_buffer
    beq @b_done
    dec _ph_buffer
@b_done:
    lda _ph_land
    beq @l_done
    dec _ph_land
@l_done:
    lda _ph_inv                                     ; invincibility runs down; the flag follows the counter (R19.2)
    beq @i_done
    dec _ph_inv
    bne @i_done
    lda _ph_flags
    and #<~PH_INVINCIBLE
    sta _ph_flags
@i_done:
    lda _ph_kb                                      ; the Knockback timer runs down; the step in which it reaches 0 ends the state (below)
    beq @k_done
    dec _ph_kb
    bne @k_done
    lda _ph_ev
    ora #EV_KBEND
    sta _ph_ev
@k_done:
    lda _ph_ev
    and #EV_LOST
    beq @no_lost
    lda _phys_cfg_coyote                            ; support lost without a jump or Drop_Through: Coyote_Time (0 stays 0, R16.13)
    sta _ph_coyote
@no_lost:
    lda _ph_ev
    and #EV_PRESS
    beq @no_press
    lda _phys_cfg_buffer                            ; a press that nothing used: remember it (0 remembers nothing, R16.15)
    sta _ph_buffer
@no_press:
    lda _ph_ev
    and #(EV_JUMP | EV_LOST)
    beq @no_leave
    lda #0                                          ; a jump or a fall ends the landing animation
    sta _ph_land
@no_leave:
    lda _ph_ev
    and #EV_LANDED
    beq @no_land
    lda #0                                          ; a landing: the animation runs, and Coyote_Time of the fall is spent
    sta _ph_coyote
    lda _phys_cfg_land
    sta _ph_land
@no_land:
    lda _ph_state                                   ; the state update (R22.6): the switch on the State_Byte; at most one request, so at most one transition
    cmp #ST_GROUNDED
    beq @s_grounded
    cmp #ST_AIRBORNE
    beq @s_airborne
.ifdef SLIDE
    cmp #ST_SLIDING
    bne @not_slide
    jsr ph_slide_update                             ; task 13A.9: the timer, the stand-up test and the fall
    jmp @idle
@not_slide:
.endif
    cmp #ST_KNOCKED_BACK                            ; the Knockback timer ran out: back to the ground or the air (R19.3); the other states change on a request only
    bne @idle
    lda _ph_ev
    and #EV_KBEND
    beq @idle
    lda _ph_flags
    and #PH_STANDING
    beq @k_air
    lda #ST_GROUNDED
    jmp @s_request
@k_air:
    lda #ST_AIRBORNE
    jmp @s_request
@s_airborne:
    lda _ph_flags                                   ; airborne and standing: land
    and #PH_STANDING
    beq @idle
    lda #ST_GROUNDED
    jmp @s_request
@s_grounded:
    lda _ph_flags                                   ; grounded and no ground support: fall
    and #PH_STANDING
    bne @idle
    lda #ST_AIRBORNE
@s_request:
    jsr ph_request
@idle:
    lda ph_raw                                      ; the buttons for the next press test (the raw ones: a button held through a Knockback is not a new press)
    sta _ph_prev
ph_step_rts:                                        ; harness timing hook: the rts below
    rts

; ---- request_state (task 8.4, R22.6, R22.7). In: A = the state that is asked for. Out: A = 1 and Z clear when the Player_State changed; A = 0 and Z set when
; the request was blocked: the table forbids the move, the Player is in that state already (not a transition), or A is not a state. A blocked request
; changes nothing. The move to FROZEN keeps the state it left in `_ph_resume`. The table is `ph_trans`: row = the old state, bit = the new state.
; Clobbers X and Y. Not for use from the NMI or the IRQ.
;   unsigned char __fastcall__ request_state(unsigned char new_state)
_request_state:
ph_request:
    cmp #ST_COUNT
    bcs ph_req_blocked
    pha
    lda _ph_state
    asl a
    tax                                             ; X = the offset of the row of the old state
    pla
    pha
    cmp #8
    bcc @low
    sbc #8                                          ; carry is set: the bit number in the high byte of the row
    tay
    lda ph_trans+1,x
    bcs @test                                       ; (always: the carry is still set)
@low:
    tay
    lda ph_trans,x
@test:
    and ph_bit,y
    beq ph_req_refused
ph_applied:                                         ; harness hook: a transition is applied here
    pla
    ldx _ph_state
    cmp #ST_FROZEN
    bne @store
    stx _ph_resume
@store:
    sta _ph_state
.ifdef SLIDE
    cmp #ST_SLIDING                                 ; task 13A.9: every move out of SLIDING, except to FROZEN (which resumes it), gives back the standing hitbox, bottom edge kept
    beq @kept
    cmp #ST_FROZEN
    beq @kept
    ldx _ph_sbh
    beq @kept
    lda _ph_sby
    sta _ph_hby
    stx _ph_hbh
    lda #0
    sta _ph_sbh
    sta _ph_slide_t
@kept:
.endif
    lda #1
    rts
ph_req_refused:
    pla
ph_req_blocked:
    lda #0
    rts

; ---- damage_player (task 8.5, R19.1 to R19.3; design 5.15). One function for every source that hurts the Player: Enemy contact, an enemy projectile, a melee hit
; (kind DMG_HIT) and a hazard Metatile (DMG_HAZARD). It is called between Physics_Steps, never inside one, and not from the NMI or the IRQ.
;   unsigned char __fastcall__ damage_player(unsigned char amount, unsigned char kind, int source_x)
;     amount    the damage, 1 to 255 (the Enemy's contact damage, the Enemy_Weapon's damage or the hazard damage)
;     kind      DMG_HIT or DMG_HAZARD; any other value is refused and does nothing
;     source_x  the horizontal center of the damage source in Room pixels (signed 16 bit): the center of the Enemy's box or the projectile, or the center of
;               the overlapped hazard span (R19.6); the Player's center is the position plus hbx plus hbw / 2 (rounded down)
;   Returns A = DAMAGE_NONE (0), DAMAGE_HIT (1) or DAMAGE_KILLED (2), X = 0.
; Nothing happens (DAMAGE_NONE) when: the amount is 0; the kind is not one of the two; the Player is DEAD, FROZEN or IN_TRANSITION (no Physics_Step runs in them and
; R14.5 allows no damage); or invincibility frames are running (R19.2, R19.7). Otherwise Health goes down by the amount.
;   Health stays above 0: the horizontal velocity becomes the Knockback velocity away from source_x (when the centers are equal the Player moves right if it
;   faces left and left otherwise, R19.1, R19.6), the vertical velocity becomes the Knockback velocity upward, the standing flag is cleared with no EV_LOST (so no
;   Coyote_Time starts, R16.11) and the landing animation ends (a fall ends it, R16.9). The invincibility counter and PH_INVINCIBLE are set (R19.2), the Knockback
;   timer is loaded and the state goes to KNOCKED_BACK through request_state, so that input is ignored (R19.3). A Knockback duration of 0 applies no Knockback
;   at all (no velocity change, the standing flag and the landing counter stay, no state request): Health goes down and the invincibility starts, nothing else.
;   Health reaches 0 (or the amount is more than the Health): Health = 0 and the state goes to DEAD (the death path of R40.2 is task 12's), with no Knockback and
;   no invincibility (R19.1, R19.8).
; The "Player damaged" hook event of R19.5 is task 13.6's. Scratch: ptr1, ptr2, tmp2, tmp3; clobbers X and Y.
_damage_player:
    sta ptr1                                        ; source_x arrives in A and X (the last argument of a __fastcall__ function)
    stx ptr1+1
    ldy #0
    lda (sp),y                                      ; kind (pushed last)
    sta tmp3
    iny
    lda (sp),y                                      ; amount
    sta tmp2
    jsr incsp2                                      ; the callee removes the two bytes (keeps A and X)
    jmp ph_damage
ph_dmg_none:                                        ; (the two exits are above the core, so that every branch to them is a short one)
    ldx #0
    lda #DAMAGE_NONE
    rts
ph_dmg_kill:
    lda #0
    sta _ph_health
    SOUND_EVENT AEV_DEATH                           ; the only way into DEAD (R46.1 death); a fatal hit plays no damage sound
    lda #ST_DEAD
    jsr ph_request
    HOOK_ASM 7, tmp2, #0                            ; task 13.6: player_damaged(amount, 0) then player_death, once per death, after the state is DEAD (decision 8)
    HOOK_ASM 8, #0, #0
    ldx #0
    lda #DAMAGE_KILLED
    rts
ph_damage:                                          ; the core: ptr1 = source_x, tmp2 = amount, tmp3 = kind (the probe and the assembly callers enter here)
    lda tmp3
    cmp #DMG_KINDS
    bcs ph_dmg_none
    lda tmp2
    beq ph_dmg_none
    lda _ph_state                                   ; no damage while no Physics_Step runs (held states)
    cmp #ST_DEAD
    beq ph_dmg_none
    cmp #ST_FROZEN
    beq ph_dmg_none
    cmp #ST_IN_TRANSITION
    beq ph_dmg_none
    lda _ph_inv
    bne ph_dmg_none
    lda _ph_health
    sec
    sbc tmp2
    bcc ph_dmg_kill                                       ; more damage than Health
    beq ph_dmg_kill
    sta _ph_health
    SOUND_EVENT AEV_DAMAGE                          ; R46.1 damage, every source (contact, shot, hazard); the registers are kept
    lda _ph_state                                   ; GRAPPLING: Health goes down, the invincibility starts, nothing else (no Knockback, no state change: the pull goes on)
    cmp #ST_GRAPPLING
    bne @not_pull
    jmp @inv
@not_pull:
.ifdef SLIDE
    cmp #ST_SLIDING                                 ; task 13A.9 (R18.12): Knockback as normal where the standing hitbox fits (the request below gives it back); under a low ceiling
    bne @not_slide                                  ; Health and the invincibility only, and the slide goes on (as GRAPPLING)
    lda ptr1                                        ; ph_can_stand uses col_find's ptr1 and tmp2: keep the source and the amount
    pha
    lda ptr1+1
    pha
    lda tmp2
    pha
    jsr ph_can_stand
    tax
    pla
    sta tmp2
    pla
    sta ptr1+1
    pla
    sta ptr1
    txa
    beq @not_slide
    lda _phys_cfg_inv
    sta _ph_inv
    beq @low_hit
    lda _ph_flags
    ora #PH_INVINCIBLE
    sta _ph_flags
@low_hit:
    jmp @hit
@not_slide:
.endif
    lda _phys_cfg_kbframes                          ; Knockback duration 0: no Knockback at all (no velocity, no standing flag change, no state request)
    bne @knock
    jmp @inv                                        ; only the invincibility below applies
@knock:
    lda _ph_x+1                                     ; the Player's horizontal center: x + hbx + hbw / 2
    clc
    adc _ph_hbx
    sta ptr2
    lda _ph_x+2
    adc #0
    sta ptr2+1
    lda _ph_hbw
    lsr a
    clc
    adc ptr2
    sta ptr2
    bcc @center
    inc ptr2+1
@center:
    lda ptr2                                        ; Player center against source_x
    cmp ptr1
    bne @differ
    lda ptr2+1
    cmp ptr1+1
    bne @differ
    lda _ph_flags                                   ; equal centers: away from the direction the Player faces (R19.1)
    and #PH_FACING_LEFT
    bne @right
    beq @left
@differ:
    lda ptr2
    cmp ptr1                                        ; signed 16 bit compare: Player center - source_x (the carry feeds the high bytes)
    lda ptr2+1
    sbc ptr1+1
    bvc @signed
    eor #$80
@signed:
    bmi @left_of_source                             ; Player center below source_x: the Player is left of the source
@right:
    lda _phys_cfg_kbx                               ; knocked to the right
    sta _ph_vx
    lda _phys_cfg_kbx+1
    sta _ph_vx+1
    jmp @vertical
@left_of_source:
@left:
    sec                                             ; knocked to the left
    lda #0
    sbc _phys_cfg_kbx
    sta _ph_vx
    lda #0
    sbc _phys_cfg_kbx+1
    sta _ph_vx+1
@vertical:
    sec                                             ; upward: minus the vertical Knockback velocity
    lda #0
    sbc _phys_cfg_kby
    sta _ph_vy
    lda #0
    sbc _phys_cfg_kby+1
    sta _ph_vy+1
    lda _ph_flags                                   ; off the ground without the "support lost" event: no Coyote_Time
    and #<~PH_STANDING
    sta _ph_flags
    lda #0
    sta _ph_land                                    ; the landing animation ends
@inv:
    lda _phys_cfg_inv                               ; invincibility (0 frames: none)
    sta _ph_inv
    beq @no_inv
    lda _ph_flags
    ora #PH_INVINCIBLE
    sta _ph_flags
@no_inv:
    lda _ph_state                                   ; (GRAPPLING keeps the frame count to arrival in ph_kb)
    cmp #ST_GRAPPLING
    beq @hit
    lda _phys_cfg_kbframes                          ; the Knockback timer and the state (0 frames: ph_kb stays 0, no request)
    sta _ph_kb
    beq @hit
    lda #ST_KNOCKED_BACK
    jsr ph_request
@hit:
    HOOK_ASM 7, tmp2, _ph_health                  ; task 13.6: player_damaged(amount, Health left), after Health went down and the invincibility started
    ldx #0
    lda #DAMAGE_HIT
    rts

; ---- The pull (task 10.6, R23.39; decision 5: a straight line, no Metatile test on the path). In GRAPPLING the step does nothing but add the velocity to the
; position: grapple.s sets ph_vx and ph_vy (the pull velocity) and ph_kb (the steps to arrival) when the pull starts, and snaps the Player to the landing at the end.
; The events of the step are cleared so that a stale landing or loss of support does not load a counter. The counters still run down in the state update.
ph_pull:
    lda #0
    sta _ph_ev
    tax
    tay
    jsr ph_addv
    ldx #3
    ldy #2
    jmp ph_addv
; ---- Horizontal axis. The velocity approaches the target (the walking speed in the held direction, or zero) by the ground acceleration, the ground
; deceleration or the air acceleration (R16.2 to R16.5, design 5.15). An acceleration at or above the walking speed reaches the target in one step.
ph_horizontal:
    lda _ph_state                                   ; a Knockback owns the horizontal velocity: input does not change it (R19.3); a wall still stops it
    cmp #ST_KNOCKED_BACK
.ifdef SLIDE
    bne @not_kb
    jmp ph_move_x
@not_kb:
    cmp #ST_SLIDING                                 ; task 13A.9: the slide owns it too: the slide speed in the facing direction every step (a wall still stops it)
    bne @input
    jmp ph_slide_vx
@input:
.else
    beq ph_move_x
.endif
    lda ph_pad
    and #(PAD_LEFT | PAD_RIGHT)
    cmp #PAD_RIGHT
    beq @right
    cmp #PAD_LEFT
    beq @left
    lda #0                                          ; neither, or both: the target is zero
    sta ph_ec
    sta ph_ec+1
    ldy #CFG_GDEC
    bne @pick
@right:
    lda _ph_flags
    and #<~PH_FACING_LEFT
    sta _ph_flags
    lda _phys_cfg+CFG_WALK
    sta ph_ec
    lda _phys_cfg+CFG_WALK+1
    sta ph_ec+1
    ldy #CFG_GACC
    bne @pick
@left:
    lda _ph_flags
    ora #PH_FACING_LEFT
    sta _ph_flags
    sec
    lda #0
    sbc _phys_cfg+CFG_WALK
    sta ph_ec
    lda #0
    sbc _phys_cfg+CFG_WALK+1
    sta ph_ec+1
    ldy #CFG_GACC
@pick:
    lda _ph_flags                                   ; in the air: the air acceleration, toward the target or toward zero
    and #PH_STANDING
    bne @approach
    ldy #CFG_AACC
.ifdef DRIFT
    lda _ph_adv_on                                  ; task 13B.6: after a jump from a drifting Metatile the target is the Player's own plus the drift velocity, until the landing
    beq @approach
    clc
    lda ph_ec
    adc _ph_adv
    sta ph_ec
    lda ph_ec+1
    adc _ph_adv+1
    sta ph_ec+1
.endif
@approach:
    jsr ph_approach_x
ph_move_x:
    ldx #0
    jsr ph_clamp16                                  ; at most 16 pixels a step (R17.6)
.ifdef SOLIDBOX
    lda _ph_x+1                                     ; the x pixel before the move, for the frozen boxes (tmp4 is not touched by the scan)
    sta tmp4
.endif
    ldx #0
    ldy #0
    jsr ph_addv
    jsr ph_room_clamp
    lda _ph_vx
    ora _ph_vx+1
    beq @done
    lda _ph_vx+1
    bmi @leftward
    ldx #0                                          ; moving right: the column of the last pixel
    lda ph_hbr1
    jsr ph_pixadd
    sta ph_ec
    sty ph_ec+1
    jsr ph_scan_col
    lda tmp3
    and #1
.ifdef SOLIDBOX
    beq @frz
.else
    beq @done
.endif
    lda ph_hbr1                                     ; solid: the last pixel column goes to the pixel before the Metatile
    sta sreg
    lda ph_ec
    ldy ph_ec+1
    ldx #0
    jsr ph_flush_lo
    jmp @stop
@leftward:
    ldx #0                                          ; moving left: the column of the first pixel
    lda _ph_hbx
    jsr ph_pixadd
    sta ph_ec
    sty ph_ec+1
    jsr ph_scan_col
    lda tmp3
    and #1
.ifdef SOLIDBOX
    beq @frz
.else
    beq @done
.endif
    lda _ph_hbx
    sta sreg
    lda ph_ec
    ldy ph_ec+1
    ldx #0
    jsr ph_flush_hi
@stop:
    lda #0
    sta _ph_vx
    sta _ph_vx+1
@done:
    rts
.ifdef SOLIDBOX
@frz:
    lda ph_frz                                      ; no solid Metatile: a frozen Enemy may stop the move (the position is then flush: stop)
    beq @done
    ldx tmp4
    lda #0
    jsr ph_frz_call
    bne @stop
    rts
.endif

.ifdef DRIFT
; ---- Drifting Metatiles (task 13B.6; R54.2 to R54.4). After the Player's own horizontal and vertical moves, a Player that stands on a Metatile with a drift is moved by the drift
; velocity as one more horizontal move through ph_move_x (the same clamp to the Room and the same stop at a solid Metatile as walking, so nothing is pushed into a wall; a clamp
; at the Room edge is walking into it). "Stands" is PH_STANDING (set by this step's vertical phase) and not climbing and no Drop_Through running; the Metatile is the one under
; the middle column of the hitbox (x + hbx + hbw / 2) in the pixel row under the hitbox. The Player's own velocity is kept: it is saved and put back. A slide is carried too (the
; hitbox of the step is the one in ph_hbr1 and ph_hbb1). ph_drift is 0, 1 (right) or 2 (left) after the step: the Doorway test of world.s counts it as walking in that direction.
ph_drift_step:
    lda #0
    sta _ph_drift
    lda _ph_state
    cmp #ST_CLIMBING
    bne :+
    jmp @out
:   lda _ph_flags
    and #PH_STANDING
    bne @stand
    lda _ph_ev                                      ; in the air: a jump (not an extra one) from the Metatile keeps its drift until the landing
    and #(EV_JUMP | EV_XJUMP)
    cmp #EV_JUMP
    bne @no_jump
    lda #1
    sta _ph_adv_on
@no_jump:
    jmp @out
@stand:
    lda #0
    sta _ph_adv_on                                  ; (_ph_adv is written below; a step that leaves early (a Drop_Through, a position outside the Room) has no jump after it)
    lda _ph_drop
    bne @out
    ldx #0
    lda _ph_hbx
    jsr ph_pixadd                                   ; the first pixel column of the hitbox
    sta ptr2
    sty ptr2+1
    lda _ph_hbw
    lsr a
    clc
    adc ptr2
    sta ptr2
    bcc @x_ok
    inc ptr2+1
@x_ok:
    jsr ph_below                                    ; the pixel row under the hitbox
    sta ptr1
    sty ptr1+1
    jsr col_find
    bcc :+
    jmp @out
:
    tay
    lda _drift_hi,y
    sta tmp3
    sta _ph_adv+1
    lda _drift_lo,y
    sta _ph_adv
    ora tmp3
    bne :+
    jmp @out
:
    lda tmp3
    bmi @left
    lda #1
    bne @set
@left:
    lda #2
@set:
    sta _ph_drift
    lda _ph_vx+1                                    ; keep the Player's own velocity
    pha
    lda _ph_vx
    pha
    lda tmp3                                        ; the drift is the velocity of the move (2026-12, task 30.7: stored directly, no copy through the stack)
    sta _ph_vx+1
    lda _ph_adv
    sta _ph_vx
    jsr ph_move_x
    pla
    sta _ph_vx
    pla
    sta _ph_vx+1
@out:
ph_drift_rts:                                       ; harness timing hook: the rts below
    rts
.endif
; ---- Vertical axis.
ph_vertical:
    lda #0
    sta _ph_ev
    lda _ph_prev                                    ; a press: held now, not before
    eor #$FF
    and ph_pad
    and #PAD_A
    beq @nopress
    lda #EV_PRESS
    sta _ph_ev
@nopress:
    lda _ph_flags
    and #PH_STANDING
    bne @standing
    lda _ph_coyote                                  ; airborne: Coyote_Time lets a press, or a remembered press, start a ground jump (R16.11)
    beq @extra
    lda _ph_ev
    and #EV_PRESS
    bne @coyote_jump
    ldx _ph_state                                   ; a remembered press starts no jump in a state that ignores the jump button (R18.9, R19.3)
    lda ph_mask,x
    and #PAD_A
    beq @to_air
    lda _ph_buffer
    beq @to_air
@coyote_jump:
    jsr ph_start_jump
    jmp @airborne
.ifdef LEVITATE
@extra:
    jsr ph_lev_step                                 ; task 28.8: the hover (R57.2 to R57.4): carry set = the Player hovers in this step (vy = 0, no gravity, no move)
    bcc @extra_jump
    rts
@extra_jump:
.else
@extra:
.endif
                                                    ; no Coyote_Time: a new press starts an extra airborne jump (R18.1) while one is left. Only a Player that
    lda _ph_ev                                      ; is grounded or airborne takes one (not climbing or knocked back: R20.7, R19.3); a held
    and #EV_PRESS                                   ; state or a masked press never gets here with a press. A remembered press (Jump_Buffer) is not used: an
    beq @to_air                                     ; extra jump needs a press of this step, and a press that finds none left is remembered for the landing
    lda _ph_xleft
    beq @to_air
    lda _ph_state
    cmp #(ST_AIRBORNE + 1)
    bcs @to_air
    jsr ph_start_extra
@to_air:
    jmp @airborne
.ifdef LEVITATE
@standing:
    lda _ph_flags                                   ; task 31.3: standing ends the hover (the charge is kept) and, in the state GROUNDED only, refills it by 1 per step (R57.8)
    and #<~PH_HOVER
    sta _ph_flags
    lda _ph_state
    bne @no_fill
    lda _ph_lev_charge
    cmp _phys_cfg_lev_frames
    bcs @no_fill
    inc _ph_lev_charge
@no_fill:
.else
@standing:
.endif
    lda _ph_xmax                                    ; a Player on the ground has all its extra airborne jumps (R18.1); they also come back on a landing, below,
    sta _ph_xleft                                   ; and on grabbing a ladder (R20.3, task 17 to 19)
    jsr ph_below                                    ; the row of pixels just under the hitbox
    sta ph_ec
    sty ph_ec+1
    jsr ph_scan_row
.ifdef SOLIDBOX
    lda ph_frz                                      ; a frozen Enemy whose top is the row below supports like a solid Metatile (bit 0 of tmp3)
    beq @no_frz_s
    lda tmp3
    and #1
    bne @no_frz_s
    lda #2
    jsr ph_frz_call
    beq @no_frz_s
    lda tmp3
    ora #1
    sta tmp3
@no_frz_s:
.endif
    lda tmp3
    and #1
    bne @supported                                  ; solid below
    lda tmp3
    and #2
    beq @lost                                       ; nothing below
    lda ph_ec                                       ; a platform supports only by its top row, and not during Drop_Through
    and #$0F
    bne @lost
.ifdef LADDER
    lda tmp3                                        ; task 18.3: a Ladder_Top supports during Drop_Through too (R20.1)
    and #4
    bne @supported
.endif
    lda _ph_drop
    bne @unsupported                                ; Drop_Through is running: the fall is not a lost support (no Coyote_Time)
@supported:
    lda _ph_ev                                      ; a press, or a remembered press (Jump_Buffer): a jump or a Drop_Through
    and #EV_PRESS
    bne @want
    ldx _ph_state                                   ; (a remembered press starts no jump in a state that ignores the jump button: R18.9, R19.3)
    lda ph_mask,x
    and #PAD_A
    beq @rest
    lda _ph_buffer
    beq @rest
@want:
    lda ph_pad
    and #PAD_DOWN
    beq @jump                                       ; no down: jump
.ifdef LADDER
    lda tmp3                                        ; task 18.3: down plus jump on a Ladder_Top is a jump, never a Drop_Through (R20.1)
    and #4
    bne @jump
.endif
    lda tmp3
    and #3
    cmp #2
    bne @jump                                       ; a solid Metatile below: down plus jump is a jump (R16.16)
    lda _phys_cfg_drop                              ; platform and no solid: Drop_Through, no jump (R17.14)
    sta _ph_drop
    lda _ph_ev                                      ; the press is used
    and #<~EV_PRESS
    sta _ph_ev
    lda #0
    sta _ph_buffer
    beq @unsupported
@jump:
    jsr ph_start_jump
    jmp @unsupported
@lost:
    lda _ph_ev                                      ; support lost without a jump or Drop_Through: Coyote_Time starts (R16.10, R16.11)
    ora #EV_LOST
    sta _ph_ev
@unsupported:
    lda _ph_flags
    and #<~PH_STANDING
    sta _ph_flags
    jmp @airborne
@rest:
    lda #0
    sta _ph_vy
    sta _ph_vy+1
    rts

@airborne:
    ldy #CFG_GRAV                                   ; Gravity, or the released-jump Gravity while moving up with A not held
    lda _ph_vy+1
    bpl @gadd
    lda _ph_ev
    and #EV_JUMP
    bne @gadd
    lda ph_pad
    and #PAD_A
    bne @gadd
    ldy #CFG_REL
@gadd:
    clc
    lda _ph_vy
    adc _phys_cfg,y
    sta _ph_vy
    lda _ph_vy+1
    adc _phys_cfg+1,y
    sta _ph_vy+1
    lda _ph_vy+1                                    ; the terminal fall velocity (R16.8, R17.2)
    bmi @tdone
    cmp _phys_cfg+CFG_TERM+1
    bcc @tdone
    bne @tclamp
    lda _ph_vy
    cmp _phys_cfg+CFG_TERM
    bcc @tdone
    beq @tdone
@tclamp:
    lda _phys_cfg+CFG_TERM
    sta _ph_vy
    lda _phys_cfg+CFG_TERM+1
    sta _ph_vy+1
@tdone:
    ldx #2
    jsr ph_clamp16
    lda _ph_y+1                                     ; the y pixel before the move, for the platform rule
    sta tmp4
    ldx #3
    ldy #2
    jsr ph_addv
    lda _ph_vy+1
    bmi @up
    ora _ph_vy
    beq @vdone                                      ; at the apex: no movement
    ldx #3                                          ; moving down: the row of the new bottom pixel
    lda ph_hbb1
    jsr ph_pixadd
    sta ph_ec
    sty ph_ec+1
    jsr ph_scan_row
    lda tmp3
    and #1
    bne @land
.ifdef SOLIDBOX
    lda ph_frz                                      ; a frozen Enemy below: the bottom is flush on its top (a landing)
    beq @no_frz_d
    ldx tmp4
    lda #1
    jsr ph_frz_call
    bne @landed
@no_frz_d:
.endif
    lda tmp3
    and #2
    beq @vdone
.ifdef LADDER
    lda tmp3                                        ; task 18.3: a Ladder_Top is not passed by a Drop_Through (R20.1)
    and #4
    bne @ladder_top
.endif
    lda _ph_drop
    bne @vdone                                      ; Drop_Through: platforms are passed (R17.15)
.ifdef LADDER
@ladder_top:
.endif
    lda _ph_y+1                                     ; pixels moved down this step
    sec
    sbc tmp4
    sta tmp2
    lda ph_ec                                       ; where the bottom pixel is in its Metatile row
    and #$0F
    cmp tmp2
    bcs @vdone                                      ; it was in this row before the move: the platform is not solid for this move (R17.12)
@land:
    lda ph_hbb1                                     ; bottom flush on the top of the Metatile (R17.9)
    sta sreg
    lda ph_ec
    ldy ph_ec+1
    ldx #3
    jsr ph_flush_lo
@landed:
    lda #0
    sta _ph_vy
    sta _ph_vy+1
    lda _ph_flags
    ora #PH_STANDING
    sta _ph_flags
    lda _ph_ev
    ora #EV_LANDED
    sta _ph_ev
    lda _ph_xmax                                    ; a landing restores the extra airborne jumps (R18.1)
    sta _ph_xleft
@vdone:
    rts
@up:
    ldx #3                                          ; moving up: the row of the new top pixel
    lda _ph_hby
    jsr ph_pixadd
    sta ph_ec
    sty ph_ec+1
    jsr ph_scan_row
    lda tmp3
    and #1
.ifdef SOLIDBOX
    beq @frz_up
.else
    beq @vdone
.endif
    lda _ph_hby                                     ; top flush under the Metatile (R17.10)
    sta sreg
    lda ph_ec
    ldy ph_ec+1
    ldx #3
    jsr ph_flush_hi
@up_stop:
    lda #0
    sta _ph_vy
    sta _ph_vy+1
    rts
.ifdef SOLIDBOX
@frz_up:
    lda ph_frz                                      ; no solid Metatile: a frozen Enemy above may stop the rise (the top is then flush under it)
    beq @vdone
    ldx tmp4
    lda #1
    jsr ph_frz_call
    bne @up_stop
    rts
.endif

; ---- Helpers.

; A jump starts: vy = -Initial_Jump_Velocity; the press, the Jump_Buffer and the Coyote_Time are used up (R16.6, R16.12, R16.15); the jump button counts as
; held on this frame (R16.21). The caller clears PH_STANDING when it was set.
ph_start_jump:
    lda _ph_ev
    and #<~EV_PRESS
    ora #EV_JUMP
    sta _ph_ev
    lda #0
    sta _ph_buffer
    sta _ph_coyote
    sec
    sbc _phys_cfg+CFG_JUMP
    sta _ph_vy
    lda #0
    sbc _phys_cfg+CFG_JUMP+1
    sta _ph_vy+1
    rts

; An extra airborne jump (task 8.5, R18.1, R18.2): the same as a jump (the press and the Jump_Buffer are used up, EV_JUMP is set, the jump button counts as
; held on this frame), one extra jump fewer, and the velocity of the Ability, or the Initial_Jump_Velocity when the Ability gives none (ph_xvel = 0).
ph_start_extra:
    dec _ph_xleft
    jsr ph_start_jump                               ; vy = -Initial_Jump_Velocity
    lda _ph_ev
    ora #EV_XJUMP
    sta _ph_ev
    lda _ph_xvel
    ora _ph_xvel+1
    beq @done
    sec
    lda #0
    sbc _ph_xvel
    sta _ph_vy
    lda #0
    sbc _ph_xvel+1
    sta _ph_vy+1
@done:
    rts

.ifdef LEVITATE
; The hover (task 28.8, task 31.3, R57.2 to R57.6). Called in an airborne step with no Coyote_Time, before the extra jump. Returns carry set when the Player hovers in this step (vy and the
; vertical move are done: the caller returns). It starts on a new press of this step, with the Ability, every extra jump spent (ph_xleft = 0) and the charge above 0; the press is used up.
; The hover runs while the jump button is held, the state is GROUNDED or AIRBORNE and the charge is above 0: it drains 1 per hovering step. Ending keeps the charge; with the charge 0 the
; step goes on at once (gravity). It may start again in the same airtime.
ph_lev_step:
    lda _ph_flags
    and #PH_HOVER
    bne ph_lev_run
    lda _ph_lev_ok
    beq ph_lev_no
    lda _ph_lev_charge
    beq ph_lev_no
    lda _ph_xleft
    bne ph_lev_no
    lda _ph_ev
    and #EV_PRESS
    beq ph_lev_no
    lda _ph_state
    cmp #ST_AIRBORNE                                ; a hover starts in the air only (R57.2), never in the state GROUNDED
    bne ph_lev_no
    lda _ph_ev                                      ; the press is used up (no Jump_Buffer for the landing)
    and #<~EV_PRESS
    sta _ph_ev
    lda _ph_flags
    ora #PH_HOVER
    sta _ph_flags
.ifdef GAME_SOUNDS
    jsr gs_levitate                                 ; task 29.2 sounds (R46.13): the event levitate at the start of a hover (ph_lev_step is followed by loads only: no register is needed)
.endif
ph_lev_run:
    lda _ph_state
    cmp #(ST_AIRBORNE + 1)
    bcs ph_lev_end                                  ; a hit (knockback) or any other state ends it
    lda ph_pad
    and #PAD_A
    beq ph_lev_end                                  ; released
    lda _ph_lev_charge
    beq ph_lev_end                                  ; empty: the Player falls in this step
ph_lev_hover:
    dec _ph_lev_charge
    lda #0
    sta _ph_vy
    sta _ph_vy+1
    sec
    rts
ph_lev_end:
    lda _ph_flags
    and #<~PH_HOVER
    sta _ph_flags
ph_lev_no:
    clc
    rts
; void ph_lev_full(void): the Levitate_Charge is full (a new game, a Continue, a respawn: R57.9).
_ph_lev_full:
    lda _phys_cfg_lev_frames
    sta _ph_lev_charge
    rts
.endif
; vx moves toward the target in ph_ec by the step phys_cfg[Y] without passing it (design 5.15 `approach`). Clobbers tmp2, tmp3.
ph_approach_x:
    sec
    lda ph_ec                                       ; diff = target - vx (both are within 16.0 pixels, so it fits 16 bits)
    sbc _ph_vx
    sta tmp2
    lda ph_ec+1
    sbc _ph_vx+1
    sta tmp3
    ora tmp2
    beq @done
    lda tmp3
    bmi @below
    lda _phys_cfg+1,y                               ; the target is above vx: the step reaches it when step >= diff
    cmp tmp3
    bcc @add
    bne @set
    lda _phys_cfg,y
    cmp tmp2
    bcs @set
@add:
    clc
    lda _ph_vx
    adc _phys_cfg,y
    sta _ph_vx
    lda _ph_vx+1
    adc _phys_cfg+1,y
    sta _ph_vx+1
@done:
    rts
@below:
    sec                                             ; the target is below vx: |diff|
    lda #0
    sbc tmp2
    sta tmp2
    lda #0
    sbc tmp3
    sta tmp3
    lda _phys_cfg+1,y
    cmp tmp3
    bcc @sub
    bne @set
    lda _phys_cfg,y
    cmp tmp2
    bcs @set
@sub:
    sec
    lda _ph_vx
    sbc _phys_cfg,y
    sta _ph_vx
    lda _ph_vx+1
    sbc _phys_cfg+1,y
    sta _ph_vx+1
    rts
@set:
    lda ph_ec
    sta _ph_vx
    lda ph_ec+1
    sta _ph_vx+1
    rts


; pixel part of an axis plus an 8 bit offset. In: X = 0 (x) or 3 (y), A = offset. Out: A = low, Y = high. Keeps X. The flags are not a result (no caller reads them;
; 2026-12: the carry goes into Y without pha/pla, 8 cycles a call less, for the landing on a belt of task 30.7)
ph_pixadd:
    clc
    adc _ph_x+1,x
    ldy _ph_x+2,x
    bcc :+
    iny
:   rts

; The y pixel just under the last row of the hitbox. Out: A = low, Y = high.
ph_below:
    ldx #3
    lda ph_hbb1
    jsr ph_pixadd
    clc
    adc #1
    bcc @n
    iny
@n:
    rts

; position (X = 0 or 3) += velocity (Y = 0 or 2), a 24 bit add with the velocity sign extended. Keeps X and Y. 2026-12 (task 30.7): the high byte moves by the carry
; and the sign alone (+1 for a positive velocity with a carry, -1 for a negative one without), about 17 cycles a call less; tmp2 is no longer used.
ph_addv:
    clc
    lda _ph_x,x
    adc _ph_vx,y
    sta _ph_x,x
    lda _ph_x+1,x
    adc _ph_vx+1,y
    sta _ph_x+1,x
    lda _ph_vx+1,y                                  ; the sign (lda keeps the carry)
    bmi @neg
    bcc @done
    inc _ph_x+2,x
@done:
    rts
@neg:
    bcs @done
    dec _ph_x+2,x
    rts

; limit a velocity (X = 0 for vx, 2 for vy) to -16.0 .. 16.0 pixels a frame (R17.6)
ph_clamp16:
    lda _ph_vx+1,x
    bmi @neg
    cmp #$10
    bcc @ok
    lda #0
    sta _ph_vx,x
    lda #$10
    sta _ph_vx+1,x
@ok:
    rts
@neg:
    cmp #$F0
    bcs @ok
    lda #0
    sta _ph_vx,x
    lda #$F0
    sta _ph_vx+1,x
    rts

; pixel = (V & $FFF0) - 1 - sreg, fraction 0, on the axis X. In: A = V low, Y = V high. V is the last pixel that overlapped: the Metatile row or column of
; it starts at V & $FFF0, so the last pixel of the hitbox goes to the pixel before it, and the position is that minus the offset of the last pixel.
ph_flush_lo:
    and #$F0
    clc
    sbc sreg
    sta _ph_x+1,x
    tya
    sbc #0
    sta _ph_x+2,x
    lda #0
    sta _ph_x,x
    rts

; pixel = (V & $FFF0) + 16 - sreg, fraction 0, on the axis X. In: A = V low, Y = V high. The first pixel of the hitbox goes to the pixel after the Metatile.
ph_flush_hi:
    and #$F0
    clc
    adc #16
    pha
    tya
    adc #0
    tay
    pla
    sec
    sbc sreg
    sta _ph_x+1,x
    tya
    sbc #0
    sta _ph_x+2,x
    lda #0
    sta _ph_x,x
    rts

; Keep the hitbox inside the Room sideways. A clamp zeroes vx.
ph_room_clamp:
    ldx #0
    lda _ph_hbx
    jsr ph_pixadd                                   ; the first pixel column
    tya
    bpl @right_edge
    sec                                             ; left of the Room: the first pixel column goes to 0
    lda #0
    sbc _ph_hbx
    sta _ph_x+1
    lda #0
    sbc #0
    sta _ph_x+2
    lda #0
    sta _ph_x
    sta _ph_vx
    sta _ph_vx+1
    rts
@right_edge:
    ldx #0
    lda ph_hbr1
    jsr ph_pixadd                                   ; the last pixel column
    sta tmp2
    sty tmp3
    lda _stream_w                                   ; the width of the Room in pixels (stream_w * 16) into ph_ec, inline (2026-12, task 30.7: the landing on a belt)
    asl a
    asl a
    asl a
    asl a
    sta ph_ec
    lda _stream_w
    lsr a
    lsr a
    lsr a
    lsr a
    sta sreg
    lda _stream_w+1
    asl a
    asl a
    asl a
    asl a
    ora sreg
    sta ph_ec+1
    cmp tmp3                                        ; the width's high byte against the column's
    bcc @clamp                                      ; below: past the edge
    bne @inside
    lda tmp2
    cmp ph_ec
    bcc @inside
@clamp:                                             ; at or past the right edge: the last pixel column goes to width * 16 - 1
    lda ph_hbr1
    sta sreg
    lda ph_ec
    ldy ph_ec+1
    ldx #0
    jsr ph_flush_lo
    lda #0
    sta _ph_vx
    sta _ph_vx+1
@inside:
    rts


.ifdef SOLIDBOX
.pushseg
.segment "LOWCODE"                                  ; task 18.3: moved to the fixed $E000 bank (code bank 0 is full); they only use _call_bank and the pool bytes
; ---- Frozen Enemies are solid for the Player (task 29.2 part C; R60.4; design 5.26). The work is frz_phys of freeze_a.s (code bank 7), through the bank trampoline; the checks below call it
; only when ph_frz says that some Enemy is frozen, so a step with none pays frz_any (about 60 cycles) and one test a check. docs/engineering-notes/task-29/29.2-freeze-platform.md.
; frz_any: A = $80 when some pool entry has EF_FROZEN, else 0. Clobbers X.
frz_any:
    ldx _enemy_pool_size
    lda #0
:   dex
    bmi :+
    ora _enemy_flags,x
    bpl :-                                          ; (bit 7 of enemy_flags is EF_FROZEN only: a set bit ends the loop)
:   and #$80
.ifdef PLATFORM
    bit ph_frz                                      ; R65: bit 6 of ph_frz is set by platform_update (platform_a.s) when a Platform moved in the last gameplay frame; this step's value replaces it
    bvc :+
    lda #$80
:
.endif
    rts
; ph_frz_call: A = mode (0 a move on x, 1 a move on y, 2 the row below the hitbox is ph_ec), X = the pixel low of that axis before the move. Out: A = 0 nothing, 1 a frozen box stopped the move and
; the position is flush against it (Z is set for 0). tmp3 and tmp4 are kept (the trampoline uses tmp1 to tmp4 and ptr4).
ph_frz_call:
    tay
    lda tmp3
    pha
    lda tmp4
    pha
    tya
.ifdef PLATFORM
    ldy #11                                         ; R65: freeze_a.s is in code bank 11 with platform_a.s
.else
    ldy #7
.endif
    sty tmp4
    ldy #<frz_phys
    sty ptr4
    ldy #>frz_phys
    sty ptr4+1
    jsr _call_bank
    tay
    pla
    sta tmp4
    pla
    sta tmp3
    tya
    rts
.popseg
.endif
.ifdef LADDER
.pushseg
.segment "CODE"                                 ; the fixed $C000 code area: code bank 0 is full (98 percent), and the $E000 bank of a game ROM with Bosses and belts overflowed by 64 bytes with them
                                                ; (2026-12); bank 0 stays mapped while the step runs, so these call ph_request
; ---- Ladders (task 18.3; R20; design 5.15). ladder_a.s (code bank 6) does the grab and the climb; it is called only while the Player climbs, or is grounded or airborne with up or
; down held, so another step pays two compares. Out: carry set when the ladder did the step (the caller skips the moves); a state change is requested here (at most one, R22.6).
ph_ladder:
    lda _ph_state
    cmp #ST_CLIMBING
    beq @call
    cmp #(ST_AIRBORNE + 1)                          ; GROUNDED or AIRBORNE only
    bcs @no
    lda ph_pad
    and #(PAD_UP | PAD_DOWN)
    beq @no
@call:
    lda #6
    sta tmp4
    lda #<ld_step
    sta ptr4
    lda #>ld_step
    sta ptr4+1
    jsr _call_bank
    cmp #2
    bcs @state
    cmp #1                                          ; 0: the usual step (carry clear); 1: done, no state change (carry set)
    rts
@state:
    tax
    lda ph_ld_state-2,x
    jsr ph_request
    sec
    rts
@no:
    clc
    rts
ph_ld_state: .byte ST_CLIMBING, ST_GROUNDED, ST_AIRBORNE
; The cell of a row scan is a ladder (A = COL_LADDER): a Ladder_Top (the cell above is not a ladder) of a row scan (tmp2 = 0) while the Player does not climb sets bits 1 and 2 of tmp3
; (a platform, and a Ladder_Top: no Drop_Through, R20.1). Above the Room the ladder goes on (no top). Keeps ptr2 (the x of the probe), ptr4, sreg, tmp2.
ph_ladder_top:
    lda tmp2
    bne @r
    lda _ph_state
    cmp #ST_CLIMBING
    beq @r
    lda ph_ec
    sec
    sbc #16
    sta ptr1
    lda ph_ec+1
    sbc #0
    sta ptr1+1
    jsr col_find
    bcs @r
    tay
    lda _mt_props,y
    and #COL_TYPE_MASK
    cmp #COL_LADDER
    beq @r
    lda tmp3
    ora #6
    sta tmp3
@r:
    rts
.popseg
.endif
; Scan a column of cells at x = ph_ec over the rows of the hitbox (the y pixels hby .. hby + hbh - 1).
ph_scan_col:
    ldx #3
    lda _ph_hby
    jsr ph_pixadd
    sta ptr4
    sty ptr4+1
    lda _ph_hbh
    sec
    sbc #1
    sta sreg
    lda #1
    sta tmp2
    jmp ph_scan

; Scan a row of cells at y = ph_ec over the columns of the hitbox (the x pixels hbx .. hbx + hbw - 1).
ph_scan_row:
    ldx #0
    lda _ph_hbx
    jsr ph_pixadd
    sta ptr4
    sty ptr4+1
    lda _ph_hbw
    sec
    sbc #1
    sta sreg
    lda #0
    sta tmp2
    ; falls into ph_scan

; Look up the cells along a line. In: ptr4 = first pixel along the line, sreg = extent (last pixel minus first, 0 to 255), tmp2 = 0 if the line runs along
; x (the fixed coordinate ph_ec is y) or 1 if it runs along y (ph_ec is x). Probes at the first pixel, then every 16 pixels, and at the last pixel.
; Out: tmp3 = mask, bit 0 a solid cell, bit 1 a platform cell. Pixels outside the Room are empty.
ph_scan:
    lda #0
    sta tmp3
@probe:
    lda tmp2
    bne @along_y
    lda ptr4
    sta ptr2
    lda ptr4+1
    sta ptr2+1
    lda ph_ec
    sta ptr1
    lda ph_ec+1
    sta ptr1+1
    jmp @look
@along_y:
    lda ptr4
    sta ptr1
    lda ptr4+1
    sta ptr1+1
    lda ph_ec
    sta ptr2
    lda ph_ec+1
    sta ptr2+1
@look:
    jsr col_find
    bcs @advance
    tay
    lda _mt_props,y
.ifdef GATES
    bit col_dyn_mask                                ; task 11.4 part B: a dynamic Metatile (a gate) asks the override list (6 cycles for the others)
    beq @plain
    jsr col_ov_props                                ; clobbers X and Y, as col_find does
@plain:
.endif
    and #COL_TYPE_MASK
    cmp #COL_SOLID
    bne @not_solid
    lda tmp3
    ora #1
    sta tmp3
    jmp @advance
@not_solid:
.ifdef LADDER
    cmp #COL_LADDER
    bne @not_ladder
    jsr ph_ladder_top                               ; task 18.3: a Ladder_Top is a platform while the Player does not climb (bits 1 and 2)
    jmp @advance
@not_ladder:
.endif
    cmp #COL_PLATFORM
    bne @advance
    lda tmp3
    ora #2
    sta tmp3
@advance:
    lda sreg
    beq @done
    cmp #17
    bcc @last
    sbc #16                                         ; carry is set: the extent is 17 or more
    sta sreg
    lda #16
    bne @step
@last:
    ldy #0
    sty sreg
@step:
    clc
    adc ptr4
    sta ptr4
    bcc @again
    inc ptr4+1
@again:
    jmp @probe
@done:
    rts

.ifdef SLIDE
; ---- The slide (task 13A.9; docs/spec-proposals/catalog-13b.md "Slide: details", decisions in docs/spec-proposals/slide-13a9.md).
; ph_slide_start, at the start of a step that runs the walk path. A new B press with Down and exactly one of Left and Right held:
;   GROUNDED, standing, not attacking (PH_ATTACKING clear) and holding the Ability (ph_slide_ok): the state becomes SLIDING, the Player faces the direction, the timer is loaded
;     and the hitbox becomes low: ph_hbh = the slide height, ph_hby moved down so that the bottom edge stays (the standing values are kept in ph_sby and ph_sbh).
;   SLIDING with the timed part over (ph_slide_t = 0, the Player cannot stand) and the direction opposite to the facing one: a slide back (the direction flips, the timer is loaded).
; Anything else does nothing, so Down with no direction plus B is the normal attack of the caller. Clobbers A, X, Y, tmp2.
ph_slide_start:
    lda _ph_prev
    eor #$FF
    and ph_pad
    and #PAD_B
    beq @out                                        ; no new B press
    lda ph_pad
    and #PAD_DOWN
    beq @out
    lda ph_pad
    and #(PAD_LEFT | PAD_RIGHT)
    cmp #PAD_RIGHT
    beq @dir
    cmp #PAD_LEFT
    beq @dir                                        ; (no direction, or both: nothing)
@out:
    rts
@dir:
    sta tmp2
    lda _ph_state
    cmp #ST_SLIDING
    beq @back
    cmp #ST_GROUNDED
    bne @no
    lda _ph_flags
    and #(PH_STANDING | PH_ATTACKING)
    cmp #PH_STANDING
    bne @no                                         ; in the air, or during an attack
    lda _ph_slide_ok
    beq @no
    lda #ST_SLIDING
    jsr ph_request
    beq @no
    lda _ph_hby                                     ; the low hitbox, bottom edge kept
    sta _ph_sby
    lda _ph_hbh
    sta _ph_sbh
    sec
    sbc _phys_cfg_slide_h
    clc
    adc _ph_hby
    sta _ph_hby
    lda _phys_cfg_slide_h
    sta _ph_hbh
    jmp @go
@back:
    lda _ph_slide_t
    bne @no                                         ; the timed part runs: no new slide
    lda _ph_flags
    and #PH_FACING_LEFT
    beq @facing_right
    lda tmp2                                        ; facing left: only Right is a slide back
    cmp #PAD_RIGHT
    bne @no
    beq @go
@facing_right:
    lda tmp2
    cmp #PAD_LEFT
    bne @no
@go:
    lda tmp2
    cmp #PAD_LEFT
    beq @left
    lda _ph_flags
    and #<~PH_FACING_LEFT
    jmp @face
@left:
    lda _ph_flags
    ora #PH_FACING_LEFT
@face:
    sta _ph_flags
    lda _phys_cfg_slide_frames
    sta _ph_slide_t
@no:
    rts
; The horizontal velocity of a slide: the slide speed toward the facing direction, then the move and the wall rule of ph_move_x.
ph_slide_vx:
    lda _ph_flags
    and #PH_FACING_LEFT
    bne @left
    lda _phys_cfg_slide_speed
    sta _ph_vx
    lda _phys_cfg_slide_speed+1
    sta _ph_vx+1
    jmp ph_move_x
@left:
    sec
    lda #0
    sbc _phys_cfg_slide_speed
    sta _ph_vx
    lda #0
    sbc _phys_cfg_slide_speed+1
    sta _ph_vx+1
    jmp ph_move_x
; The state update of SLIDING. The timer runs down by one a step; the step in which it reaches 0 (and every later one) asks whether the standing hitbox fits:
; it fits and the Player stands: GROUNDED; it fits and the Player is in the air: AIRBORNE. During the timed part only a fall ends the slide, and only where the
; Player can stand (a slide off a ledge turns into a fall). Where it does not fit the slide goes on (in the air too, with the low hitbox).
ph_slide_update:
    lda _ph_slide_t
    beq @timed_out
    dec _ph_slide_t
    bne @timed
@timed_out:
    jsr ph_can_stand
    bne @rts
    lda _ph_flags
    and #PH_STANDING
    beq @to_air
    lda #ST_GROUNDED
    jmp ph_request
@timed:
    lda _ph_flags
    and #PH_STANDING
    bne @rts
    jsr ph_can_stand
    bne @rts
@to_air:
    lda #ST_AIRBORNE
    jmp ph_request
@rts:
    rts
; A = 0 and Z set when the standing hitbox at the Player_Position overlaps no solid Metatile, else A = 1. The low hitbox is clear after the step (R17.16), so only the
; Metatile rows of the strip above it that the low hitbox does not reach are scanned: from the row of y + sby up to, not including, the row of y + hby, one row scan
; (ph_scan_row, over the hitbox columns) per Metatile row. On flat ground that is one scan. Clobbers ptr4, sreg, tmp2 to tmp4, X, Y.
ph_can_stand:
    ldx #3
    lda _ph_hby
    jsr ph_pixadd                                   ; the top row of the low hitbox (its Metatile row is clear)
    and #$F0
    sta tmp4
    ldx #3
    lda _ph_sby
    jsr ph_pixadd                                   ; the top row of the standing hitbox
    sta ph_ec
    sty ph_ec+1
    and #$F0
    eor #$FF                                        ; tmp4 = the Metatile rows between them: (low top & $F0) - (standing top & $F0), / 16 (the difference is under 64)
    sec
    adc tmp4
    lsr a
    lsr a
    lsr a
    lsr a
    sta tmp4
@row:
    lda tmp4
    beq @fits
    jsr ph_scan_row
    lda tmp3
    and #1
    bne @blocked
    dec tmp4
    lda ph_ec                                       ; the next Metatile row: (y | 15) + 1
    ora #$0F
    clc
    adc #1
    sta ph_ec
    bcc @row
    inc ph_ec+1
    jmp @row
@fits:
    lda #0
    rts
@blocked:
    lda #1
    rts
.endif
; ---- The State_Transition_Table of the Player (task 8.4, R22.3, R22.4). One 16 bit row for each state, in the order of the ST_* numbers: bit N of the row of
; state S is set when the move from S to N is allowed. A clear bit is a Blocked_Transition, and so is every bit of the diagonal (the same state is no
; transition). Documented, with the reason for each blocked move, in engine/docs/player-states.md; the same table, written independently, is in
; test_harness/harness/player_states.py and the test compares the two by trying every move.
ph_trans:
    ; GROUNDED:      to every state but itself and the reserved ones
    .word (1<<ST_AIRBORNE)|(1<<ST_CLIMBING)|(1<<ST_KNOCKED_BACK)|(1<<ST_DEAD)|(1<<ST_FROZEN)|(1<<ST_IN_TRANSITION)|(1<<ST_GRAPPLING)|SLIDE_BIT
    ; AIRBORNE
    .word (1<<ST_GROUNDED)|(1<<ST_CLIMBING)|(1<<ST_KNOCKED_BACK)|(1<<ST_DEAD)|(1<<ST_FROZEN)|(1<<ST_IN_TRANSITION)|(1<<ST_GRAPPLING)
    ; reserved 2 (crawl and water removed): no row of moves
    .word 0
    ; CLIMBING
    .word (1<<ST_GROUNDED)|(1<<ST_AIRBORNE)|(1<<ST_KNOCKED_BACK)|(1<<ST_DEAD)|(1<<ST_FROZEN)|(1<<ST_IN_TRANSITION)
    ; reserved 4 (crawl and water removed): no row of moves
    .word 0
    ; KNOCKED_BACK:  no input-driven move: no climbing (R19.3, R22.4)
    .word (1<<ST_GROUNDED)|(1<<ST_AIRBORNE)|(1<<ST_DEAD)|(1<<ST_FROZEN)|(1<<ST_IN_TRANSITION)
    ; DEAD:          only the respawn, which stands the Player on its feet (R22.4, R14.23)
    .word (1<<ST_GROUNDED)
    ; FROZEN:        back to the state it left (ph_resume); nothing else happens to a frozen Player (R22.9)
    .word (1<<ST_GROUNDED)|(1<<ST_AIRBORNE)|(1<<ST_CLIMBING)|(1<<ST_KNOCKED_BACK)|SLIDE_BIT
    ; IN_TRANSITION: the Player stands on arrival, keeps jumping after a Transition_Scroll, or still climbs if the entry has a ladder (R14.23)
    .word (1<<ST_GROUNDED)|(1<<ST_AIRBORNE)|(1<<ST_CLIMBING)
    ; GRAPPLING:     the pull ends on the ground (arrival); nothing else moves it but death, a freeze or a Room_Transition (task 10.6, R23.39); no Knockback
    .word (1<<ST_GROUNDED)|(1<<ST_DEAD)|(1<<ST_FROZEN)|(1<<ST_IN_TRANSITION)
.ifdef SLIDE
    ; SLIDING:       stands up or falls when the standing hitbox fits; Knockback (damage_player asks only where the standing hitbox fits), death, a freeze (resumed) or a
    ;                Room_Transition; no climbing and no grapple (R18.15, task 13A.9)
    .word (1<<ST_GROUNDED)|(1<<ST_AIRBORNE)|(1<<ST_KNOCKED_BACK)|(1<<ST_DEAD)|(1<<ST_FROZEN)|(1<<ST_IN_TRANSITION)
.endif
ph_bit:
    .byte $01, $02, $04, $08, $10, $20, $40, $80

; The buttons that the Physics_Step takes from the pad in each state (the pad bits of pad_read). A cleared bit is an input that the state ignores:
; CLIMBING no horizontal movement and no attack (R20.4); KNOCKED_BACK only B, Select and Start get through, so no direction and
; no jump (R19.3, R22.4); DEAD, FROZEN and IN_TRANSITION none (the step does not run in them, R22.9, R14.2).
ph_mask:
    .byte $FF                                       ; GROUNDED
    .byte $FF                                       ; AIRBORNE
    .byte $00                                       ; reserved 2 (crawl and water removed)
    .byte (~(PAD_LEFT | PAD_RIGHT | PAD_B)) & $FF   ; CLIMBING
    .byte $00                                       ; reserved 4 (crawl and water removed)
    .byte PAD_B | PAD_SELECT | PAD_START            ; KNOCKED_BACK
    .byte $00                                       ; DEAD
    .byte $00                                       ; FROZEN
    .byte $00                                       ; IN_TRANSITION
    .byte $00                                       ; GRAPPLING: no button passes (the pull ignores input, R23.39)
.ifdef SLIDE
    .byte (~(PAD_A | PAD_UP)) & $FF                 ; SLIDING: no jump and no Up (task 13A.9); B, Down and the directions pass for a slide back
.endif
.assert * - ph_mask = ST_COUNT, error, "ph_mask has one entry for each Player_State"
.assert ph_bit - ph_trans = 2 * ST_COUNT, error, "ph_trans has one 16 bit row for each Player_State"
