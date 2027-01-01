; The fine-grained HUD bars (task 31.4; R45.3, R56.7, R57.10; docs/spec-proposals/levitate-bar.md): the Health bar and the Mana bar with `partial_fill`, and the Levitate bar. Code bank 11 (a code bank of the
; --game ROM, loaded when hud.yaml has a partial-fill bar or a levitate_bar), linked only with -D HUD_FILL, so every other ROM keeps its bytes. hud_a.s (code bank 8) calls it through the bank trampoline
; (the stubs _hud_fill_frame and _hud_fill_all in the fixed bank, at the end of hud_a.s). Bank 8 is mapped at the same $8000 window, so nothing of hud_a.s can be called from here: the ring writer is repeated.
;
; The fill rule (R45.3): pixels = ceil(value * width * 8 / maximum), limited to width * 8 - 1 unless value = maximum, made with integer arithmetic only (an 8 x 8 multiply, a rounding term of maximum - 1, an 8 step division: value <= maximum keeps the quotient
; within a byte); 0 for a value of 0, the whole bar (width * 8) for a value of the maximum or more. Tile k of the bar (0 based) is `tile + clamp(pixels - 8 k, 0, 8)` (a set of 9 Tiles: 0 empty to 8 full).
; The bar is "drawn" as a pixel count that is not kept: Health and Mana keep the value and the maximum that the bar shows (hud_hp, hud_mx; hud_mn, hud_mm), and the pixels of those are made again when
; the value or the maximum differs from them, so a change of value that keeps the pixel count queues nothing. The Levitate bar keeps its pixel count (hud_lev_px, the one new byte).
; Only the Tiles between the old and the new lit pixel count are sent (one ring entry, at most width + 6 units of the frame's HUD budget); a bar that does not fit the budget or the ring waits (the shown
; values stay as they are, the next frame tries again; the Levitate bar also sets its dirty bit HUD_D_LEV, $80, while it waits). One bar queues a frame, in the order Health, Mana, Levitate.
; hud_fill_frame runs at the end of hud_update, when no other element queued data in that frame; hud_fill_all draws every partial bar straight to the PPU with the Room load (rendering off).
; Zero page used: tmp1 to tmp4, ptr1, ptr2, sreg (the caller, hud_a.s, holds nothing there across the call).
.ifdef HUD_FILL
.ifdef GAME
.include "config_generated.inc"                         ; LEVITATE_FRAMES (the size of the Levitate_Charge, the Levitate bar's maximum)
.export hud_fill_frame, hud_fill_all
.import _hud_table, _ph_health, _ph_max_health, _hud_hp, _hud_mx, _hud_nseg, _hud_nfull, _hud_budget, _hud_dirty, _ppu_buf
.importzp _ppu_head, _ppu_tail, tmp1, tmp2, tmp3, tmp4, ptr1, ptr2, sreg
.ifdef MANA
.import _hud_mana_table, _wpn_mana, _wpn_mana_max, _hud_mn, _hud_mm, _hud_mns, _hud_mnf
.endif
.ifdef LEVITATE_BAR
.import _hud_lev_table, _ph_lev_charge, _hud_lev_px
.endif
PPU_ADDR = $2006
PPU_DATA = $2007
HUD_D_LEV  = $80
FL_BAR     = $02
T_FLAGS    = 0                                          ; the hud table (hud_a.s)
T_BAR_X    = 4
T_BAR_Y    = 5
T_BAR_W    = 6
T_BAR_SEG  = 7
T_BAR_TILE = 8
.macro RINC
    inx
    bpl :+
    ldx #0
:
.endmacro
; GEOM x, y, width, tile: the bar's geometry from the three table bytes: tmp3 = width * 8 (the pixels of the full bar), sreg = the low byte of the address of its first Tile (y * 32 + x: the band has
; 6 rows, so there is no carry), sreg + 1 = the first Tile of its set.
.macro GEOM px, py, pw, pt
    lda pw
    asl
    asl
    asl
    sta tmp3
    lda py
    asl
    asl
    asl
    asl
    asl
    clc
    adc px
    sta sreg
    lda pt
    sta sreg + 1
.endmacro
; The Tiles of the bar, ptr2 of them, from tmp1 (the lit pixels left for the first Tile of the run) and sreg + 1 (the first Tile of the set): the full Tiles (tile + 8), one Tile of the partial count (tile +
; pixels & 7) and the empty Tiles (tile), as three runs; into the ring at X, or straight to the PPU. Clobbers A, Y, tmp2.
.macro FILL_TILES ring
.local nofull, noempty, frun, erun, cap
    lda tmp1
    lsr
    lsr
    lsr
    cmp ptr2
    bcc cap
    lda ptr2                                            ; at most the Tiles of the run
cap:
    sta tmp2                                            ; the full Tiles
    tay
    beq nofull
    lda sreg + 1
    clc
    adc #8
frun:
.if ring
    sta _ppu_buf,x
    RINC
.else
    sta PPU_DATA
.endif
    dey
    bne frun
nofull:
    lda ptr2
    sec
    sbc tmp2                                            ; the Tiles after the full ones
    beq noempty
    tay
    lda tmp1
    and #7
    clc
    adc sreg + 1
.if ring
    sta _ppu_buf,x
    RINC
.else
    sta PPU_DATA
.endif
    dey
    beq noempty                                         ; (the partial Tile was the last one)
    lda sreg + 1
erun:
.if ring
    sta _ppu_buf,x
    RINC
.else
    sta PPU_DATA
.endif
    dey
    bne erun
noempty:
.endmacro
.segment "BANK11"
; fill_px: A = value, X = maximum, tmp3 = the pixels of the full bar (width * 8, at most 248) -> A = min(ceil(value * tmp3 / maximum), tmp3 - 1), 0 for a value of 0, tmp3 for a value of the maximum or more.
; Clobbers X, tmp1, tmp2, tmp4. (The cycles: 25 for the three shortcuts, about 400 otherwise.)
fill_px:
    cmp #1
    bcc @zero
    stx tmp2
    cmp tmp2
    bcs @full
    sta tmp1                                            ; 0 < value < maximum: tmp1 = the multiplier
    lda #0
    ldx #8
    lsr tmp1
@m: bcc @s
    clc
    adc tmp3
@s: ror
    ror tmp1
    dex
    bne @m                                              ; A:tmp1 = value * tmp3
    tax
    lda tmp2
    sec
    sbc #1
    sta tmp4
    lda tmp1
    clc
    adc tmp4                                            ; + (maximum - 1) rounds the quotient up
    sta tmp1
    txa
    adc #0                                              ; A = the high byte, below maximum (the sum is below 256 * maximum)
    ldx #8
@d: asl tmp1
    rol
    bcs @sub
    cmp tmp2
    bcc @n
@sub:
    sbc tmp2                                            ; (C is set)
    inc tmp1                                            ; the quotient bit
@n: dex
    bne @d
    lda tmp1
    cmp tmp3                                            ; the clamp: a value below the maximum never lights the whole bar
    bcc @ok
    lda tmp3
    sbc #1                                              ; (C is set)
@ok:
    rts
@full:
    lda tmp3
    rts
@zero:
    lda #0
    rts
; fill_run: ptr1 = the lit pixels now, ptr1 + 1 = the pixels that the bar shows, tmp3 = the pixels of the full bar, sreg = the low address of the bar, sreg + 1 = the first Tile of its set. Queues the Tiles
; that change as one ring entry: C set when the entry did not fit (the frame's budget or the ring), nothing queued; else C clear and Y = 1 when an entry was queued, 0 when the pixel count is the same.
; Clobbers A, X, tmp1, tmp2, tmp4, ptr2.
fill_run:
    ldy #0
    lda ptr1
    cmp ptr1 + 1
    bne fr_diff
    clc                                                 ; the same pixel count: nothing to send
    rts
fr_diff:
    lda ptr1 + 1
    ldy ptr1
    cmp ptr1
    bcc fr_s                                              ; shown < now: the low pixel count is the one shown
    lda ptr1
    ldy ptr1 + 1
fr_s: and #$F8                                            ; A = 8 * the first Tile that differs, Y = the high pixel count
    sta tmp1
    lsr
    lsr
    lsr
    sta ptr2 + 1                                        ; the first Tile that differs
    tya
    lsr
    lsr
    lsr
    sta tmp2                                            ; the last Tile that differs (at most the last Tile of the bar)
    lda tmp3
    lsr
    lsr
    lsr
    tax
    dex
    cpx tmp2
    bcs fr_k
    stx tmp2
fr_k: lda tmp2
    sec
    sbc ptr2 + 1
    clc
    adc #1
    sta ptr2                                            ; the Tiles in the entry
    lda ptr1
    sec
    sbc tmp1
    sta tmp1                                            ; the lit pixels left for the first Tile of the entry
    lda ptr2
    clc
    adc #6                                              ; the flush units of the entry (HUD_ENTRY_OVERHEAD)
    sta tmp4
    lda _hud_budget
    cmp tmp4
    bcc fr_defer
    lda _ppu_head                                       ; the ring has the entry's data + 3 bytes free (hud_open of hud_a.s)
    clc
    sbc _ppu_tail
    and #$7F
    sec
    sbc #3
    bcc fr_defer
    cmp ptr2
    bcs fr_ok
fr_defer:
    sec
    rts
fr_ok:
    ldx _ppu_tail
    lda ptr2
    sta _ppu_buf,x
    RINC
    lda #$20
    sta _ppu_buf,x
    RINC
    lda sreg
    clc
    adc ptr2 + 1
    sta _ppu_buf,x
    RINC
    FILL_TILES 1
    stx _ppu_tail                                       ; publish the entry with one store
    lda _hud_budget
    sec
    sbc tmp4
    sta _hud_budget
    ldy #1
    clc
    rts
; fill_direct: the whole bar straight to the PPU (rendering off): ptr1 = the lit pixels, tmp3, sreg as above.
fill_direct:
    lda #$20
    sta PPU_ADDR
    lda sreg
    sta PPU_ADDR
    lda ptr1
    sta tmp1
    lda tmp3
    lsr
    lsr
    lsr
    sta ptr2
    FILL_TILES 0
    rts
; void hud_fill_frame(void): the end of hud_update. One step a frame, in the order Health, Mana, Levitate; a bar with a pixel count to draw (want differs from drawn) draws first, else a bar whose value or
; maximum differs from what it shows makes its pixel count (the divide, the dearest part: a frame of its own). Health: want hud_nseg, drawn hud_nfull; Mana: want hud_mns, drawn hud_mnf (bytes that a
; segmented bar uses and a partial one does not). The Levitate bar has no want: the pixel count is a table look-up (hud_lev_px_tab) and it is drawn the same frame.
hud_fill_frame:
    lda _hud_table + T_FLAGS                            ; ---- the Health bar: a partial bar has segment_size 0
    and #FL_BAR
    beq @mana
    lda _hud_table + T_BAR_SEG
    bne @mana
    lda _hud_nseg
    cmp _hud_nfull
    bne @hdraw
    lda _ph_health
    cmp _hud_hp
    bne @hmake
    lda _ph_max_health
    cmp _hud_mx
    beq @mana
@hmake:
    lda _hud_table + T_BAR_W
    asl
    asl
    asl
    sta tmp3
    lda _ph_health
    ldx _ph_max_health
    jsr fill_px
    sta _hud_nseg
    lda _ph_health
    sta _hud_hp
    lda _ph_max_health
    sta _hud_mx
    rts
@hdraw:
    GEOM _hud_table + T_BAR_X, _hud_table + T_BAR_Y, _hud_table + T_BAR_W, _hud_table + T_BAR_TILE
    lda _hud_nseg
    sta ptr1
    lda _hud_nfull
    sta ptr1 + 1
    jsr fill_run
    bcs @out                                            ; no room in this frame: the next frame tries again
    lda _hud_nseg
    sta _hud_nfull
@out:
    rts
@mana:
.ifdef MANA
    lda _hud_mana_table + 2                             ; ---- the Mana bar (width 0: none; segment_size 0: partial)
    beq @lev
    lda _hud_mana_table + 3
    bne @lev
    lda _hud_mns
    cmp _hud_mnf
    bne @mdraw
    lda _wpn_mana
    cmp _hud_mn
    bne @mmake
    lda _wpn_mana_max
    cmp _hud_mm
    beq @lev
@mmake:
    lda _hud_mana_table + 2
    asl
    asl
    asl
    sta tmp3
    lda _wpn_mana
    ldx _wpn_mana_max
    jsr fill_px
    sta _hud_mns
    lda _wpn_mana
    sta _hud_mn
    lda _wpn_mana_max
    sta _hud_mm
    rts
@mdraw:
    GEOM _hud_mana_table + 0, _hud_mana_table + 1, _hud_mana_table + 2, _hud_mana_table + 4
    lda _hud_mns
    sta ptr1
    lda _hud_mnf
    sta ptr1 + 1
    jsr fill_run
    bcs @out
    lda _hud_mns
    sta _hud_mnf
    rts
.endif
@lev:
.ifdef LEVITATE_BAR
    ldx _ph_lev_charge                                  ; ---- the Levitate bar: the charge over LEVITATE_FRAMES; it shows _hud_lev_px pixels
.if LEVITATE_FRAMES < 255                                ; (with 255 every charge byte is in range: #256 does not assemble)
    cpx #LEVITATE_FRAMES + 1
    bcc @lv
    ldx #LEVITATE_FRAMES
.endif
@lv:
    lda hud_lev_px_tab,x
    cmp _hud_lev_px
    beq @lsame
    sta ptr1
    GEOM _hud_lev_table + 0, _hud_lev_table + 1, _hud_lev_table + 2, _hud_lev_table + 3
    lda _hud_lev_px
    sta ptr1 + 1
    jsr fill_run
    bcs @wait
    lda ptr1
    sta _hud_lev_px
@lsame:
    lda _hud_dirty
    and #<~HUD_D_LEV
    sta _hud_dirty
    rts
@wait:
    lda _hud_dirty
    ora #HUD_D_LEV                                      ; the Levitate bar waits for the budget or the ring
    sta _hud_dirty
.endif
    rts
; void hud_fill_all(void): the Room load (rendering off): every partial bar straight to the PPU, marked as shown.
hud_fill_all:
    lda _hud_table + T_FLAGS
    and #FL_BAR
    beq @mana
    lda _hud_table + T_BAR_SEG
    bne @mana
    GEOM _hud_table + T_BAR_X, _hud_table + T_BAR_Y, _hud_table + T_BAR_W, _hud_table + T_BAR_TILE
    lda _ph_health
    ldx _ph_max_health
    jsr fill_px
    sta ptr1
    sta _hud_nseg
    sta _hud_nfull
    jsr fill_direct
    lda _ph_health
    sta _hud_hp
    lda _ph_max_health
    sta _hud_mx
@mana:
.ifdef MANA
    lda _hud_mana_table + 2
    beq @lev
    lda _hud_mana_table + 3
    bne @lev
    GEOM _hud_mana_table + 0, _hud_mana_table + 1, _hud_mana_table + 2, _hud_mana_table + 4
    lda _wpn_mana
    ldx _wpn_mana_max
    jsr fill_px
    sta ptr1
    sta _hud_mns
    sta _hud_mnf
    jsr fill_direct
    lda _wpn_mana
    sta _hud_mn
    lda _wpn_mana_max
    sta _hud_mm
.endif
@lev:
.ifdef LEVITATE_BAR
    GEOM _hud_lev_table + 0, _hud_lev_table + 1, _hud_lev_table + 2, _hud_lev_table + 3
    ldx _ph_lev_charge
.if LEVITATE_FRAMES < 255                                ; (with 255 every charge byte is in range: #256 does not assemble)
    cpx #LEVITATE_FRAMES + 1
    bcc @lv
    ldx #LEVITATE_FRAMES
.endif
@lv:
    lda hud_lev_px_tab,x
    sta ptr1
    sta _hud_lev_px
    jsr fill_direct
.endif
    rts
.ifdef LEVITATE_BAR
; hud_lev_px_tab: the lit pixels of the Levitate bar for each charge 0 to LEVITATE_FRAMES, ceil(charge * width * 8 / LEVITATE_FRAMES) limited to width * 8 - 1 below the full charge, made by the assembler (LEVITATE_BAR_PX = width * 8, from the Build_Tool).
hud_lev_px_tab:
.repeat LEVITATE_FRAMES + 1, I
    .byte .min((I * LEVITATE_BAR_PX + LEVITATE_FRAMES - 1) / LEVITATE_FRAMES, LEVITATE_BAR_PX - 1 + I / LEVITATE_FRAMES)
.endrepeat
.endif
.endif
.endif
