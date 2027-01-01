; Frozen Enemies as solid boxes of the Player's collision (task 29.2 part C; R60.4; design 5.26), and with -D PLATFORM the Platforms as boxes solid from above (R65; design 5.28). Code bank 7 (bank 11 with -D PLATFORM); linked only into a --game ROM built with -D FREEZE, so every other ROM keeps its bytes.
;   frz_phys    A = mode, X = the pixel low of the moving axis before the move. Out: A = 1 when a frozen Enemy's box stopped the Player (the position is then flush against it), else 0.
; Called by physics.s (ph_frz_call, through the bank trampoline) after the Metatile test of each axis found nothing, and only when some Enemy is frozen. Modes:
;   0  the Player moved on x (the horizontal phase): the pixels from the old leading edge (exclusive) to the new one, over the rows of the hitbox, are the swept box.
;   1  the Player moved on y (the vertical phase, down for a landing, up for a head bump): the same on y, over the columns of the hitbox.
;   2  standing: the row ph_ec just below the hitbox, over the columns of the hitbox; the answer is 1 when a frozen box has its first row there (the support of a solid Metatile, no move).
; A frozen Enemy is a pool entry with EF_FROZEN and a Lifecycle_State of active, stunned or knocked_back (a dying one is not solid); its box is the one of combat.s (ld_x, ld_y: the origin plus the s8
; offset, mirrored about the origin when it faces left, and the width and height of its enemy_table row). The sweep and the box are tested for overlap on both axes (16 bit, signed). A box stops the
; move when its near edge lies inside the moved range, that is when the depth (the new leading edge minus the box's near edge, or the box's far edge minus the new edge) is below the pixels moved: the
; Player was clear of the box before the move. A Player that already overlaps a box (a hit froze an Enemy on him) fails that test: nothing stops him, nothing pushes him, and the box gives no
; support unless its first row is the row just below his feet. The first box in pool order that stops the move is used.
; The flush is the one of the Metatile case (physics.s ph_flush_lo and ph_flush_hi): position = near edge - 1 - the offset of the last pixel (moving right or down), or far edge + 1 - the offset of
; the first pixel (moving left or up), fraction 0. The caller zeroes the velocity and, for a landing, sets the standing flag.
; Zero page: tmp1 (pixels moved minus 1), tmp2 (0 x, 2 y: the index of the arrays), tmp3 (0 x, 3 y: the index of the position), tmp4 ($80 moving left or up), ptr1, ptr2 (the box origin, offset sign, size), ptr3 (the row), sreg.
.export frz_phys
.import _ph_x, _ph_hbx, _ph_hby, ph_ec, ph_hbr1, ph_hbb1
.import _enemy_def, _enemy_state, _enemy_flags, _enemy_xl, _enemy_xyhi, _enemy_yl, _enemy_pool_size, _enemy_row_lo, _enemy_row_hi
.importzp ptr1, ptr2, ptr3, tmp1, tmp2, tmp3, tmp4, sreg
.ifdef PLATFORM
.importzp regsave                                   ; R65: regsave = the mode of this call, regsave+1 = $80 when the box fz_next found is a Platform
ER_ARCH = 23                                        ; enemy.h: the Archetype index of the enemy_table row
ARX_PLATFORM = 10
PLAT_TOL = 5                                        ; pixels: a Platform top that rose into the Player since the last step (at most 4 at speed 64) still lands him
.endif
ER_W  = 4                                           ; enemy.h: the enemy_table row
ER_H  = 5
ER_OX = 6
ER_OY = 7
.segment "BSS"
fz_a0: .res 4                                       ; the swept box of the Player: first pixel, x (0, 1) and y (2, 3), 16 bit
fz_a1: .res 4                                       ; its last pixel
fz_b0: .res 4                                       ; the box of the frozen Enemy: first pixel
fz_b1: .res 4                                       ; its last pixel
.ifdef PLATFORM
.segment "BANK11"                                   ; R65: code bank 11 with platform_a.s (code bank 7 is full)
.else
.segment "BANK7"
.endif
; One axis of the Player's hitbox into fz_a0 / fz_a1: position pixel (X = 0 or 3 into _ph_x) + the first and the last offset.
.macro RECT pp, hfirst, hlast, a0, a1
    lda _ph_x+1+pp
    clc
    adc hfirst
    sta a0
    lda _ph_x+2+pp
    adc #0
    sta a0+1
    lda _ph_x+1+pp
    clc
    adc hlast
    sta a1
    lda _ph_x+2+pp
    adc #0
    sta a1+1
.endmacro
frz_phys:
.ifdef PLATFORM
    sta regsave                                     ; R65: the mode, for fz_plat
.endif
    pha
    stx tmp1                                        ; the pixel before the move
    RECT 0, _ph_hbx, ph_hbr1, fz_a0, fz_a1
    RECT 3, _ph_hby, ph_hbb1, fz_a0+2, fz_a1+2
    pla
    cmp #2
    bne @move
    lda ph_ec                                       ; standing: the swept box on y is the row below the hitbox
    sta fz_a0+2
    sta fz_a1+2
    lda ph_ec+1
    sta fz_a0+3
    sta fz_a1+3
    ldx #0
@stand:
    jsr fz_next
    bcc @none
    lda fz_b0+2                                     ; the first row of the box (low byte) is the row below the hitbox
    cmp ph_ec
    beq @one
    inx
    jmp @stand
@none:
    lda #0
    rts
@one:
    lda #1
    rts
@move:
    asl a                                           ; mode 0: axis x (array index 0, position index 0); mode 1: axis y (2, 3)
    sta tmp2
    lsr a
    clc
    adc tmp2
    sta tmp3
    ldy tmp3
    lda _ph_x+1,y                                   ; d = the new pixel low - the old one (a signed step of at most 16)
    sec
    sbc tmp1
    beq @none                                       ; no whole pixel moved: nothing new can overlap
    bmi @back
    ldy #0
    sty tmp4                                        ; moving right or down: 0
    beq @pos
@back:
    ldy #$FF
    sty tmp4                                        ; moving left or up: $FF
    eor #$FF
    clc
    adc #1
@pos:
    sec
    sbc #1
    sta tmp1                                        ; pixels moved - 1
    ldy tmp2
    bit tmp4
    bmi @neg
    lda fz_a1,y                                     ; moving right or down: the swept box is the last pixel back by pixels moved - 1 (the pixels new since the old last pixel)
    sec
    sbc tmp1
    sta fz_a0,y
    lda fz_a1+1,y
    sbc #0
    sta fz_a0+1,y
    jmp @go
@neg:
    lda fz_a0,y                                     ; moving left or up: from the new first pixel, pixels moved - 1 on
    clc
    adc tmp1
    sta fz_a1,y
    lda fz_a0+1,y
    adc #0
    sta fz_a1+1,y
@go:
    ldx #0
@loop:
    jsr fz_next
    bcc @none
    ldy tmp2
    bit tmp4
    bmi @neg_d
    lda fz_a1,y                                     ; depth = the new last pixel - the first pixel of the box
    sec
    sbc fz_b0,y
.ifdef PLATFORM
    bit regsave+1                                   ; R65: a Platform lands the Player when its top is up to PLAT_TOL pixels above the swept pixels (it rose since the last step)
    bpl :+
    sec
    sbc #PLAT_TOL
    bcc @hit_pos
:
.endif
    cmp tmp1
    beq @hit_pos
    bcs @skip
@hit_pos:
    tya                                             ; sreg = the offset of the last pixel (ph_hbr1 or ph_hbb1)
    lsr a
    tay
    lda ph_hbr1,y
    sta sreg
    ldy tmp2
    lda fz_b0,y                                     ; position = first pixel of the box - 1 - sreg
    clc
    sbc sreg
    ldx tmp3
    sta _ph_x+1,x
    lda fz_b0+1,y
    sbc #0
    sta _ph_x+2,x
    lda #0
    sta _ph_x,x
    lda #1
    rts
@neg_d:
    lda fz_b1,y                                     ; depth = the last pixel of the box - the new first pixel
    sec
    sbc fz_a0,y
    cmp tmp1
    beq @hit_neg
    bcs @skip
@hit_neg:
    tya                                             ; sreg = the offset of the first pixel (_ph_hbx or _ph_hby)
    lsr a
    tay
    lda _ph_hbx,y
    sta sreg
    ldy tmp2
    lda fz_b1,y                                     ; position = last pixel of the box + 1 - sreg
    sec
    sbc sreg
    ldx tmp3
    sta _ph_x+1,x
    lda fz_b1+1,y
    sbc #0
    sta _ph_x+2,x
    lda #0
    sta _ph_x,x
    inc _ph_x+1,x
    bne :+
    inc _ph_x+2,x
:   lda #1
    rts
@skip:
    inx
    jmp @loop
; fz_next: the first pool entry from X on that is frozen and whose box overlaps the swept box on x and on y. C set: X = the entry, fz_b0 / fz_b1 hold its box. C clear: none. Clobbers A, Y, ptr1 to ptr3, sreg.
fz_next:
    cpx _enemy_pool_size
    bcs @none
.ifdef PLATFORM
    lda #0
    sta regsave+1
    lda _enemy_flags,x
    bmi @frozen
    jsr fz_plat                                     ; R65: an active Platform, in a landing (mode 1 down) or standing (mode 2) test only: it is solid from above only
    bcs @box
    bcc @next
@frozen:
.else
    lda _enemy_flags,x
    bpl @next
.endif
    lda _enemy_state,x                              ; active, stunned or knocked_back: the state bits 7 to 5 are 2 to 4 exactly when state - $40 is below $60
    sec
    sbc #$40
    cmp #$60
    bcs @next
@box:
    jsr fz_bx
    ldy #0
    jsr fz_ov
    bcc @next
    jsr fz_by
    ldy #2
    jsr fz_ov
    bcs @out
@next:
    inx
    bne fz_next
@none:
    clc
@out:
    rts
.ifdef PLATFORM
; fz_plat (R65): C set when the entry X is an active Platform and this call tests a landing (mode 1, moving down: tmp4 = 0) or the support of a standing Player (mode 2); regsave+1 = $80 then.
fz_plat:
    lda _enemy_state,x
    and #$E0
    cmp #$40                                        ; active (a Platform has no other live state)
    bne @no
    ldy _enemy_def,x
    lda _enemy_row_lo,y
    sta ptr3
    lda _enemy_row_hi,y
    sta ptr3+1
    ldy #ER_ARCH
    lda (ptr3),y
    cmp #ARX_PLATFORM
    bne @no
    lda regsave
    cmp #2
    beq @yes
    cmp #1
    bne @no
    lda tmp4
    bne @no
@yes:
    lda #$80
    sta regsave+1
    sec
    rts
@no:
    clc
    rts
.endif
; fz_ov: C set when the swept box and the box of the Enemy overlap on the axis Y (0 x, 2 y): box last >= sweep first and sweep last >= box first (16 bit signed).
fz_ov:
    lda fz_b1,y
    sec
    sbc fz_a0,y
    lda fz_b1+1,y
    sbc fz_a0+1,y
    bmi @miss
    lda fz_a1,y
    sec
    sbc fz_b0,y
    lda fz_a1+1,y
    sbc fz_b0+1,y
    bmi @miss
    sec
    rts
@miss:
    clc
    rts
; fz_bx: the x extent of the box of the entry X into fz_b0 / fz_b1 (as ld_x of combat.s). Keeps X; leaves the row pointer in ptr3.
fz_bx:
    ldy _enemy_def,x
    lda _enemy_row_lo,y
    sta ptr3
    lda _enemy_row_hi,y
    sta ptr3+1
    ldy #ER_W
    lda (ptr3),y
    sec
    sbc #1
    sta ptr2                                        ; width - 1
    ldy #ER_OX
    lda (ptr3),y
    sta ptr1                                        ; the s8 offset
    ldy #0
    lda ptr1
    bpl :+
    dey                                             ; Y = its sign extension
:   sty ptr2+1
    lda _enemy_xyhi,x
    and #15
    sta ptr1+1                                      ; the origin's high byte
    lda _enemy_flags,x
    lsr a                                           ; C = EF_LEFT
    bcs @left
    lda _enemy_xl,x                                 ; facing right: origin + offset
    clc
    adc ptr1
    sta fz_b0
    lda ptr1+1
    adc ptr2+1
    sta fz_b0+1
    jmp fz_last_x
@left:
    lda _enemy_xl,x                                 ; mirrored about the origin: origin - offset - width
    sec
    sbc ptr1
    sta fz_b0
    lda ptr1+1
    sbc ptr2+1
    sta fz_b0+1
    lda fz_b0
    clc
    sbc ptr2
    sta fz_b0
    lda fz_b0+1
    sbc #0
    sta fz_b0+1
fz_last_x:
    lda fz_b0
    clc
    adc ptr2
    sta fz_b1
    lda fz_b0+1
    adc #0
    sta fz_b1+1
    rts
; fz_by: the y extent (as ld_y); needs the row pointer that fz_bx left in ptr3.
fz_by:
    ldy #ER_H
    lda (ptr3),y
    sec
    sbc #1
    sta ptr2                                        ; height - 1
    ldy #ER_OY
    lda (ptr3),y
    sta ptr1
    ldy #0
    lda ptr1
    bpl :+
    dey
:   lda _enemy_xyhi,x
    lsr a
    lsr a
    lsr a
    lsr a
    sta ptr1+1
    lda _enemy_yl,x
    clc
    adc ptr1
    sta fz_b0+2
    tya
    adc ptr1+1
    sta fz_b0+3
    lda fz_b0+2
    clc
    adc ptr2
    sta fz_b1+2
    lda fz_b0+3
    adc #0
    sta fz_b1+3
    rts
