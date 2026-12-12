; The arena's explosion in assembler (engine fix list item 13; the C version cost about 10,000 cycles a pass with 5 Enemies). Built only with -D ARENA, code bank 2 (reached through
; the bank trampoline of tour.c, wrapped-call), no RAM of its own: the state is the caller's blast_t (explode.h; x, y: 2 bytes each at 0 and 2, t 4, slot 5, room 6, shot 7).
; explode_frame follows the Player projectile of kind BLAST_KIND and draws the explosion exactly as the C version did (the rules are in explode.c): OAM entries 56 to 63, 8 Sprites on a ring
; of radius ex_r[t] (and 3/4 of it on the diagonals), hidden when the x is outside 0 to 248 or the y outside 31 to 231 (16 bit, signed). ex_r, ex_kind and ex_frames are in explode.c
; (generated constants of the build); pool_has_free stays there.
; Scratch (the cc65 zero page, free between two C statements): ptr1 the blast_t until the center is read, then ptr1 to ptr1+4 the offsets 0, d, r, -d, -r (r the ring radius, d = 3/4 of it);
; ptr3+1 the Sprite x; ptr4 the x of the center less the Camera and 4 (Sprite x origin); tmp1 and tmp2 its y less the Camera plus 27; tmp3 the OAM byte offset; tmp4 the Sprite number.
.export _explode_frame
.import _ex_r, _ex_kind, _ex_frames
.import _proj_kind, _proj_xlo, _proj_xhi, _proj_ylo, _proj_yhi, _rl_index, _ph_paused, _cam_x, _vcam_y, _oam_buf
.importzp ptr1, ptr2, ptr3, ptr4, tmp1, tmp2, tmp3, tmp4
.assert ptr4 + 2 = tmp1, error, "ptr4 and tmp1 are not contiguous"
.assert ptr1 + 2 = ptr2, error, "ptr1 and ptr2 are not contiguous"
.assert ptr2 + 2 = ptr3, error, "ptr2 and ptr3 are not contiguous"
.assert ptr3 + 2 = ptr4, error, "ptr3 and ptr4 are not contiguous"
EX_NONE   = $FF
EX_FIRST  = 56
EX_TILE   = 1
EX_ATTR   = 1
EX_TOP    = 31                                      ; OAM Y of Room pixel row 0 (arena_draw.c AD_TOP)
EX_BYADD  = EX_TOP - 4
OAM_BASE  = EX_FIRST * 4
V         = ptr1                                    ; the offsets 0, d, r, -d, -r
SXL       = ptr3 + 1
BXL       = ptr4
BXH       = ptr4 + 1
BYL       = tmp1
BYH       = tmp2
.segment "BANK2"
.proc ex_hide                                       ; entries 56 to 63: Y = $FF
    ldx #28
    lda #$FF
@l: sta _oam_buf + OAM_BASE, x
    dex
    dex
    dex
    dex
    bpl @l
    rts
.endproc
_explode_frame:
    sta ptr1
    stx ptr1 + 1
    ldy #6
    lda (ptr1), y
    cmp _rl_index
    beq @same
    lda _rl_index                                   ; a Room change ends a tracked projectile and an explosion
    sta (ptr1), y
    lda #EX_NONE
    ldy #5
    sta (ptr1), y
    ldy #4
    lda (ptr1), y
    beq @same
    lda #0
    sta (ptr1), y
    jsr ex_hide
@same:
    ldy #5
    lda (ptr1), y                                   ; slot
    cmp #EX_NONE
    beq @noslot
    tax
    lda _proj_kind, x
    cmp _ex_kind
    beq @follow
    lda #EX_NONE                                    ; the slot is free: it detonated
    sta (ptr1), y
    ldy #4
    lda _ex_frames
    sta (ptr1), y
    jmp @tcheck
@noslot:
    ldy #7
    lda (ptr1), y                                   ; a shot this pass: look for a new projectile of the kind
    beq @tcheck
    ldx #0
@find:
    lda _proj_kind, x
    cmp _ex_kind
    beq @found
    inx
    cpx #4
    bne @find
    jmp @tcheck
@found:
    txa
    ldy #5
    sta (ptr1), y
@follow:                                            ; X = the slot: the center pixel (12.4 fixed point) = (hi << 4) | (lo >> 4)
    lda _proj_xhi, x
    sta tmp1
    asl a
    asl a
    asl a
    asl a
    sta tmp2
    lda _proj_xlo, x
    lsr a
    lsr a
    lsr a
    lsr a
    ora tmp2
    ldy #0
    sta (ptr1), y
    lda tmp1
    lsr a
    lsr a
    lsr a
    lsr a
    iny
    sta (ptr1), y
    lda _proj_yhi, x
    sta tmp1
    asl a
    asl a
    asl a
    asl a
    sta tmp2
    lda _proj_ylo, x
    lsr a
    lsr a
    lsr a
    lsr a
    ora tmp2
    iny
    sta (ptr1), y
    lda tmp1
    lsr a
    lsr a
    lsr a
    lsr a
    iny
    sta (ptr1), y
@tcheck:
    ldy #4
    lda (ptr1), y
    beq @ret
    ldx _ph_paused                                  ; a pause holds the explosion
    bne @draw
    sec
    sbc #1
    sta (ptr1), y
    bne @draw
    jmp ex_hide
@ret:
    rts
@draw:
    lda (ptr1), y
    tax
    lda _ex_r, x
    sta tmp3                                        ; r
    lsr a
    sta tmp4
    lsr a
    clc
    adc tmp4
    sta tmp4                                        ; d = (r >> 1) + (r >> 2)
    ldy #0                                          ; bx = x - cam_x - 4
    lda (ptr1), y
    sec
    sbc _cam_x
    sta BXL
    iny
    lda (ptr1), y
    sbc _cam_x + 1
    sta BXH
    lda BXL
    sec
    sbc #4
    sta BXL
    bcs @bx
    dec BXH
@bx:
    iny                                             ; by = y - vcam_y + 27
    lda (ptr1), y
    sec
    sbc _vcam_y
    sta BYL
    iny
    lda (ptr1), y
    sbc _vcam_y + 1
    sta BYH
    lda BYL
    clc
    adc #EX_BYADD
    sta BYL
    bcc @by
    inc BYH
@by:
    lda #0
    sta V
    lda tmp4
    sta V + 1
    eor #$FF
    clc
    adc #1
    sta V + 3
    lda tmp3
    sta V + 2
    eor #$FF
    clc
    adc #1
    sta V + 4
    lda #0
    sta tmp3                                        ; the OAM byte offset
    sta tmp4                                        ; the Sprite number
@loop:
    ldx tmp4
    ldy sel_x, x
    ldx #0
    lda V, y
    bpl @px
    dex
@px:
    clc
    adc BXL
    sta SXL
    txa
    adc BXH
    bne @hide                                       ; x below 0 or above 255
    lda SXL
    cmp #249
    bcs @hide
    ldx tmp4
    ldy sel_y, x                                    ; sy = by - off[(k + 2) & 7], the table holds the negated offsets
    ldx #0
    lda V, y
    bpl @py
    dex
@py:
    clc
    adc BYL
    pha
    txa
    adc BYH
    bne @hidep
    pla
    cmp #EX_TOP
    bcc @hide
    cmp #232
    bcs @hide
    ldy tmp3
    sta _oam_buf + OAM_BASE, y
    lda #EX_TILE
    sta _oam_buf + OAM_BASE + 1, y
    lda #EX_ATTR
    sta _oam_buf + OAM_BASE + 2, y
    lda SXL
    sta _oam_buf + OAM_BASE + 3, y
    jmp @next
@hidep:
    pla
@hide:
    ldy tmp3
    lda #$FF
    sta _oam_buf + OAM_BASE, y
@next:
    lda tmp3
    clc
    adc #4
    sta tmp3
    inc tmp4
    lda tmp4
    cmp #8
    beq @done
    jmp @loop
@done:
    rts
sel_x: .byte 0, 1, 2, 1, 0, 3, 4, 3                 ; the index in V of off[k]: 0, d, r, d, 0, -d, -r, -d
sel_y: .byte 4, 3, 0, 1, 2, 1, 0, 3                 ; the index in V of -off[(k + 2) & 7]
