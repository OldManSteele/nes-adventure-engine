; Scroll_Split with the MMC3 scanline IRQ (design 4.2, R45.10 to R45.12, task 2.3).
;
; Frame timeline (NTSC, scanline numbers as Mesen reports them):
;   vblank   NMI: split_nmi latches the Camera, sets scroll (0, 0), loads the HUD bank in CHR R0 and the Area
;            bank in R1, then loads the IRQ latch, reloads the counter and enables the IRQ. Once per frame.
;   line 46  The counter reaches zero on the A12 edge at dot 260. The IRQ is taken a few cycles later.
;   line 47  The last HUD scanline. The handler waits until its pixels are drawn (dot 256), then in the window
;            between dot 257 and the first tile fetch of line 48 (dot 321) writes the fine X scroll, the VRAM
;            address and the Area CHR pair. Nothing that changes what line 31 shows may be written before
;            dot 257: fine X applies to the pixels of the line being drawn, the VRAM address to its tiles.
;
; Why line 46 and not 47: the interrupt is taken about 20 dots after the edge, and the handler needs more than
; the 62 dots of horizontal blank. It would be too late. So the latch makes it fire one line early and a counted
; loop (split_delay) waits for the blank. Two constants, both found with the harness sweep (task 2.3 guide):
;   split_const_latch  IRQ on line (latch - 1)
;   split_const_delay  loops of the 5-cycle wait, so that the first window write lands just after dot 257
;
; The t register (temporary VRAM address) is written before the window: first $2006 sets the nametable bits,
; $2005 the vertical scroll. Neither changes what is drawn until the dot-257 copy. The window writes then are
;   $2005 X scroll   fine X now, coarse X into t
;   $2006 low byte   copies t into v
;   $8001            CHR R0 (select R0 was written before the window)
;
; Only R0 is switched in the window. The harness measured that writing R0 and then R1 does not fit: the second
; bank write lands at dot 339 and the tile fetches for the next line start at dot 321, so the first 8 pixels
; of the Playfield come from the wrong bank. The HUD therefore owns the 128 tiles of R0 ($00-$7F, the
; HUD bank) and uses no tile from R1 ($80-$FF); R1 holds the Area bank for the whole frame and is written in the
; NMI. This is a change to design 4.2 (HUD bank pair of 256 tiles); see the task 2.3 guide, open items.
;
; Second split (task 2.5, design 4.3, R45.17): in a Vertical_Scrolling Room the window of 12 Metatile rows can reach the
; end of the content ring (page B, Y = 239) before it ends. The PPU would go on to page A rows 0 to 5, the HUD. At the
; wrap point the handler must point the PPU at page A row 6 (v = $00C0), in the horizontal blank of the last line before
; the wrap, exactly like the first split. The distance d (1 to 191 Playfield scanlines before the wrap) comes from the
; Camera, which the NMI turns into three values for the handler:
;   d = 0      no second split. The IRQ stays off after the first one.
;   d >= 2     second IRQ. The first handler writes the latch d - 1 while the counter is still 0 (it reloads on the
;              next scanline) and enables the IRQ again. The second IRQ fires on line 46 + d, one line before the window
;              (line 47 + d), like the first one. The same dispatch handles both: _irq_phase is 0 in the first IRQ.
;   d = 1      the window is one scanline after the first one, too close for a second IRQ (a latch of 0 behaves
;              differently on the two MMC3 revisions). The first handler waits one scanline with a counted loop
;              (split_delay_d1) and writes. R45.17 allows "a second MMC3 scanline IRQ or a fixed delay".
; A Vertical_Scrolling Room is 16 Metatiles (one screen) wide, so the X scroll is 0 and the second split writes v = $00C0
; without regard to X. The first $2006 write only changes t and can come early; the second must land after dot 256.
;
; Interrupt safety (design rule 2): every write to $8000 in the NMI or the IRQ is followed by a restore from the
; RAM copy _mmc3_select, which the main code updates before it writes the register.

.export split_nmi, split_nmi_done, irq, irq_window_start, irq_v_written, irq_window_end, irq_exit
.export split_const_latch, split_const_delay, _split_setup, _split_start, _split_palette
.exportzp _camera_x, _camera_y, _camera_nt, _split_enable, _split_latch, _split_delay
.export irq_second, irq2_window_start, irq2_window_end, irqd1_window_start, irqd1_window_end
.export split_const_delay2, split_const_delay_d1
.export _hud_y
.ifdef POPUP
.export _pop_on, _pop_run, _pop_lat, _pop_kind, _pop_val, irqe_window_start, irqe_window_end, irqm_window_start, irqm_window_end, irqw_window_start, irqw_window_end
.endif
.exportzp _area_r0, _area_r1, _spl_hi, _spl_y, _spl_x, _spl_lo, _irq_count
.exportzp _split_vertical, _spl_n, _spl_en, _spl_d1, _spl_d, _irq_phase, _irq2_count
.exportzp _split_delay2, _split_delay_d1
.importzp _mmc3_select, _ppu_ctrl, _ppu_mask

PPUCTRL   = $2000
PPUMASK   = $2001
PPUSTATUS = $2002
PPUSCROLL = $2005
PPUADDR   = $2006
PPUDATA   = $2007
MMC3_SEL  = $8000
MMC3_DATA = $8001
IRQ_LATCH = $C000
IRQ_RELOAD = $C001
IRQ_OFF   = $E000
IRQ_ON    = $E001

HUD_R0 = 0
AREA_R0_DEFAULT = 4
AREA_R1_DEFAULT = 6

; Empirical constants (see the sweep in test_harness/tests/test_scroll_split.py).
SPLIT_LATCH = 47            ; IRQ on scanline 46 (task 30: the HUD_Band is 48 lines; the delays are unchanged, they count from the IRQ)
SPLIT_DELAY = 5             ; wait loops (the second-split dispatch in the handler took 5 of the old 10)
SPLIT_PAD   = 1             ; extra NOPs (2 cycles each) after the loop to line the first write up
.ifdef POPUP
SPLIT_DELAY2 = 12           ; the popup ROM's dispatch (lda _pop_run, beq: 7 cycles) before the ring write: one loop (5 cycles) and one NOP (2) less, so that the write lands where it does in the other ROMs
SPLIT_PAD2   = 1
.else
SPLIT_DELAY2 = 13           ; second split by IRQ: wait loops before the write (found with the sweep, task 2.5)
SPLIT_PAD2   = 2
.endif
SPLIT_DELAY_D1 = 16         ; second split at distance 1: wait loops after the first window
SPLIT_PAD_D1   = 1
.ifdef POPUP
SPLIT_DELAY_E = 7           ; popup chain: wait loops of the R0 write (tuned with the harness, task 15A.1)
SPLIT_PAD_E   = 0
SPLIT_DELAY_M = 8           ; ... of the PPUMASK write
SPLIT_PAD_M   = 0
SPLIT_DELAY_W = 6           ; ... of the ring-wrap write inside the chain
SPLIT_PAD_W   = 2
.endif
SECOND_V_HI = $00           ; v = $00C0: page A, coarse Y 6, fine Y 0, X 0 (first Playfield row of the ring)
SECOND_V_LO = $C0

.segment "ZEROPAGE"
_camera_x:      .res 1      ; Camera, written by the main loop
_camera_y:      .res 1
_camera_nt:     .res 1
_split_enable:  .res 1      ; non-zero: the NMI runs the split
_split_latch:   .res 1      ; IRQ latch loaded by the NMI
_split_delay:   .res 1      ; wait loops in the handler (1 to 255)
_area_r0:       .res 1      ; Area CHR pair written by the IRQ
_area_r1:       .res 1
_spl_hi:        .res 1      ; values latched by the NMI for the IRQ: first $2006 write,
_spl_y:         .res 1      ;   Y scroll,
_spl_x:         .res 1      ;   X scroll,
_spl_lo:        .res 1      ;   second $2006 write
_split_vertical: .res 1     ; non-zero in a Vertical_Scrolling Room: the NMI works out the second split
_spl_n:         .res 1      ; latch the first handler writes: d - 1 when a second IRQ follows, else the normal latch
_spl_en:        .res 1      ; 1: the first handler enables a second IRQ
_spl_d1:        .res 1      ; 1: distance 1, the first handler does the second write itself
_irq_phase:     .res 1      ; 0 until the first IRQ of the frame has started, then 1
_split_delay2:  .res 1      ; wait loops of the second IRQ
_split_delay_d1: .res 1     ; wait loops of the distance-1 path
.ifdef FLOW_SOUND
irq_sa:         .res 1      ; task 13.4 part E (the flow music ROM only): the IRQ keeps A, X and Y here instead of on the stack (see irq)
irq_sx:         .res 1
irq_sy:         .res 1
.endif
.ifdef POPUP
; Task 15A.1 (the popup probe, -D POPUP only): the Message_Popup's IRQ chain (design 4, docs/spec-proposals/popup-15a1.md). RAM, not zero page (the game ROM has 2 free zero-page bytes).
; The main loop (popup.c) fills the tables and sets _pop_on; the NMI latches it in _pop_run for the whole frame and the IRQ handlers read the tables only when _pop_run is set (so a table
; that is being built is never read). Phase p of the chain (the IRQ after the first one is phase 1) writes _pop_lat[p] as the latch of the next IRQ (0: the last one), then _pop_kind[p]:
; POP_WRAP the second $2006 write of the ring wrap, POP_R0 the value _pop_val[p] in CHR register R0, POP_MASK the value _pop_val[p] in PPUMASK (the box is hidden while it is drawn
; or restored). _pop_lat[0] is the latch that the first IRQ writes.
POP_WRAP = 0
POP_R0   = 1
POP_MASK = 2
POP_CLOSE = 2               ; _pop_on: popup.c asks the NMI to turn the chain off (task 15A.2 part 2a-lag)
.segment "BSS"
_pop_on:        .res 1
_pop_run:       .res 1
_pop_lat:       .res 4
_pop_kind:      .res 4
_pop_val:       .res 4
.endif
; Task 30: the Y scroll that the NMI gives the HUD_Band. The band is 6 tile rows, so its attribute row 1 is shared with the Playfield (the band's upper half is palette 3, the Playfield's
; lower half is palette 0 to 2) and the band can no longer be hidden by writing its attribute row. The game ROM sets 48 here to hide the band (game.c game_hud_band): the first 48 lines then
; show Playfield rows 6 to 11, which are black while the band is hidden. 0 shows the band.
.segment "BSS"
_hud_y:         .res 1
; Test-only variables: only the tests read them, no Engine code does. They are in TESTZP (zero page, so the cycles are the same), apart
; from the Engine figures of ram-budget.md (task 5, build_tool/tests/test_test_segments.py).
.segment "TESTZP" : zeropage
_irq_count:     .res 1      ; first IRQs done (wraps)
_irq2_count:    .res 1      ; second splits done (wraps)
_spl_d:         .res 1      ; distance to the wrap point in scanlines, 0 if none (read by the tests)

.segment "LOWCODE"

split_const_latch: .byte SPLIT_LATCH
split_const_delay: .byte SPLIT_DELAY
split_const_delay2: .byte SPLIT_DELAY2
split_const_delay_d1: .byte SPLIT_DELAY_D1

; Called by the NMI on every frame, lag frames included (a lag frame must still put the HUD scroll back).
split_nmi:
    lda _split_enable
    bne :+
    rts                     ; split not started
:
    ; latch the Camera for this frame's IRQ
    lda _camera_x
    sta _spl_x
    lsr
    lsr
    lsr
    sta _spl_lo
    lda _camera_y
    sta _spl_y
    and #$38
    asl
    asl
    ora _spl_lo
    sta _spl_lo
    lda _camera_nt
    and #3
    asl
    asl
    sta _spl_hi
    ; HUD: base nametable 0, scroll (0, 0)
    bit PPUSTATUS
    lda _ppu_ctrl
    and #$FC
    sta PPUCTRL
.ifdef POPUP
    ; Task 15A.2 part 2a-lag: the same work as the code under .else, in fewer cycles, so that the popup's check costs the NMI of a frame without a popup nothing (the other ROMs keep their bytes).
    ; A = 0 serves the HUD bank (HUD_R0 is 0) and the four variables cleared below; A = _split_latch on the way out serves the IRQ writes; the carry of `cmp #49` / `cmp #1` is already set where `sec` stood.
    .assert HUD_R0 = 0, error, "split_nmi (POPUP) writes A = 0 as the HUD bank"
    lda #0
    sta PPUSCROLL
    ldx _hud_y              ; task 30: 0, or 48 while the HUD_Band is hidden (the 48 lines then show Playfield rows 6 to 11, black while it is hidden)
    stx PPUSCROLL
    ; CHR: HUD bank in R0, Area bank in R1 (the IRQ switches R0 to the Area bank)
    sta MMC3_SEL            ; A = 0
    sta MMC3_DATA           ; R0 = HUD_R0
    sta _spl_en
    sta _spl_d1
    sta _spl_d
    sta _irq_phase
    lda #1
    sta MMC3_SEL
    lda _area_r1
    sta MMC3_DATA
    ; second split values for the handler (vertical Rooms): as below
    lda _split_vertical
    beq @latch
    lda _camera_nt
    and #2
    beq @latch
    lda _camera_y
    cmp #49
    bcc @latch
    lda #240                ; carry set (Y >= 49)
    sbc _camera_y
    sta _spl_d
    cmp #1
    beq @distance_one
    sbc #1                  ; carry set (d > 1)
    sta _spl_n              ; latch d - 1: the counter reloads on the line after the first IRQ
    lda #1
    sta _spl_en
    lda _split_latch        ; A = the latch for the IRQ writes
    jmp @no_second
@distance_one:
    lda #1
    sta _spl_d1
@latch:
    lda _split_latch
    sta _spl_n              ; no second IRQ: the handler writes the normal latch again
@no_second:
    ; The popup (task 15A.1): popup.c sets _pop_on to 1 (the chain is on from the next frame) or POP_CLOSE (off from the next frame); the NMI latches it in _pop_run for the whole frame, the chain
    ; replacing the ring-wrap IRQ of the frame (the chain holds the wrap write itself, popup.c). _pop_on and _pop_run change only here, so a frame without a popup pays the load and the branch only.
    ldx _pop_on
    beq @pop_done           ; no popup: _pop_run is 0 already
    dex
    bne @pop_close          ; POP_CLOSE: the chain goes off
    inx
    stx _pop_run            ; 1
    ldx _pop_lat
    stx _spl_n
    ldx #1
    stx _spl_en
    bne @pop_done
@pop_close:
    ldx #0
    stx _pop_run
    stx _pop_on
@pop_done:
    ; IRQ: acknowledge, load the latch, reload the counter, enable. Once per frame. A = _split_latch.
    sta IRQ_OFF
    sta IRQ_LATCH
    sta IRQ_RELOAD
    sta IRQ_ON
.else
    lda #0
    sta PPUSCROLL
    ldx _hud_y              ; task 30: 0, or 48 while the HUD_Band is hidden (the 48 lines then show Playfield rows 6 to 11, black while it is hidden)
    stx PPUSCROLL
    ; CHR: HUD bank in R0, Area bank in R1 (the IRQ switches R0 to the Area bank)
    sta MMC3_SEL            ; A = 0
    lda #HUD_R0
    sta MMC3_DATA
    lda #1
    sta MMC3_SEL
    lda _area_r1
    sta MMC3_DATA
    ; second split values for the handler (vertical Rooms): the window starts in page B and Y >= 49, so it reaches the
    ; wrap point after d = 240 - Y scanlines (1 to 191)
    lda #0
    sta _spl_en
    sta _spl_d1
    sta _spl_d
    sta _irq_phase
    lda _split_latch
    sta _spl_n              ; no second IRQ: the handler writes the normal latch again
    lda _split_vertical
    beq @no_second
    lda _camera_nt
    and #2
    beq @no_second
    lda _camera_y
    cmp #49
    bcc @no_second
    sec
    lda #240
    sbc _camera_y
    sta _spl_d
    cmp #1
    beq @distance_one
    sec
    sbc #1
    sta _spl_n              ; latch d - 1: the counter reloads on the line after the first IRQ
    lda #1
    sta _spl_en
    bne @no_second
@distance_one:
    lda #1
    sta _spl_d1
@no_second:
    ; IRQ: acknowledge, load the latch, reload the counter, enable. Once per frame.
    sta IRQ_OFF
    lda _split_latch
    sta IRQ_LATCH
    sta IRQ_RELOAD
    sta IRQ_ON
.endif
split_nmi_done:
    rts

; IRQ handler (fixed bank). The interrupted code may be in the middle of a bank-select sequence, so the last
; step restores the select register from the RAM copy.
irq:
.ifdef FLOW_SOUND
    ; Task 13.4 part E: the flow music ROM's Story_Scroll start is four banked calls deep; with the split IRQ on top the stack margin was 15 bytes and the harness requires 17. The handler never
    ; nests (one IRQ a frame at a time, never inside the NMI's PPU work), so the registers go to zero page: 3 bytes less stack, and the same 13 cycles as the pushes, so the window timing is unchanged.
    sta irq_sa              ; 3
    stx irq_sx              ; 3
    sty irq_sy              ; 3
    nop                     ; 2
    nop                     ; 2: 13 cycles, as pha, txa, pha, tya, pha
.else
    pha
    txa
    pha
    tya
    pha
.endif
    sta IRQ_OFF             ; acknowledge; the IRQ stays off until the next NMI unless a second split follows
    lda _irq_phase
    bne irq_second          ; the second IRQ of the frame
    inc _irq_phase
    ldx _spl_en             ; second split: latch d - 1 while the counter is 0, then enable (X = 1 gives $E001);
    lda _spl_n              ; otherwise the same latch again and $E000 (stay off). Same cycles either way.
    sta IRQ_LATCH
    sta IRQ_OFF,x
    inc _irq_count
    lda _spl_hi
    sta PPUADDR
    lda _spl_y
    sta PPUSCROLL
    lda #0
    sta MMC3_SEL            ; select R0 ahead of the window
    ldx _split_delay
@wait:
    dex
    bne @wait               ; 5 cycles a loop, 4 on the last
.repeat SPLIT_PAD
    nop
.endrepeat
    ldy _area_r0
    ldx _spl_lo
    lda _spl_x
irq_window_start:
    sta PPUSCROLL           ; fine X, coarse X
    stx PPUADDR             ; v = t
irq_v_written:
    sty MMC3_DATA           ; R0 = Area bank
irq_window_end:
    lda _mmc3_select
    sta MMC3_SEL
    lda _spl_d1
    beq irq_pop
    ; Distance 1: the wrap is on the next scanline. Wait one scanline from the first window, then write.
    lda #SECOND_V_HI
    sta PPUADDR             ; first write: t only
    ldy #SECOND_V_LO
    ldx _split_delay_d1
@wait_d1:
    dex
    bne @wait_d1
.repeat SPLIT_PAD_D1
    nop
.endrepeat
irqd1_window_start:
    sty PPUADDR             ; v = $00C0
    nop
irqd1_window_end:
    nop                     ; keeps irqd1_window_end at an address of its own: irq_pop is shared by every path
irq_pop:
.ifdef FLOW_SOUND
    ldy a:irq_sy            ; 4 (absolute addressing)
    ldx irq_sx              ; 3
    lda irq_sa              ; 3
    nop                     ; 2
    nop                     ; 2
    nop                     ; 2: 16 cycles, as pla, tay, pla, tax, pla
.else
    pla
    tay
    pla
    tax
    pla
.endif
irq_exit:
    rti

; Second IRQ of a frame (line 46 + d). Registers are saved and the IRQ is acknowledged. Waits for the horizontal blank
; of line 47 + d, the last line before the wrap, and points the PPU at the first Playfield row of the ring.
irq_second:
.ifdef POPUP
    lda _pop_run
    beq irq_second_ring     ; no popup in this frame: the ring-wrap write below
    ldx _irq_phase          ; 1 to 3
    inc _irq_phase
    inc _irq2_count
    lda _pop_lat,x          ; the latch of the next IRQ of the chain, 0 after the last one (the counter is 0 now and reloads on the next line, as in the first handler)
    beq pop_no_next
    sta IRQ_LATCH
    sta IRQ_ON
pop_no_next:
    ldy _pop_val,x
    lda _pop_kind,x
    beq pop_wrap
    lsr                     ; POP_R0 (1) gives carry 1, POP_MASK (2) gives carry 0
    bcc pop_mask
    lda #0
    sta MMC3_SEL            ; select R0 ahead of the window
    ldx #SPLIT_DELAY_E
pop_wait_e:
    dex
    bne pop_wait_e
.repeat SPLIT_PAD_E
    nop
.endrepeat
irqe_window_start:
    sty MMC3_DATA           ; R0 = the HUD bank (the top of the box) or the Area bank (the bottom)
irqe_window_end:
    lda _mmc3_select
    sta MMC3_SEL
    jmp irq_pop
pop_mask:
    ldx #SPLIT_DELAY_M
pop_wait_m:
    dex
    bne pop_wait_m
.repeat SPLIT_PAD_M
    nop
.endrepeat
irqm_window_start:
    sty PPUMASK             ; the Background off (the hidden box) or on again
irqm_window_end:
    jmp irq_pop
pop_wrap:
    lda #SECOND_V_HI
    sta PPUADDR             ; first write: t only
    ldy #SECOND_V_LO
    ldx #SPLIT_DELAY_W
pop_wait_w:
    dex
    bne pop_wait_w
.repeat SPLIT_PAD_W
    nop
.endrepeat
irqw_window_start:
    sty PPUADDR             ; v = $00C0
irqw_window_end:
    jmp irq_pop
irq_second_ring:
.endif
    inc _irq2_count
    lda #SECOND_V_HI
    sta PPUADDR             ; first write: t only
    ldy #SECOND_V_LO
    ldx _split_delay2
@wait2:
    dex
    bne @wait2
.repeat SPLIT_PAD2
    nop
.endrepeat
irq2_window_start:
    sty PPUADDR             ; v = $00C0, after dot 256 and before dot 321
    nop
irq2_window_end:
    jmp irq_pop

; ---------------------------------------------------------------------------------------------------------
; Spike set-up: test palette and nametables, written with rendering off and the NMI disabled so that the
; NMI cannot move the PPU address in the middle of the writes.
.segment "LOWCODE"
_split_setup:
    lda #0
    sta _split_vertical     ; the spike picture and the horizontal Room have no second split
.ifndef DEMO
    sta PPUCTRL             ; NMI off
.endif                      ; demo build (task 4.5): the NMI stays on, see room.c
    sta PPUMASK
    bit PPUSTATUS
.ifndef DEMO                ; demo build (task 4.5): the palette is written by the NMI in vblank (demo.c), see room.c
    lda #$3F
    sta PPUADDR
    lda #$00
    sta PPUADDR
    ldx #0
@pal:
    lda palette,x
    sta PPUDATA
    inx
    cpx #16
    bne @pal
.endif
    lda #$20
    jsr fill_nametable      ; NT0
    lda #$24
    jsr fill_nametable      ; NT1
    lda #0
    sta _camera_x
    sta _camera_nt
    lda #48
    sta _camera_y
    ; falls through: the Room load (task 2.4) sets its own Camera and joins here
_split_start:
    lda #SPLIT_LATCH
    sta _split_latch
    lda #SPLIT_DELAY
    sta _split_delay
    lda #SPLIT_DELAY2
    sta _split_delay2
    lda #SPLIT_DELAY_D1
    sta _split_delay_d1
    lda #AREA_R0_DEFAULT
    sta _area_r0
    lda #AREA_R1_DEFAULT
    sta _area_r1
    lda #1
    sta _split_enable
    lda #$1E                ; background and sprites on, left column shown
    sta _ppu_mask
    lda _ppu_ctrl
    sta PPUCTRL             ; NMI back on
    cli                     ; reset left the I flag set; the IRQ needs it clear
    rts

; A = high byte of the nametable address. Rows 0 to 5 (HUD) alternate tiles $01 and $02, so an early scroll write shows on the last HUD line. Rows 6 to 29 alternate $01 and $81
; along the row, so the harness can see which CHR half and which scroll position a pixel came from. Then 64
; attribute bytes of 0.
fill_nametable:
    sta PPUADDR
    lda #0
    sta PPUADDR
    ldy #6                  ; rows 0 to 5: tiles $01 and $02 alternate
@hudrow:
    ldx #16
@hudpair:
    lda #$01
    sta PPUDATA
    lda #$02
    sta PPUDATA
    dex
    bne @hudpair
    dey
    bne @hudrow
    ldy #24                 ; rows 6 to 29
@row:
    ldx #16                 ; 16 pairs a row
@pair:
    lda #$01
    sta PPUDATA
    lda #$81
    sta PPUDATA
    dex
    bne @pair
    dey
    bne @row
    lda #0
    ldx #64
@attr:
    sta PPUDATA
    dex
    bne @attr
    rts

palette:
_split_palette:           ; the same 16 bytes for the demo's palette write (demo.c)
    .byte $0F, $16, $2A, $30
    .byte $0F, $16, $2A, $30
    .byte $0F, $16, $2A, $30
    .byte $0F, $16, $2A, $30
