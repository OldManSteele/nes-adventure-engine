; Splash damage to the Player (task 30 part B2, R62): the overlap test of sp_player (combat.s), moved to code bank 7 so that bank 0 keeps its room. Built only with -D SPLASH, in the --game ROM.
;   sp_hit   Out: A = 1 and X = the damage when the projectile of the slot pj_i (pj_ptr = its row) hurts the Player (R_MOTION bit 7), the Player is not invulnerable and his hitbox overlaps the box of the
;            detonation (cb_x0, cb_y0, cb_xs, cb_ys of combat.s); the damage is splash_damage (R_TURN) or, when that is 0, the damage of the Weapon of the projectile (weapon_table or temp_weapon_table, as
;            row_ptr of weapon.s). Else A = 0. Called through the bank trampoline by sp_player (combat.s), which calls ph_damage (code bank 0) with it.
; The extent of the Player (ptr1 = its first pixel, tmp4 = its size - 1) against the box (ptr2 = its first pixel, tmp1 = its size - 1): 16 bit, signed. Scratch: ptr1, ptr2, tmp1, tmp3, tmp4.
.export sp_hit
.import _ph_x, _ph_y, _ph_hbx, _ph_hby, _ph_hbw, _ph_hbh, _ph_inv, _proj_owner, _weapon_table, _temp_weapon_table, cb_x0, cb_y0, cb_xs, cb_ys
.importzp ptr1, ptr2, tmp1, tmp2, tmp3, tmp4, pj_i, pj_ptr
R_MOTION = 8
R_TURN   = 13
.ifdef SPLASH_FIXED
.segment "CODE"          ; task 29.3: with -D STUDIES code bank 7 is full, so sp_hit is in the fixed bank and sp_player calls it directly (every weapon table it reads is in the fixed bank too)
.else
.segment "BANK7"
.endif
.macro SPAX ppos, poff, psz, org, asz
    clc
    lda ppos+1
    adc poff
    sta ptr1
    lda ppos+2
    adc #0
    sta ptr1+1
    lda org
    sta ptr2
    lda org+1
    sta ptr2+1
    lda asz
    sta tmp1
    ldx psz
    dex
    stx tmp4
    jsr sp_ov
.endmacro
sp_hit:
    ldy #R_MOTION
    lda (pj_ptr),y
    bpl @no
    lda _ph_inv
    bne @no
    SPAX _ph_x, _ph_hbx, _ph_hbw, cb_x0, cb_xs
    bcc @no
    SPAX _ph_y, _ph_hby, _ph_hbh, cb_y0, cb_ys
    bcs @go
@no:
    lda #0
    rts
@go:
    ldy #R_TURN
    lda (pj_ptr),y
    bne @yes
    ldx pj_i
    lda _proj_owner,x
    cmp _weapon_table
    bcs @temp
    jsr sp_m20
    lda #<(_weapon_table + 1)
    ldx #>(_weapon_table + 1)
    bne @row                                        ; always
@temp:
    sbc _weapon_table                               ; carry is set
    sta tmp2
    jsr sp_m20
    lda ptr1
    clc
    adc tmp2                                        ; 21 n
    sta ptr1
    bcc :+
    inc ptr1+1
:   lda #<(_temp_weapon_table + 1)
    ldx #>(_temp_weapon_table + 1)
@row:
    clc
    adc ptr1
    sta ptr1
    txa
    adc ptr1+1
    sta ptr1+1
    ldy #1
    lda (ptr1),y
@yes:
    tax
    lda #1
    rts
; sp_m20: ptr1 = 20 A (16 bit). Clobbers A, Y, tmp1.
sp_m20:
    ldy #0
    sty ptr1+1
    asl a
    rol ptr1+1
    asl a
    rol ptr1+1
    sta ptr1
    ldy ptr1+1
    sty tmp1
    asl a
    rol ptr1+1
    asl a
    rol ptr1+1
    clc
    adc ptr1
    sta ptr1
    lda ptr1+1
    adc tmp1
    sta ptr1+1
    rts
; sp_ov: C set: overlap. Clobbers A, tmp3.
sp_ov:
    lda ptr1
    sec
    sbc ptr2
    sta tmp3
    lda ptr1+1
    sbc ptr2+1
    beq @pos
    cmp #$FF
    bne @no
    lda tmp3                                        ; the Player starts before the box: its last pixel must reach it
    clc
    adc tmp4
    rts
@pos:
    lda tmp1
    cmp tmp3                                        ; C set: the first pixel is within the box
    rts
@no:
    clc
    rts
