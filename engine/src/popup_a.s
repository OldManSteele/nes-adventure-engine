; Task 15A.1 (the --popup probe ROM only, -D POPUP; code bank 7 with popup.c): one entry of the PPU ring buffer written in assembler, because the C ppu_queue costs about 60 cycles a byte (budget of a draw frame: 800; docs/engineering-notes/task-15a/15A.1-popup-probe.md).
; unsigned char pp_seg(void): queues the entry [pps_len][pps_addr hi][pps_addr lo][pps_len data bytes] at ppu_tail, as ppu_queue does (frame.h; the ring has PPU_BUF_SIZE = 128 bytes, one slot stays empty,
; the entry is published with one store of ppu_tail). The data are pps_val repeated when pps_src's high byte is 0, else the bytes at pps_src. Returns A = 1, or 0 (nothing queued) when the ring is too full.
; The globals are C variables of popup.c. A run that does not wrap the ring is a plain loop (12 cycles a byte for a fill, 20 for a copy), one that wraps masks every index (about 19 and 27).
.export _pp_seg, _pp_cells, pp_cells_end
.import _pr_base, _pp_off, _pr_fill, _pr_tl, _pr_c0, _pr_text, _pr_k0, _pr_k1
.importzp tmp1, tmp2, tmp3, tmp4
.import _pps_addr, _pps_len, _pps_val, _pps_src
.import _ppu_buf
.importzp _ppu_head, _ppu_tail, ptr1
PPU_MASK = $7F
RUN_MAX  = 12
.segment "BANK7"
_pp_seg:
    lda _ppu_head
    sec
    sbc _ppu_tail
    sec
    sbc #1
    and #PPU_MASK           ; free bytes
    sec
    sbc #3
    bcs @ok1
    jmp @full
@ok1:
    cmp _pps_len            ; free - 3 >= len
    bcs @ok2
    jmp @full
@ok2:
    ldx _ppu_tail
    lda _pps_len
    sta _ppu_buf,x
    inx
    txa
    and #PPU_MASK
    tax
    lda _pps_addr+1
    sta _ppu_buf,x
    inx
    txa
    and #PPU_MASK
    tax
    lda _pps_addr
    sta _ppu_buf,x
    inx
    txa
    and #PPU_MASK
    tax
    ldy _pps_len
    lda _pps_src+1
    bne @copy
    ; fill
    txa
    clc
    adc _pps_len
    cmp #$81
    bcs @fill_wrap          ; x + len > 128: the run wraps
    lda _pps_val
@f1:
    sta _ppu_buf,x
    inx
    dey
    bne @f1
    jmp @done_x
@fill_wrap:
    lda _pps_val
@f2:
    sta _ppu_buf,x
    inx
    pha
    txa
    and #PPU_MASK
    tax
    pla
    dey
    bne @f2
    jmp @done_x
@copy:
    lda _pps_src
    sta ptr1
    lda _pps_src+1
    sta ptr1+1
    txa
    clc
    adc _pps_len
    cmp #$81
    bcs @copy_wrap
    ldy #0
@c1:
    lda (ptr1),y
    sta _ppu_buf,x
    inx
    iny
    cpy _pps_len
    bne @c1
    jmp @done_x
@copy_wrap:
    ldy #0
@c2:
    lda (ptr1),y
    sta _ppu_buf,x
    inx
    txa
    and #PPU_MASK
    tax
    iny
    cpy _pps_len
    bne @c2
@done_x:
    txa
    and #PPU_MASK
    sta _ppu_tail           ; publish the whole entry with one store
    lda #1
    ldx #0
    rts
@full:
    lda #0
    tax
    rts
; void pp_cells(void): queues ONE run of the cells [pr_k0, pr_k1) of one Tile row (and moves pr_k0 behind it; the caller calls again until pr_k0 = pr_k1) (pr_base = the address of column 0 of the Camera's page; the cells k < 32 - pp_off are in that page from column pp_off on, the rest in the other
; page from column 0), a run being at most RUN_MAX cells of one source and one page: the line of text (pr_tl Tiles, pr_text, from cell pr_c0) is copied, every other cell is pr_fill.
.segment "BANK7"
pb = tmp1
te = tmp2
k  = tmp3
e  = tmp4
_pp_cells:
    sec
    lda #32
    sbc _pp_off
    sta pb
    clc
    lda _pr_c0
    adc _pr_tl
    sta te
    lda _pr_k0
    sta k
    lda k
    cmp _pr_k1
    bcc @go
    jmp pp_cells_end
@go:
    lda _pr_k1
    sta e
    lda k
    clc
    adc #RUN_MAX            ; at most RUN_MAX cells in one call: a draw frame costs 366 to 1,023 cycles (mean 694); a shorter run does not get under 800: the setup of a row and the call of popup_frame are about 450 of it
    cmp e
    bcs @capped
    sta e
@capped:
    lda k
    cmp pb
    bcs @nopb
    lda pb
    cmp e
    bcs @nopb
    sta e
@nopb:
    lda _pr_tl
    beq @rest
    lda k
    cmp _pr_c0
    bcs @ge
    lda _pr_c0
    cmp e
    bcs @rest
    sta e
    bcc @rest
@ge:
    lda k
    cmp te
    bcs @rest
    lda te
    cmp e
    bcs @rest
    sta e
@rest:
    sec
    lda e
    sbc k
    sta _pps_len
    lda _pr_fill
    sta _pps_val
    lda #0
    sta _pps_src+1
    lda _pr_tl
    beq @addr
    lda k
    cmp _pr_c0
    bcc @addr
    cmp te
    bcs @addr
    sec
    sbc _pr_c0
    clc
    adc _pr_text
    sta _pps_src
    lda _pr_text+1
    adc #0
    sta _pps_src+1
@addr:
    lda k
    cmp pb
    bcs @other
    clc
    adc _pp_off
    clc
    adc _pr_base
    sta _pps_addr
    lda _pr_base+1
    adc #0
    sta _pps_addr+1
    jmp @emit
@other:
    sec
    sbc pb
    clc
    adc _pr_base
    sta _pps_addr
    lda _pr_base+1
    adc #0
    eor #4
    sta _pps_addr+1
@emit:
    jsr _pp_seg
    lda e
    sta _pr_k0              ; the cursor: the next call queues the next run
pp_cells_end:
    rts
