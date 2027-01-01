; Ladders (task 18.3; R20.1 to R20.10; design 5.15). Code bank 6 (bank 7 has no room); assembled only with -D LADDER (a --game ROM whose Metatile_Table has a ladder Metatile), so every other ROM keeps its bytes.
;   ld_step   called by physics.s (ph_ladder, through the bank trampoline) at the start of a Physics_Step, after the hitbox edges are derived, when the Player climbs, or is grounded or
;             airborne with up or down held. Out: A = 0 the step goes on as usual; 1 the ladder did the step (no state change); 2 the step is done and the Player starts to climb;
;             3 done, the Player stands (the top of the ladder or a floor); 4 done, the Player is airborne. physics.s turns 2 to 4 into a request_state.
; The column. While the Player climbs, the center of the Player_Hitbox is the center of the ladder column (R20.10): the position is set to it on the grab and x never changes while climbing.
; The Build_Tool refuses a Player_Hitbox wider than 16 pixels in a project with ladders (ladder.py), so the climbing hitbox lies inside that one Metatile column, and every test below looks at
; the cells of the column only (col_find at the center x): the solid cells that stop the climb (R20.4: R17.9 and R17.10), the ladder cells under the hitbox (R20.8) and the top of the ladder (R20.5).
; Grab (R20.2, R20.3): up held, a ladder cell at the center x in the top or the bottom row of the hitbox; or down held while standing, a ladder cell under the feet at the center x (the Ladder_Top
; the Player stands on: physics.s makes it a platform while the Player does not climb, R20.1); then the velocity is zero, x is centered, the extra airborne jumps come back, Coyote_Time and
; Jump_Buffer are zero. A grab by down moves the Player down by the climb down speed on the same step (R20.2).
; Climb (R20.4 to R20.8): A newly pressed: airborne, velocity zero (no impulse, R20.7). Else vy = -climb up speed (up held), +climb down speed (down held), 0 (neither or both); y += vy; moving down
; onto a solid cell: the feet flush on it, standing (R20.6); moving up into a solid cell: the head flush under it. Moving up, when the bottom row leaves the ladder and the cell below it is a ladder
; (the Ladder_Top), the feet go flush on that cell and the Player stands (R20.5). No ladder cell left in the top and the bottom row of the hitbox: airborne (R20.8). vy keeps its value while the
; Player moves, so the Doorway test of world.s sees a climb up or down as a move in that direction (the open item of task 18.3, decided: up held on a ladder counts at a top Doorway).
.export ld_step
.import _ph_x, _ph_y, _ph_vx, _ph_vy, _ph_flags, _ph_hbx, _ph_hby, _ph_hbw, _ph_state, _ph_prev, _ph_ev
.import _ph_coyote, _ph_buffer, _ph_xleft, _ph_xmax, ph_pad, ph_hbb1, ph_ec
ld_vy = _ph_vy                                      ; the climb velocity of this step is the Player's own (no RAM of its own: the game ROM keeps 16 bytes free)
ld_y  = ph_ec                                       ; the y pixel of the last ld_type lookup (col_find clobbers ptr1); physics.s scans nothing before the ladder step
.import col_find, _mt_props, _phys_cfg_climb
.importzp ptr1, ptr2, tmp1

PAD_DOWN  = $04
PAD_UP    = $08
PAD_A     = $80
PH_STANDING = $01
PH_FACING_LEFT = $02
ST_CLIMBING = 3
COL_TYPE_MASK = 7
COL_SOLID   = 1
COL_LADDER  = 4


.segment "BANK6"
; ptr2 = the center x of the hitbox (pixel, 16 bit): x + hbx + hbw / 2.
ld_cx:
    lda _ph_hbw
    lsr a
    clc
    adc _ph_hbx
    clc
    adc _ph_x+1
    sta ptr2
    lda _ph_x+2
    adc #0
    sta ptr2+1
    rts
; A = the Collision_Type of the cell at (ptr2, y) with y = the y pixel + A (A = an offset 0 to 255 into the hitbox: hby, ph_hbb1, ph_hbb1 + 1, ...), 0 outside the Room. Keeps ptr2;
; ld_y holds y.
ld_type:
    clc
    adc _ph_y+1
    sta ld_y
    lda _ph_y+2
    adc #0
    sta ld_y+1
ld_type_at:                                         ; the same for y = ld_y
    lda ld_y
    sta ptr1
    lda ld_y+1
    sta ptr1+1
    jsr col_find
    bcs @out
    tay
    lda _mt_props,y
    and #COL_TYPE_MASK
    rts
@out:
    lda #0
    rts
; C set when the cell at the center x in the row of hitbox offset A is a ladder.
ld_is:
    jsr ld_type
    cmp #COL_LADDER
    beq @yes
    clc
    rts
@yes:
    sec
    rts

ld_step:
    jsr ld_cx
    lda #0
    sta _ph_ev                                      ; the step makes no event (Coyote_Time, Jump_Buffer, landing) unless it gives the step back
    lda _ph_state
    cmp #ST_CLIMBING
    bne @not_climbing
    jmp ld_climb
@not_climbing:
    lda ph_pad
    and #PAD_UP
    beq @down
    lda _ph_hby                                     ; up: a ladder in the top or the bottom row of the hitbox (R20.3)
    jsr ld_is
    bcs @grab_up
    lda ph_hbb1
    jsr ld_is
    bcs @grab_up
@none:
    lda #0                                          ; nothing: the usual step
    rts
@down:
    lda _ph_flags                                   ; down while standing on a ladder (its Ladder_Top): climb down (R20.2)
    and #PH_STANDING
    beq @none
    lda ph_hbb1
    clc
    adc #1
    jsr ld_is
    bcc @none
    jsr ld_grab
    jsr ld_move
    lda #2
    rts
@grab_up:
    jsr ld_grab
    lda #2
    rts

; The grab: x centered on the column of ptr2, velocity zero, extra airborne jumps back, Coyote_Time and Jump_Buffer zero, no hover, not standing.
ld_grab:
    lda ptr2
    and #$F0
    ora #8                                          ; the center of the column
    sta tmp1
    lda _ph_hbw
    lsr a
    clc
    adc _ph_hbx                                     ; the center's offset in the hitbox
    sta ptr1
    lda tmp1
    sec
    sbc ptr1
    sta _ph_x+1
    lda ptr2+1
    sbc #0
    sta _ph_x+2
    lda #0
    sta _ph_x
    sta _ph_vx
    sta _ph_vx+1
    sta _ph_vy
    sta _ph_vy+1
    sta _ph_coyote
    sta _ph_buffer
.ifdef LEVITATE
    lda _ph_flags                                   ; task 31.3: a ladder grab ends the hover (the charge is kept: R57.4)
    and #<~(PH_STANDING | $10)
.else
    lda _ph_flags
    and #<~PH_STANDING
.endif
    sta _ph_flags
    lda _ph_xmax
    sta _ph_xleft
    lda ptr2                                        ; ptr2 is the new center x for the tests that follow
    and #$F0
    ora #8
    sta ptr2
    rts

ld_climb:
    lda _ph_prev                                    ; A newly pressed: off the ladder, no jump (R20.7)
    eor #$FF
    and ph_pad
    and #PAD_A
    beq @move
    lda #0
    sta _ph_vy
    sta _ph_vy+1
    lda #4
    rts
@move:
    lda #0
    sta _ph_vx
    sta _ph_vx+1
    jsr ld_move
    cmp #0
    bne @ret                                        ; the climb ended on a floor or at the top
    lda _ph_hby                                     ; no ladder left in the top and the bottom row: airborne (R20.8)
    jsr ld_is
    bcs @on
    lda ph_hbb1
    jsr ld_is
    bcs @on
    lda #0
    sta _ph_vy
    sta _ph_vy+1
    lda #4
@ret:
    rts
@on:
    lda #1
    rts

; One climbing move. Out: A = 3 when the Player now stands (a floor below, or the top of the ladder), else 0. Clobbers ptr1, tmp1, ld_y.
ld_move:
    lda #0
    sta ld_vy
    sta ld_vy+1
    lda ph_pad
    and #(PAD_UP | PAD_DOWN)
    cmp #PAD_UP
    beq @up
    cmp #PAD_DOWN
    bne @set                                        ; neither or both: no move
    lda _phys_cfg_climb+2                           ; down: + climb down speed
    sta ld_vy
    lda _phys_cfg_climb+3
    sta ld_vy+1
    jmp @set
@up:
    sec                                             ; up: - climb up speed
    lda #0
    sbc _phys_cfg_climb
    sta ld_vy
    lda #0
    sbc _phys_cfg_climb+1
    sta ld_vy+1
@set:
    lda ld_vy+1
    ora ld_vy
    bne @add
    lda #0
    rts
@add:
    lda ld_vy+1                                     ; y += vy (24 bit, the sign extended)
    and #$80
    beq :+
    lda #$FF
:   sta tmp1
    clc
    lda _ph_y
    adc ld_vy
    sta _ph_y
    lda _ph_y+1
    adc ld_vy+1
    sta _ph_y+1
    lda _ph_y+2
    adc tmp1
    sta _ph_y+2
    lda ld_vy+1
    bmi @going_up
    jsr ld_face
    lda ph_hbb1                                     ; down: a solid cell under the new bottom row stops the climb, the feet flush on it (R20.6)
    jsr ld_type
    cmp #COL_SOLID
    bne @no
    lda ld_y
    and #$F0
    jmp ld_stand
@going_up:
    jsr ld_face
    lda _ph_hby                                     ; up: a solid cell at the new top row stops the move, the head flush under it (R17.10)
    jsr ld_type
    cmp #COL_SOLID
    bne @top
    lda ld_y                                        ; y = the cell's top + 16 - hby (16 bit)
    and #$F0
    clc
    adc #16
    sta tmp1
    lda ld_y+1
    adc #0
    sta ld_y+1
    lda tmp1
    sec
    sbc _ph_hby
    sta _ph_y+1
    lda ld_y+1
    sbc #0
    sta _ph_y+2
    lda #0
    sta _ph_y
    sta _ph_vy
    sta _ph_vy+1
@top:
    lda ph_hbb1                                     ; the top of the ladder: the bottom row left the ladder and the cell below it is a ladder (R20.5)
    jsr ld_is
    bcs @no
    lda ld_y                                        ; the cell below the bottom row
    clc
    adc #16
    sta ld_y
    bcc :+
    inc ld_y+1
:   jsr ld_type_at
    cmp #COL_LADDER
    bne @no
    lda ld_y
    and #$F0
    jmp ld_stand
@no:
    lda #0
    rts
; The climbing animation: the Player faces left when bit 3 of the y pixel is set, so the one climbing frame is mirrored every 8 pixels climbed (the hands and the feet alternate) and holds
; while the Player does not move.
ld_face:
    lda _ph_flags
    and #<~PH_FACING_LEFT
    sta _ph_flags
    lda _ph_y+1
    and #8
    beq :+
    lda _ph_flags
    ora #PH_FACING_LEFT
    sta _ph_flags
:   rts
; The feet flush on the cell whose top pixel row is A (low; ld_y+1 high): y = A - 1 - ph_hbb1, standing, velocity zero. Out: A = 3.
ld_stand:
    clc
    sbc ph_hbb1
    sta _ph_y+1
    lda ld_y+1
    sbc #0
    sta _ph_y+2
    lda #0
    sta _ph_y
    sta _ph_vy
    sta _ph_vy+1
    lda _ph_flags
    ora #PH_STANDING
    sta _ph_flags
    lda #3
    rts
