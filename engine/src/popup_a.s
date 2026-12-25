; Task 15A.1 (the --popup probe ROM only, -D POPUP; code bank 7 with popup.c): one entry of the PPU ring buffer written in assembler, because the C ppu_queue costs about 60 cycles a byte (budget of a draw frame: 800; docs/engineering-notes/task-15a/15A.1-popup-probe.md).
; unsigned char pp_seg(void): queues the entry [pps_len][pps_addr hi][pps_addr lo][pps_len data bytes] at ppu_tail, as ppu_queue does (frame.h; the ring has PPU_BUF_SIZE = 128 bytes, one slot stays empty,
; the entry is published with one store of ppu_tail). The data are pps_val repeated when pps_src's high byte is 0, else the bytes at pps_src. Returns A = 1, or 0 (nothing queued) when the ring is too full.
; The globals are C variables of popup.c. A run that does not wrap the ring is a plain loop (12 cycles a byte for a fill, 20 for a copy), one that wraps masks every index (about 19 and 27).
.export _pp_seg, _pp_cells, pp_cells_end
.importzp tmp1, tmp2, tmp3, tmp4
; Task 15A.2 part 2a-fix: the popup's variables (popup.c) are overlays, not RAM of their own (.kiro/specs/nes-adventure-engine/ram-budget.md, "Message_Popup overlays"). The draw and hold variables lie in stream_buf
; (74 bytes, stream.s): nothing writes it while a popup is open, and popup.c opens a popup only with no Streaming entry pending. The restore's queue_column and queue_row build into stream_buf,
; so the variables that the close still uses lie on message.c's draw variables of show() (the Message_Screen, which never runs while a popup is open).
.import _stream_buf, _s_txt, _s_c0, _s_len, _s_vfirst
.export _pp_h, _pp_top, _pp_off, _pp_ncells, _pp_ntbit, _pp_lines, _pp_text, _pp_ev_top, _pp_ev_bot, _p_off, _p_u, _place_t0, _place_f, _place_best
.export _pps_addr, _pps_len, _pps_val, _pps_src, _pr_base, _pr_fill, _pr_tl, _pr_c0, _pr_k0, _pr_k1, _pr_text, _pr_kind, _pp_r, _pp_new, _pp_a, _line_text
; Task 15A.3: pop_ab_id = ability_table - 2 (no RAM, no code): popup_ability reads the id of a row as pop_ab_id[i] and its message id as ability_table[i].
.import _ability_table
.export _pop_ab_id
_pop_ab_id = _ability_table - 2
.export _pp_abase, _pp_g0, _pp_groups1, _pp_groups2, _pp_t, _pp_vert, _pp_first, _pp_count
_pp_h        = _stream_buf + 0
_pp_top      = _stream_buf + 1
_pp_off      = _stream_buf + 2
_pp_ncells   = _stream_buf + 3
_pp_ntbit    = _stream_buf + 4
_pp_lines    = _stream_buf + 5
_pp_text     = _stream_buf + 6
_pp_ev_top   = _stream_buf + 7
_pp_ev_bot   = _stream_buf + 8
_p_off       = _stream_buf + 9
_p_u         = _stream_buf + 10
_place_t0    = _stream_buf + 11
_place_f     = _stream_buf + 12
_place_best  = _stream_buf + 13
_pps_addr    = _stream_buf + 14     ; 2 bytes
_pps_len     = _stream_buf + 16
_pps_val     = _stream_buf + 17
_pps_src     = _stream_buf + 18     ; 2 bytes
_pr_base     = _stream_buf + 20     ; 2 bytes
_pr_fill     = _stream_buf + 22
_pr_tl       = _stream_buf + 23
_pr_c0       = _stream_buf + 24
_pr_k0       = _stream_buf + 25
_pr_k1       = _stream_buf + 26
_pr_text     = _stream_buf + 27     ; 2 bytes
_pr_kind     = _stream_buf + 29
_pp_r        = _stream_buf + 30
_pp_new      = _stream_buf + 31
_pp_a        = _stream_buf + 32
_line_text   = _stream_buf + 33     ; 3 pointers, 6 bytes
_pp_abase    = _stream_buf + 39     ; 2 bytes
_pp_g0       = _stream_buf + 41
_pp_groups1  = _stream_buf + 42
_pp_groups2  = _stream_buf + 43     ; the last of 44 bytes; stream_buf has 74 (STREAM_BUF_SIZE)
_pp_t        = _s_c0
_pp_vert     = _s_vfirst
_pp_first    = _s_txt               ; 2 bytes (a pointer there)
_pp_count    = _s_len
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
    lda k
    cmp #29
    bcs @rest               ; the right edge: cells 29 on are one run of the table _pr_rt (at most RUN_MAX, one page)
    cmp #3
    bcs @mid
    lda e                   ; the left edge: cells 0 to 2 are one run of the table _pr_lt
    cmp #3
    bcc @rest
    lda #3
    sta e
    bne @rest
@mid:
    lda e                   ; the middle (cells 3 to 28): the text or the fill
    cmp #29
    bcc @mid2
    lda #29
    sta e
@mid2:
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
    lda k
    cmp #29
    bcs @right
    cmp #3
    bcc @left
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
    jmp @addr
@left:
    lda _pr_kind            ; 4 bytes a row kind: the source is edge_l + 4 kind + k
    asl a
    asl a
    clc
    adc k
    adc #<edge_l
    sta _pps_src
    lda #>edge_l
    adc #0
    sta _pps_src+1
    jmp @addr
@right:
    sec
    sbc #29                 ; A = k - 29
    sta te                  ; (te, the end of the text, is not needed any more)
    lda _pr_kind
    asl a
    asl a
    clc
    adc te
    adc #<edge_r
    sta _pps_src
    lda #>edge_r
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
; The cells outside the middle, 4 bytes a row kind (0 text/blank/fill row, 1 top row, 2 bottom row; the padding byte is never read): the left cells 0 to 2 and the right cells 29 on (the cells outside the border hold Tile 0).
; The Tile numbers are those of nesbuild/popup_frame.py: 120 TL, 121 TR, 122 BL, 123 BR, 124 side, 125 rule.
edge_l:
    .byte 0, 0, 124, 0
    .byte 0, 0, 120, 0
    .byte 0, 0, 122, 0
edge_r:
    .byte 124, 0, 0, 0
    .byte 121, 0, 0, 0
    .byte 123, 0, 0, 0
