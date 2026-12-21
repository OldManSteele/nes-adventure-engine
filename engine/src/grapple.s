; The grapple (task 10.6 part C2; R23.39, R39.14; combat-10-6 decisions 1, 2, 5, 6, 7, 8). Built only with -D COMBAT (the combat test ROM and the combined ROM); no other ROM links it.
; Code bank 4 (the $8000 window, like enemy_a.s). Bank 0 (combat.s combat_frame) reaches it through gp_call, which is the banked call of `#pragma wrapped-call(push, call_bank, 4)`
; written by hand: tmp4 = 4, ptr4 = _grapple_entry. Here request_state (physics.s, bank 0) is reached the same way (gp_request, as request_state_b0 of world.s).
;
;   _grapple_entry   A = 0: grapple_start, A = 1: grapple_step. Returns A = 1 / 0 (start: the pull began; step: the pull ended), X = 0.
;
; grapple_start (the press of a utility Weapon: combat_frame calls it when wpn_try_fire returned WF_UTILITY; ptr1 is still the weapon_table row that wpn_try_fire read, 20 bytes,
; weapon.h WU_*: byte 3 Ability, byte 1 range / 2, byte 7 pull speed in 1/16 pixel, byte 16 miss sound effect).
;   Only from GROUNDED or AIRBORNE: any other state returns 0 and nothing changes (decision 7).
;   The Room's Grapple_Points are the trailing section of the Room blob (rl_blob, world.s): 9 bytes each, x u16, y u16, landing x u16, landing y u16, Ability u8, counted by header
;   byte 19, starting at blob + (map offset, u16 at 36) + width * height (u16 at 2, at 4; both below 256 Metatiles, a Room is below 4,096 pixels). Without -D WORLD there is no Room: a miss.
;   Eligible (decision 8, and engine fix list item 7): the Ability is the row's; the center of the Player_Hitbox is at most 16 pixels from the point in x (GP_REACH_X); the Chebyshev
;   distance from the center of the Player_Hitbox to the point is at most the range (so the range limits the height); the point is at least 8 pixels above the feet of the Player_Hitbox (never on its own platform or below); and the point is not behind: facing
;   right its x is at least the Player x - 8, facing left at most the Player x + 8, but a point whose y is at least 8 pixels above the top of the hitbox counts either way.
;   The nearest eligible point wins; ties go to the lowest index (strictly nearer replaces).
;   The landing (bytes 4 to 7 of the point) is computed by the Build_Tool (rooms.py grapple_landing, engine fix list item 7): the standing Player_Hitbox centred on the point's x, its
;   bottom on the point's y; the point is on the edge of a ledge, so the Player stands half over the drop.
;   Hit: ph_gp_index = the index; the pull is a straight line from the Player position to the landing (decision 5, no Metatile test): N = ceil(D * 16 / speed16) steps, at least 1 and
;   at most 255, D = the larger of |dx| and |dy| in whole pixels; ph_vx and ph_vy = delta / N (Fixed_Point_8_8, rounded toward zero); ph_kb = N (physics_step counts it down in
;   GRAPPLING and does not touch it otherwise); PH_STANDING is cleared; request_state(GRAPPLING). Returns 1.
;   Miss: audio_sfx_req = miss sound effect + 1 (audio_sfx_stream = 0, as the deflect sound of combat.s); nothing else changes. Returns 0.
; grapple_step (once a frame while the state is GRAPPLING, called by combat_frame after the Physics_Step; it does not count ph_kb): when ph_kb is 0 the Player is put on the landing
; (fraction 0), the velocity is 0, PH_STANDING is set and GROUNDED is requested. Returns 1 on that frame, else 0.
;
; Scratch: ptr1 (the row, kept), ptr2 (the point), ptr3, ptr4, tmp1 to tmp4 and the pool of proj.s (pj_*: no routine of proj.s runs inside this one). No RAM of its own.
.export _grapple_entry
.import _call_bank, _request_state
.import _ph_x, _ph_vx, _ph_flags, _ph_hbx, _ph_hby, _ph_hbw, _ph_hbh, _ph_state, _ph_kb, _ph_gp_index
.import _audio_sfx_req, _audio_sfx_stream
.include "sound_hook.inc"                           ; SOUND_EVENT (task 13.4 part D1): empty without -D SOUND_EVENTS
.ifdef WORLD
.import _rl_blob
.endif
.importzp ptr1, ptr2, ptr3, ptr4, tmp1, tmp2, tmp3, tmp4, pj_a, pj_b, pj_f, pj_g, pj_i, pj_n, pj_ptr
.assert pj_g = pj_f + 2, lderror, "grapple.s indexes pj_f and pj_g as two consecutive 16 bit values"
.assert pj_i = pj_ptr + 2, lderror, "grapple.s indexes pj_ptr and pj_i as two consecutive 16 bit values"
.assert ptr4 = ptr3 + 2, lderror, "grapple.s indexes ptr3 and ptr4 as two consecutive 16 bit values"
C_ABILITY    = 3                                    ; weapon row (weapon.h)
WU_RANGE_HALF = 1
WU_PULL_16   = 7
WU_MISS_SFX  = 16
ST_GROUNDED  = 0                                    ; physics.s
ST_AIRBORNE  = 1
ST_GRAPPLING = 9
PH_STANDING    = $01
PH_FACING_LEFT = $02
GP_SIZE      = 9
GP_REACH_X   = 16                                   ; engine fix list item 7: 1 Metatile (rooms.py GRAPPLE_REACH_X)
GH_COUNT     = 19                                   ; Room_Header byte offsets (rooms.py)
GH_WIDTH     = 2
GH_HEIGHT    = 4
GH_MAP       = 36
.ifdef GAME
.segment "BANK9"                ; task 14.1: the game ROM (code bank 4 is full there; combat.s gp_call maps bank 9)
.else
.segment "BANK4"
.endif
_grapple_entry:
    cmp #1
    bne grapple_start
    jmp grapple_step
; ---- grapple_start. ptr1 = the weapon row.
grapple_start:
    lda _ph_state
    cmp #(ST_AIRBORNE + 1)
    bcc @go
    lda #0                                          ; not GROUNDED or AIRBORNE: nothing happens
    tax
    rts
@go:
    jsr gp_section                                  ; ptr2 = the first point, pj_n = the count (Z set when none)
    bne @have
    jmp @miss
@have:
    ldy #C_ABILITY
    lda (ptr1),y
    sta pj_a
    ldy #WU_RANGE_HALF
    lda (ptr1),y
    asl a
    adc #1                                          ; (carry clear: the range is at most 128) the range + 1: a distance below it is in range
    sta pj_b
    lda _ph_hbw                                     ; the center of the Player_Hitbox: pj_f = x, pj_g = y (hitbox offset + size / 2 stays below 256)
    lsr a
    clc
    adc _ph_hbx
    clc
    adc _ph_x+1
    sta pj_f
    lda _ph_x+2
    adc #0
    sta pj_f+1
    lda _ph_hbh                                     ; (ph_y follows ph_x: fraction, pixel low, pixel high)
    lsr a
    clc
    adc _ph_hby
    clc
    adc _ph_x+4
    sta pj_g
    lda _ph_x+5
    adc #0
    sta pj_g+1
    lda _ph_hbh                                     ; pj_ptr = the top of the hitbox - 8 = the center y - (size / 2 + 8): a point at or above it counts whatever its x
    lsr a
    clc
    adc #8
    sta tmp3
    lda pj_g
    sec
    sbc tmp3
    sta pj_ptr
    lda pj_g+1
    sbc #0
    sta pj_ptr+1
    lda _ph_flags                                   ; ptr3 = the x that a point must not be left of (facing right: x - 8) or right of (facing left: x + 8)
    and #PH_FACING_LEFT
    beq @rref
    lda #8
    ldx #0
    beq @refd
@rref:
    lda #$F8
    ldx #$FF
@refd:
    clc
    adc _ph_x+1
    sta ptr3
    txa
    adc _ph_x+2
    sta ptr3+1
    lda #$FF
    sta tmp1                                        ; the best index so far (none)
    sta tmp2                                        ; its distance
    lda #0
    sta pj_i
@pt:                                                ; ptr2 = point pj_i
    ldy #8
    lda (ptr2),y
    cmp pj_a
    bne @skip
    ldx #0                                          ; |dx|
    ldy #0
    jsr gp_dabs
    lda tmp4
    bne @skip                                       ; 256 pixels or more: out of range
    lda tmp3
    cmp #GP_REACH_X + 1                             ; engine fix list item 7: the hitbox centre within 16 pixels of the point in x
    bcs @skip
    sta ptr4
    ldx #2                                          ; |dy|
    ldy #2
    jsr gp_dabs
    lda tmp4
    bne @skip
    lda tmp3
    cmp ptr4
    bcs :+
    lda ptr4
:   cmp pj_b                                        ; A = the Chebyshev distance: below the range + 1
    bcs @skip
    cmp tmp2                                        ; strictly nearer than the best (ties keep the lowest index)
    bcs @skip
    sta ptr4+1
    jsr gp_above                                    ; the point must be above the Player: its y at least 8 pixels above the feet, so a point on the Player's own platform or below is never reached
    bmi @skip
    ldy #2                                          ; above: pj_ptr - y >= 0 (signed)
    sec
    lda pj_ptr
    sbc (ptr2),y
    iny
    lda pj_ptr+1
    sbc (ptr2),y
    bvc :+
    eor #$80
:   bpl @elig
    ldy #0
    lda _ph_flags
    and #PH_FACING_LEFT
    bne @left
    sec                                             ; facing right: x - ptr3 >= 0
    lda (ptr2),y
    sbc ptr3
    iny
    lda (ptr2),y
    sbc ptr3+1
    jmp @sv
@left:
    sec                                             ; facing left: ptr3 - x >= 0
    lda ptr3
    sbc (ptr2),y
    iny
    lda ptr3+1
    sbc (ptr2),y
@sv:
    bvc :+
    eor #$80
:   bmi @skip
@elig:
    lda ptr4+1
    sta tmp2
    lda pj_i
    sta tmp1
@skip:
    jsr gp_next
    inc pj_i
    lda pj_i
    cmp pj_n
    bcs @done
    jmp @pt
@done:
    lda tmp1
    cmp #$FF
    bne @hit
@miss:
.ifdef SOUND_EVENTS
    SOUND_EVENT AEV_GRAPPLE_MISS                    ; task 13.4 part D1: the event table names the miss sound (the weapon row miss_sfx is not used)
    lda #0
.else
    ldy #WU_MISS_SFX                                ; the miss sound (decision 6); nothing else changes
    lda (ptr1),y
    clc
    adc #1
    sta _audio_sfx_req
    lda #0
    sta _audio_sfx_stream
.endif
    tax
    rts
@hit:
    SOUND_EVENT AEV_GRAPPLE
    sta _ph_gp_index
    sta pj_i
    jsr gp_entry                                    ; ptr2 = the point
    lda _ph_x+1                                     ; pj_f, pj_g = the Player's pixel position; the landing minus it: |d| in ptr3 (x), ptr4 (y), the signs in pj_ptr and pj_i
    sta pj_f
    lda _ph_x+2
    sta pj_f+1
    lda _ph_x+4
    sta pj_g
    lda _ph_x+5
    sta pj_g+1
    ldx #0
    ldy #4
@ax:
    jsr gp_dabs
    sta pj_ptr,x
    lda tmp3
    sta ptr3,x
    lda tmp4
    sta ptr3+1,x
    inx
    inx
    ldy #6
    cpx #4
    bne @ax
    lda ptr3                                        ; pj_f = D = the larger of |dx|, |dy|
    cmp ptr4
    lda ptr3+1
    sbc ptr4+1
    bcs :+
    lda ptr4
    sta pj_f
    lda ptr4+1
    sta pj_f+1
    jmp @dd
:   lda ptr3
    sta pj_f
    lda ptr3+1
    sta pj_f+1
@dd:
    ldx #4                                          ; rem = D * 16 (D is below 4,096: the Room is)
@sh:
    asl pj_f
    rol pj_f+1
    dex
    bne @sh
@n_init:
    ldy #WU_PULL_16
    lda (ptr1),y
    sta pj_b                                        ; speed16
    lda #0
    sta pj_a                                        ; N = ceil(rem / speed16), 1 to 255
@n:
    inc pj_a
    lda pj_a
    cmp #255
    beq @nd
    lda pj_f+1
    bne @sub
    lda pj_f
    cmp pj_b
    beq @nd
    bcc @nd
@sub:
    sec
    lda pj_f
    sbc pj_b
    sta pj_f
    lda pj_f+1
    sbc #0
    sta pj_f+1
    jmp @n
@nd:
    ldx #0                                          ; vx = dx * 256 / N, vy likewise
    jsr gp_vel
    ldx #2
    jsr gp_vel
    lda pj_a
    sta _ph_kb
    lda _ph_flags
    and #<~PH_STANDING
    sta _ph_flags
    lda #ST_GRAPPLING
    jsr gp_request
    lda #1
    ldx #0
    rts

; ---- grapple_step.
grapple_step:
    lda _ph_kb
    bne @none
    lda _ph_gp_index
    sta pj_i
    jsr gp_entry
    ldx #3                                          ; the landing (bytes 4 to 7 of the point) is the position: fraction 0, then the pixel; y first, then x
    ldy #6
@l:
    lda #0
    sta _ph_x,x
    lda (ptr2),y
    sta _ph_x+1,x
    iny
    lda (ptr2),y
    sta _ph_x+2,x
    txa
    beq @landed
    ldx #0
    ldy #4
    bpl @l
@landed:
    ldx #3                                          ; the velocity (ph_vx, ph_vy) is 0
    lda #0
:   sta _ph_vx,x
    dex
    bpl :-
    lda _ph_flags
    ora #PH_STANDING
    sta _ph_flags
    lda #ST_GROUNDED
    jsr gp_request
    lda #1
    ldx #0
    rts
@none:
    lda #0
    tax
    rts

; ---- ptr2 = the first Grapple_Point of the loaded Room, pj_n = the count, Z set when there is none. Clobbers A, X, Y, ptr3, tmp3, tmp4.
gp_section:
.ifdef WORLD
    lda _rl_blob
    sta ptr3
    lda _rl_blob+1
    sta ptr3+1
    ldy #GH_COUNT
    lda (ptr3),y
    sta pj_n
    beq @none
    ldy #GH_MAP
    lda (ptr3),y
    clc
    adc ptr3
    sta ptr2
    iny
    lda (ptr3),y
    adc ptr3+1
    sta ptr2+1
    ldy #GH_WIDTH                                   ; + width * height (the height counts, the width is added)
    lda (ptr3),y
    sta tmp3
    ldy #GH_HEIGHT
    lda (ptr3),y
    tax
@m:
    lda ptr2
    clc
    adc tmp3
    sta ptr2
    bcc :+
    inc ptr2+1
:   dex
    bne @m
.else
    lda #0                                          ; no Room without -D WORLD
    sta pj_n
.endif
@none:
    lda pj_n
    rts

; ---- ptr2 = the point pj_i of the Room. Clobbers A, X, Y, ptr3, tmp3, tmp4, pj_n.
; ---- N set when the point at ptr2 is less than 8 pixels above the feet (the center y pj_g + size / 2). Clobbers A, Y, tmp3, tmp4.
gp_above:
    lda _ph_hbh                                     ; the point must be above the Player: its y at least 8 pixels above the feet (the center y + size / 2), so a point on the
    lsr a                                           ; Player's own platform or below is never reached
    clc
    adc pj_g
    sta tmp3
    lda pj_g+1
    adc #0
    sta tmp4
    ldy #2
    sec
    lda tmp3
    sbc (ptr2),y
    sta tmp3
    iny
    lda tmp4
    sbc (ptr2),y
    sta tmp4
    lda tmp3
    sec
    sbc #8
    lda tmp4
    sbc #0
    rts                                             ; N set: the point is too low
gp_entry:
    jsr gp_section
    ldx pj_i
    beq @d
@a:
    jsr gp_next
    dex
    bne @a
@d:
    rts

; ---- ptr2 = the next point. Keeps X and Y.
gp_next:
    lda ptr2
    clc
    adc #GP_SIZE
    sta ptr2
    bcc :+
    inc ptr2+1
:   rts

; ---- tmp4:tmp3 = |the coordinate at offset Y of the point (ptr2) - the 16 bit value at pj_f,X| (X = 0 or 2); A = $FF when the difference was negative, else 0. Keeps X.
gp_dabs:
    sec
    lda (ptr2),y
    sbc pj_f,x
    sta tmp3
    iny
    lda (ptr2),y
    sbc pj_f+1,x
    sta tmp4
    bpl @p
    lda #0
    sec
    sbc tmp3
    sta tmp3
    lda #0
    sbc tmp4
    sta tmp4
    lda #$FF
    rts
@p:
    lda #0
    rts

; ---- _ph_vx,X (X = 0 x, 2 y) = (|d| at ptr3,X * 256 / pj_a) with the sign at pj_ptr,X ($FF negative). The high byte of the numerator is below N (D * 16 / speed16 steps cover it), so the quotient has 16
; bits: remainder r = tmp4 (the high byte), the dividend is tmp3 : 0 shifted left 16 times, the quotient builds in tmp3 : tmp2. Clobbers A, Y, tmp2 to tmp4.
gp_vel:
    lda pj_ptr,x                                    ; the sign
    tay
    lda ptr3,x
    sta tmp3
    lda ptr3+1,x
    sta tmp4
    lda #0
    sta tmp2
    stx pj_g                                        ; the axis (pj_g is free here)
    ldx #16
@d:
    asl tmp2
    rol tmp3
    rol tmp4
    bcs @sub
    lda tmp4
    cmp pj_a
    bcc @nosub
@sub:
    lda tmp4
    sbc pj_a
    sta tmp4
    inc tmp2
@nosub:
    dex
    bne @d
    ldx pj_g
    cpy #0
    beq @store
    sec                                             ; negative: 0 - the quotient
    lda #0
    sbc tmp2
    sta tmp2
    lda #0
    sbc tmp3
    sta tmp3
@store:
    lda tmp2
    sta _ph_vx,x
    lda tmp3
    sta _ph_vx+1,x
    rts

; ---- request_state (physics.s, bank 0) from this bank: the hand written banked call (see world.s request_state_b0). A = the state.
gp_request:
    ldy #0
    sty tmp4
    ldy #<_request_state
    sty ptr4
    ldy #>_request_state
    sty ptr4+1
    ldx #0
    jmp _call_bank
