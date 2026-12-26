; The Tiles of the graded Light (fade experiment, docs/maintainer-notes/task-28/28.5-fade-experiment.md). Code bank 8 (the $8000 window), assembled only under -D LIGHTS with LIGHTS_FADE in config_generated.inc
; (a project with `lights: {fade: true}`); light_a.s (bank 6) calls lt_tiles through call_bank once for each Attribute byte that has cells to write (lt_wm not 0), after the byte itself is queued.
; lt_tiles writes the 4 Tiles of each quadrant of lt_wm of the byte at the cursor (lt_c, lt_r, lt_lo): the half-lit twin Metatile (map cell + LIGHTS_TWINS) where lt_hm says so, else the map's own cell (the
; dim twin: the source Tiles). Each cell is two entries of the generic PPU buffer (2 Tiles of a Tile row: 2, address high, address low, 2 Tiles) or, with bit 7 of lt_on (light_load, rendering off), direct writes.
; light_a.s has checked that the queue has the 44 free bytes of a byte with 4 cells. This file runs with bank 8 in the window, so it cannot call light_a.s: lb_slot, lb_rowptr and lb_put are copies of lt_slot,
; lt_rowptr and lt_put. Zero page: tmp1 to tmp3, ptr1, ptr3 (as light_a.s). Clobbers A, X, Y.
.include "config_generated.inc"                     ; LIGHTS_TWINS
.importzp tmp1, tmp2, tmp3, ptr1, ptr3, _stream_map, _ppu_tail
.import _rl_orig, _rl_h, _col_mode, _col_rowlo, _col_rowhi, _ppu_buf, _stream_mirror, _mt_tl, _mt_tr, _mt_bl, _mt_br
.import lt_c, lt_r, lt_lo, lt_hm, lt_wm, lt_on
.export lt_tiles
PPUADDR = $2006
PPUDATA = $2007
PPUSTATUS = $2002
.segment "BANK8"
lt_tiles:
    lda #0
    sta ptr1+1
@q:
    ldx ptr1+1
    lda lb_bit,x
    and lt_wm
    beq @nq
    jsr lb_cell
@nq:
    inc ptr1+1
    lda ptr1+1
    cmp #4
    bne @q
    rts
lb_bit:
    .byte 1, 2, 4, 8
lb_cell:
    lda ptr1+1
    lsr a
    clc
    adc lt_r
    sec
    sbc lt_lo
    sta tmp1                                        ; the Room row of the cell
    lda ptr1+1
    and #1
    clc
    adc lt_c
    sta tmp2                                        ; its Room column
    ldx tmp1
    jsr lb_rowptr
    sta ptr3
    sty ptr3+1
    ldy tmp2
    lda (ptr3),y                                    ; the map's cell: a dim twin
    sta ptr1
    ldx ptr1+1
    lda lb_bit,x
    and lt_hm
    beq :+
    lda ptr1
    clc
    adc #LIGHTS_TWINS
    sta ptr1                                        ; the half-lit twin
:   lda _stream_mirror
    bne @vert
    lda tmp2                                        ; the horizontal ring: ring column (c + orig) mod 32, nametable $2000 or $2400, tile row 4 + 2 * row
    clc
    adc _rl_orig
    and #31
    tax
    and #15
    asl a
    sta tmp3                                        ; the tile column
    txa
    and #16
    lsr a
    lsr a
    ora #$20
    sta tmp2                                        ; the nametable high byte
    lda tmp1
    asl a
    clc
    adc #4
    sta tmp1                                        ; the tile row
    jmp @addr
@vert:                                              ; the vertical ring: the slot of the row: page A ($2000, tile row 4 + 2 * slot) or page B ($2800, tile row 2 * (slot - 13))
    lda tmp2
    asl a
    sta tmp3
    lda tmp1
    jsr lb_slot
    cmp #13
    bcc @pa
    sbc #13
    asl a
    sta tmp1
    lda #$28
    sta tmp2
    jmp @addr
@pa:
    asl a
    clc
    adc #4
    sta tmp1
    lda #$20
    sta tmp2
@addr:
    lda tmp1                                        ; high byte = base + tile row / 8, low byte = (tile row mod 8) * 32 + tile column
    lsr a
    lsr a
    lsr a
    clc
    adc tmp2
    sta tmp2
    lda tmp1
    and #7
    asl a
    asl a
    asl a
    asl a
    asl a
    ora tmp3
    sta tmp3
    ldy ptr1
    lda _mt_tl,y
    sta ptr3
    lda _mt_tr,y
    sta ptr3+1
    lda tmp3
    jsr lb_row2
    ldy ptr1
    lda _mt_bl,y
    sta ptr3
    lda _mt_br,y
    sta ptr3+1
    lda tmp3
    ora #$20                                        ; the next Tile row (the tile row is even, so bit 5 is clear)
; A = the low address byte, tmp2 = the high byte, ptr3 and ptr3+1 = the two Tiles: one entry (2, high, low, 2 Tiles) or, with bit 7 of lt_on, two writes into the PPU.
lb_row2:
    sta tmp1
    bit lt_on
    bmi @direct
    ldx _ppu_tail
    cpx #124
    bcs @slow                                       ; the entry would wrap at the end of the 128 byte ring
    lda #2                                          ; the usual entry: straight stores (the 5 calls of the wrapping path cost about 110 cycles more)
    sta _ppu_buf,x
    lda tmp2
    sta _ppu_buf+1,x
    lda tmp1
    sta _ppu_buf+2,x
    lda ptr3
    sta _ppu_buf+3,x
    lda ptr3+1
    sta _ppu_buf+4,x
    txa
    clc
    adc #5
    and #$7F
    sta _ppu_tail
    rts
@slow:
    lda #2
    jsr lb_put
    lda tmp2
    jsr lb_put
    lda tmp1
    jsr lb_put
    lda ptr3
    jsr lb_put
    lda ptr3+1
    jsr lb_put
    stx _ppu_tail
    rts
@direct:
    lda PPUSTATUS
    lda tmp2
    sta PPUADDR
    lda tmp1
    sta PPUADDR
    lda ptr3
    sta PPUDATA
    lda ptr3+1
    sta PPUDATA
    rts
lb_put:
    sta _ppu_buf,x
    inx
    txa
    and #$7F
    tax
    rts
; A = Room row -> A = its ring slot (row mod 28 + rl_orig) mod 28 (lt_slot of light_a.s).
lb_slot:
    cmp #28
    bcc :+
    sbc #28
    bcs lb_slot
:   clc
    adc _rl_orig
    cmp #28
    bcc :+
    sbc #28
:   rts
; X = row -> A = low, Y = high byte of the pointer to the row's cells (lt_rowptr of light_a.s).
lb_rowptr:
    lda _col_mode
    bne @w16
    lda _col_rowhi,x
    tay
    lda _col_rowlo,x
    rts
@w16:
    txa
    lsr a
    lsr a
    lsr a
    lsr a
    sta tmp3
    txa
    asl a
    asl a
    asl a
    asl a
    clc
    adc _stream_map
    pha
    lda tmp3
    adc _stream_map+1
    tay
    pla
    rts
