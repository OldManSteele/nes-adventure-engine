; Moving platforms (R65; design 5.28). Code bank 11 (a code bank of the --game ROM of a project with a Platform Enemy only; with freeze_a.s, whose solid boxes test the Platforms from above).
; Linked only with -D PLATFORM, so every other ROM keeps its bytes.
;   platform_update   X = i (the pool entry; enemy_a.s enemy_arch_update calls it through call_bank 11 for an active Enemy of the Platform Archetype, ARX_PLATFORM = 10).
; A Platform moves `distance` pixels (param row bytes 1-2, 1/256 pixel) at the Enemy's speed (enemy_table row bytes 2-3, 8.8 pixel per frame), first toward larger x or y, or toward smaller
; ones when the param flags (byte 0) have bit 1 (left, up); bit 0 is the vertical axis. The last step of a move is cut short so that the move ends exactly at the distance; the Platform then
; stops for `pause` frames (byte 5; 0: no stop), moves back the same distance to its placement, stops again, and loops. The Archetype_State (enemy_astate + i * 8): 1 the phase (0 out, 1 the stop
; at the far end, 2 back, 3 the stop at the placement), 2-3 the distance moved in this move (8.8), 5 the frames of the stop left. enemy_spawn leaves ARCH_NONE_MARK in byte 1 of an Archetype it
; does not know, so the first update finds it there and starts phase 0 (no phase is ever $5A).
; Carry (R65.4): when the Player is GROUNDED and his feet stand on the Platform's top before its move (the pixel row under his hitbox is the top row of the Platform's box and the boxes overlap
; on x), he moves by the same whole pixels: on y always (R65.7 keeps the path clear of solid Metatiles), on x unless the column his hitbox would move into is solid at its top, middle or bottom row.
; Each update sets bit 6 of ph_frz (physics.s): the next Physics_Step tests the solid boxes (frz_any), in which a Platform is solid from above only (freeze_a.s fz_plat).
; Scratch: ptr1 to ptr4, tmp1 to tmp4, sreg and regsave (regsave = i, +1 = i * 8, +2 = the pixel before the move, +3 = the pixel step), all free in an Archetype update.
.ifdef PLATFORM
.export platform_update
.import _enemy_def, _enemy_row_lo, _enemy_row_hi, _enemy_param_table, _enemy_astate
.import _enemy_xl, _enemy_xf, _enemy_yl, _enemy_yf, _enemy_xyhi
.import _ph_x, _ph_y, _ph_state, _ph_hbx, _ph_hby, _ph_hbh, ph_hbr1, ph_hbb1, ph_frz, _props_at, pushax
.importzp ptr1, ptr2, ptr3, ptr4, tmp1, tmp2, tmp3, tmp4, sreg, regsave
ER_SPEED = 2                                        ; enemy.h: the enemy_table row
ER_W     = 4
ER_OX    = 6
ER_OY    = 7
ARCH_NONE_MARK = $5A
PF_BACK  = 2
COL_SOLID = 1
COL_TYPE_MASK = 7
pl_i   = regsave
pl_a   = regsave+1
pl_old = regsave+2
pl_d   = regsave+3
.segment "BANK11"
platform_update:
    lda ph_frz
    ora #$40
    sta ph_frz
    stx pl_i
    txa
    asl a
    asl a
    asl a
    sta pl_a
    tay
    lda _enemy_astate+1,y
    cmp #ARCH_NONE_MARK
    bne :+
    lda #0                                          ; the first update after the spawn: phase 0, nothing moved
    sta _enemy_astate+1,y
    sta _enemy_astate+2,y
    sta _enemy_astate+3,y
:   lda _enemy_astate+1,y
    lsr a
    bcc pl_move
    lda _enemy_astate+5,y                           ; a stop: the frames left (at least 1 here)
    sec
    sbc #1
    sta _enemy_astate+5,y
    bne pl_rts
    lda _enemy_astate+1,y                           ; the stop is over: the next move
    clc
    adc #1
    and #3
    sta _enemy_astate+1,y
pl_rts:
    rts
pl_move:
    ldy _enemy_def,x
    lda _enemy_row_lo,y                             ; ptr4 = the enemy_table row
    sta ptr4
    lda _enemy_row_hi,y
    sta ptr4+1
    lda #0                                          ; ptr3 = enemy_param_table + 1 + def * 8
    sta ptr3+1
    tya
    asl a
    rol ptr3+1
    asl a
    rol ptr3+1
    asl a
    rol ptr3+1
    clc
    adc #<(_enemy_param_table+1)
    sta ptr3
    lda ptr3+1
    adc #>(_enemy_param_table+1)
    sta ptr3+1
    jsr pl_rider                                    ; C set: the Player stands on the Platform now, before its move
    php
    ldy #0
    lda (ptr3),y
    sta sreg+1                                      ; the flags (bit 0 vertical)
    and #PF_BACK
    beq :+
    lda #$FF
:   ldy pl_a
    ldx _enemy_astate+1,y                           ; phase 0 (out) or 2 (back): back turns the direction round
    beq :+
    eor #$FF
:   sta sreg                                        ; $FF: toward smaller x or y
    ldy #ER_SPEED
    lda (ptr4),y
    sta tmp1                                        ; the step (8.8)
    iny
    lda (ptr4),y
    sta tmp2
    ldx pl_a
    ldy #1
    lda (ptr3),y                                    ; what is left of the move: the distance - the distance moved
    sec
    sbc _enemy_astate+2,x
    sta tmp3
    iny
    lda (ptr3),y
    sbc _enemy_astate+3,x
    sta tmp4
    lda tmp1
    cmp tmp3
    lda tmp2
    sbc tmp4
    bcc @mid                                        ; the step is below what is left
    lda tmp3                                        ; the last step: exactly what is left, then the stop
    sta tmp1
    lda tmp4
    sta tmp2
    lda #0
    sta _enemy_astate+2,x
    sta _enemy_astate+3,x
    inc _enemy_astate+1,x
    ldy #5
    lda (ptr3),y
    sta _enemy_astate+5,x
    bne @go
    lda _enemy_astate+1,x                           ; a pause of 0: no stop
    clc
    adc #1
    and #3
    sta _enemy_astate+1,x
    jmp @go
@mid:
    lda _enemy_astate+2,x
    clc
    adc tmp1
    sta _enemy_astate+2,x
    lda _enemy_astate+3,x
    adc tmp2
    sta _enemy_astate+3,x
@go:
    ldx pl_i
    lda sreg+1
    lsr a
    bcs @vert
    lda _enemy_xl,x
    sta pl_old
    bit sreg
    bmi @xsub
    lda _enemy_xf,x
    clc
    adc tmp1
    sta _enemy_xf,x
    lda _enemy_xl,x
    adc tmp2
    sta _enemy_xl,x
    bcc @xd
    inc _enemy_xyhi,x                               ; x bits 8 to 11 are the low nibble
    jmp @xd
@xsub:
    lda _enemy_xf,x
    sec
    sbc tmp1
    sta _enemy_xf,x
    lda _enemy_xl,x
    sbc tmp2
    sta _enemy_xl,x
    bcs @xd
    dec _enemy_xyhi,x
@xd:
    lda _enemy_xl,x
    sec
    sbc pl_old
    sta pl_d
    plp
    bcc pl_rts2
    jmp pl_carry_x
@vert:
    lda _enemy_yl,x
    sta pl_old
    bit sreg
    bmi @ysub
    lda _enemy_yf,x
    clc
    adc tmp1
    sta _enemy_yf,x
    lda _enemy_yl,x
    adc tmp2
    sta _enemy_yl,x
    bcc @yd
    lda _enemy_xyhi,x                               ; y bits 8 to 11 are the high nibble: + $10 (the carry is set)
    adc #$0F
    sta _enemy_xyhi,x
    jmp @yd
@ysub:
    lda _enemy_yf,x
    sec
    sbc tmp1
    sta _enemy_yf,x
    lda _enemy_yl,x
    sbc tmp2
    sta _enemy_yl,x
    bcs @yd
    lda _enemy_xyhi,x                               ; - $10 (the carry is clear)
    sbc #$0F
    sta _enemy_xyhi,x
@yd:
    lda _enemy_yl,x
    sec
    sbc pl_old
    sta pl_d
    plp
    bcc pl_rts2
    jsr pl_sign                                     ; the rider moves on y by the same pixels
    lda _ph_y+1
    clc
    adc pl_d
    sta _ph_y+1
    lda _ph_y+2
    adc sreg
    sta _ph_y+2
pl_rts2:
    rts
; The rider moves on x by pl_d pixels unless the column his hitbox moves into is solid (its top, middle and bottom rows); tmp3/tmp4 = that column's pixel x.
pl_carry_x:
    lda pl_d
    beq pl_rts2
    bmi @l
    lda ph_hbr1                                     ; moving right: the last column of the hitbox
    jmp @e
@l: lda _ph_hbx                                     ; moving left: the first one
@e: clc
    adc _ph_x+1
    sta tmp3
    lda _ph_x+2
    adc #0
    sta tmp4                                        ; the Player's x + the edge
    jsr pl_sign
    lda tmp3
    clc
    adc pl_d
    sta tmp3
    lda tmp4
    adc sreg
    sta tmp4                                        ; + the step: the column the edge moves into
@rows:
    lda _ph_hby
    jsr pl_row
    bcs pl_rts2
    lda _ph_hbh
    lsr a
    clc
    adc _ph_hby
    jsr pl_row
    bcs pl_rts2
    lda ph_hbb1
    jsr pl_row
    bcs pl_rts2
    jsr pl_sign
    lda _ph_x+1
    clc
    adc pl_d
    sta _ph_x+1
    lda _ph_x+2
    adc sreg
    sta _ph_x+2
    rts
; pl_sign: sreg = the sign extension of pl_d (0 or $FF).
pl_sign:
    lda #0
    bit pl_d
    bpl :+
    lda #$FF
:   sta sreg
    rts
; pl_row: A = a row offset from the Player's y pixel. C set when the Metatile at (tmp3/tmp4, that row) is solid. props_at clobbers ptr1 to ptr3 and tmp1.
pl_row:
    clc
    adc _ph_y+1
    pha
    lda _ph_y+2
    adc #0
    sta tmp2
    lda tmp3
    ldx tmp4
    jsr pushax
    pla
    ldx tmp2
    jsr _props_at
    and #COL_TYPE_MASK
    cmp #COL_SOLID
    beq :+
    clc
    rts
:   sec
    rts
; pl_rider: C set when the Player is GROUNDED with the pixel row under his hitbox on the top row of the Platform's box and the two boxes overlap on x (unsigned 16 bit compares).
; In: X = i, ptr4 = the row. Clobbers ptr1, ptr2, tmp1, tmp2, A, Y.
pl_rider:
    lda _ph_state
    beq :+
    jmp pl_no
:
    ldy #ER_OY
    lda (ptr4),y
    jsr pl_s16                                      ; tmp1/tmp2 = the s8 offset, sign extended
    lda _enemy_xyhi,x
    lsr a
    lsr a
    lsr a
    lsr a
    sta ptr1+1
    lda _enemy_yl,x
    clc
    adc tmp1
    sta ptr1
    lda ptr1+1
    adc tmp2
    sta ptr1+1                                      ; the top row of the box
    lda _ph_y+1
    sec                                             ; + 1: the row under the hitbox
    adc ph_hbb1
    tay
    lda _ph_y+2
    adc #0
    cmp ptr1+1
    beq :+
    jmp pl_no
:   cpy ptr1
    beq :+
    jmp pl_no
:
    ldy #ER_OX
    lda (ptr4),y
    jsr pl_s16
    lda _enemy_xyhi,x
    and #$0F
    sta ptr1+1
    lda _enemy_xl,x
    clc
    adc tmp1
    sta ptr1
    lda ptr1+1
    adc tmp2
    sta ptr1+1                                      ; the first column of the box
    lda _ph_x+1
    clc
    adc ph_hbr1
    sta ptr2
    lda _ph_x+2
    adc #0
    sta ptr2+1                                      ; the last column of the hitbox
    lda ptr2
    cmp ptr1
    lda ptr2+1
    sbc ptr1+1
    bcc pl_no                                       ; the hitbox ends before the box
    ldy #ER_W
    lda (ptr4),y
    clc
    sbc #0                                          ; width - 1 (the carry is clear: subtracts 1)
    clc
    adc ptr1
    sta ptr1
    lda ptr1+1
    adc #0
    sta ptr1+1                                      ; the last column of the box
    lda _ph_x+1
    clc
    adc _ph_hbx
    sta ptr2
    lda _ph_x+2
    adc #0
    sta ptr2+1                                      ; the first column of the hitbox
    lda ptr1
    cmp ptr2
    lda ptr1+1
    sbc ptr2+1
    bcc pl_no                                       ; the box ends before the hitbox
    sec
    rts
pl_no:
    clc
    rts
; pl_s16: tmp1/tmp2 = A sign extended. Keeps X.
pl_s16:
    sta tmp1
    lda #0
    bit tmp1
    bpl :+
    lda #$FF
:   sta tmp2
    rts
.endif
