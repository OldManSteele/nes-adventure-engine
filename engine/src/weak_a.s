; Weak walls (task 29 part C3, R63): weak_hit, the trigger of a detonation. Linked only with -D WEAK (the --game ROM of a project with a weak region), code bank 8 (with game.c).
;   weak_hit   In: A = the id of the Weapon that exploded (_proj_owner of the slot). Called through the bank trampoline by detonate_slot (combat.s) with the box of the detonation built
;              (cb_x0, cb_y0 16 bit, cb_xs, cb_ys = side - 1). For each entry of ov_list whose Ability id is 16 or more (a weak region, id 16 + k), whose flag bit of the Ability_Mask is
;              clear, whose weak_by[k] is that Weapon and whose rectangle (Metatiles) overlaps the box (converted to Metatiles): sets the flag bit. Nothing else: game.c calls gate_update
;              every frame, which redraws the region as its `broken_to` Metatile through the PPU queue; the collision lookup of collide.s reads the mask itself, so the wall is open at once.
;              Scratch: ptr1 (box x first, last Metatile), ptr2 (y), tmp1 to tmp4. Clobbers A, X, Y.
.export weak_hit
.include "save_record.inc"                          ; OV_ENTRIES
.import _ov_list, _ability_mask, _weak_by, cb_x0, cb_y0, cb_xs, cb_ys
.importzp ptr1, ptr2, tmp1, tmp2, tmp3, tmp4
.segment "BANK8"
wk_bit: .byte $01, $02, $04, $08, $10, $20, $40, $80
; wk_mt: tmp1 = a 16 bit pixel (tmp2 = its high byte): A = pixel / 16 (0 for a negative one).
wk_mt:
    lda tmp2
    bmi @z
    asl a
    asl a
    asl a
    asl a
    sta tmp2
    lda tmp1
    lsr a
    lsr a
    lsr a
    lsr a
    ora tmp2
    rts
@z: lda #0
    rts
weak_hit:
    sta tmp3                                        ; the Weapon
    lda cb_x0
    sta tmp1
    lda cb_x0+1
    sta tmp2
    jsr wk_mt
    sta ptr1                                        ; the first Metatile column of the box
    lda cb_x0
    clc
    adc cb_xs
    sta tmp1
    lda cb_x0+1
    adc #0
    sta tmp2
    jsr wk_mt
    sta ptr1+1                                      ; the last
    lda cb_y0
    sta tmp1
    lda cb_y0+1
    sta tmp2
    jsr wk_mt
    sta ptr2
    lda cb_y0
    clc
    adc cb_ys
    sta tmp1
    lda cb_y0+1
    adc #0
    sta tmp2
    jsr wk_mt
    sta ptr2+1
    ldx #0
@e: lda _ov_list+5,x
    cmp #16
    bcc @n                                          ; a gate of a real Ability, or an unused entry is $FF
    cmp #$FF
    beq @n
    tay
    lda _weak_by-16,y
    cmp tmp3
    bne @n                                          ; another Weapon breaks it
    tya
    and #7
    sta tmp1
    tya
    lsr a
    lsr a
    lsr a
    sta tmp2                                        ; the byte of the mask
    stx tmp4                                        ; the entry
    ldx tmp1
    lda wk_bit,x
    sta tmp1                                        ; the bit
    ldx tmp2
    lda _ability_mask,x
    and tmp1
    bne @nx                                         ; broken already
    ldx tmp4
    lda ptr1+1                                      ; box last column < region first column
    cmp _ov_list,x
    bcc @nx
    lda _ov_list+2,x                                ; region last column = x + w - 1 < box first column
    sec
    sbc #1
    clc
    adc _ov_list,x
    cmp ptr1
    bcc @nx
    lda ptr2+1
    cmp _ov_list+1,x
    bcc @nx
    lda _ov_list+3,x
    sec
    sbc #1
    clc
    adc _ov_list+1,x
    cmp ptr2
    bcc @nx
    ldx tmp2
    lda _ability_mask,x
    ora tmp1
    sta _ability_mask,x
@nx:
    ldx tmp4
@n: txa
    clc
    adc #7
    tax
    cmp #OV_ENTRIES * 7                             ; the entries of the game (save_record.inc, task 29 part C4)
    bcc @e
    rts
