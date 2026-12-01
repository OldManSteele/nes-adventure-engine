; Scroll_Split with the MMC3 scanline IRQ (design 4.2, R45.10 to R45.12, task 2.3).
;
; Frame timeline (NTSC, scanline numbers as Mesen reports them):
;   vblank   NMI: split_nmi latches the Camera, sets scroll (0, 0), loads the HUD bank in CHR R0 and the Area
;            bank in R1, then loads the IRQ latch, reloads the counter and enables the IRQ. Once per frame.
;   line 30  The counter reaches zero on the A12 edge at dot 260. The IRQ is taken a few cycles later.
;   line 31  The last HUD scanline. The handler waits until its pixels are drawn (dot 256), then in the window
;            between dot 257 and the first tile fetch of line 32 (dot 321) writes the fine X scroll, the VRAM
;            address and the Area CHR pair. Nothing that changes what line 31 shows may be written before
;            dot 257: fine X applies to the pixels of the line being drawn, the VRAM address to its tiles.
;
; Why line 30 and not 31: the interrupt is taken about 20 dots after the edge, and the handler needs more than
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
; Interrupt safety (design rule 2): every write to $8000 in the NMI or the IRQ is followed by a restore from the
; RAM copy _mmc3_select, which the main code updates before it writes the register.

.export split_nmi, split_nmi_done, irq, irq_window_start, irq_v_written, irq_window_end, irq_exit
.export split_const_latch, split_const_delay, _split_setup, _split_start
.exportzp _camera_x, _camera_y, _camera_nt, _split_enable, _split_latch, _split_delay
.exportzp _area_r0, _area_r1, _spl_hi, _spl_y, _spl_x, _spl_lo, _irq_count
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
SPLIT_LATCH = 31            ; IRQ on scanline 30
SPLIT_DELAY = 10            ; wait loops
SPLIT_PAD   = 1             ; extra NOPs (2 cycles each) after the loop to line the first write up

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
_irq_count:     .res 1

.segment "LOWCODE"

split_const_latch: .byte SPLIT_LATCH
split_const_delay: .byte SPLIT_DELAY

; Called by the NMI on every frame, lag frames included (a lag frame must still put the HUD scroll back).
split_nmi:
    lda _split_enable
    beq split_nmi_off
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
    lda #0
    sta PPUSCROLL
    sta PPUSCROLL
    ; CHR: HUD bank in R0, Area bank in R1 (the IRQ switches R0 to the Area bank)
    sta MMC3_SEL            ; A = 0
    lda #HUD_R0
    sta MMC3_DATA
    lda #1
    sta MMC3_SEL
    lda _area_r1
    sta MMC3_DATA
    ; IRQ: acknowledge, load the latch, reload the counter, enable. Once per frame.
    sta IRQ_OFF
    lda _split_latch
    sta IRQ_LATCH
    sta IRQ_RELOAD
    sta IRQ_ON
split_nmi_done:
    rts
split_nmi_off:
    rts

; IRQ handler (fixed bank). The interrupted code may be in the middle of a bank-select sequence, so the last
; step restores the select register from the RAM copy.
irq:
    pha
    txa
    pha
    tya
    pha
    sta IRQ_OFF             ; acknowledge; the IRQ stays off until the next NMI (once per frame)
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
    pla
    tay
    pla
    tax
    pla
irq_exit:
    rti

; ---------------------------------------------------------------------------------------------------------
; Spike set-up: test palette and nametables, written with rendering off and the NMI disabled so that the
; NMI cannot move the PPU address in the middle of the writes.
.segment "LOWCODE"
_split_setup:
    lda #0
    sta PPUCTRL             ; NMI off
    sta PPUMASK
    bit PPUSTATUS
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
    lda #$20
    jsr fill_nametable      ; NT0
    lda #$24
    jsr fill_nametable      ; NT1
    lda #0
    sta _camera_x
    sta _camera_nt
    lda #32
    sta _camera_y
    ; falls through: the Room load (task 2.4) sets its own Camera and joins here
_split_start:
    lda #SPLIT_LATCH
    sta _split_latch
    lda #SPLIT_DELAY
    sta _split_delay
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

; A = high byte of the nametable address. Rows 0 to 3 (HUD) alternate tiles $01 and $02, so an early scroll write shows on the last HUD line. Rows 4 to 29 alternate $01 and $81
; along the row, so the harness can see which CHR half and which scroll position a pixel came from. Then 64
; attribute bytes of 0.
fill_nametable:
    sta PPUADDR
    lda #0
    sta PPUADDR
    ldy #4                  ; rows 0 to 3: tiles $01 and $02 alternate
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
    ldy #26                 ; rows 4 to 29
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
    .byte $0F, $16, $2A, $30
    .byte $0F, $16, $2A, $30
    .byte $0F, $16, $2A, $30
    .byte $0F, $16, $2A, $30
