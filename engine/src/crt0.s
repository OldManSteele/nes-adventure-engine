; Startup for the spike ROM: reset, MMC3 initialisation, cc65 runtime initialisation, NMI and IRQ stubs.
.export __STARTUP__ : absolute = 1
.export _nmi_frames, _nmi_flag, _nmi_errors
.export nmi, nmi_ppu_done              ; cycle counter hook (see frame.s)
.import _main, zerobss, copydata, initlib
.import __RAM_START__, __RAM_SIZE__
.import mmc3_set_r6, mmc3_set_r7
.importzp _bank_r7
.importzp sp
.importzp _mmc3_select
.import ppu_flush, ppu_set_registers
.import split_nmi, irq             ; split.s: Scroll_Split NMI part and the IRQ handler
.import _oam_buf
.importzp _lag_flag, _lag_count, _frame_ready, _main_waiting, _ppu_ctrl, _ppu_last_bytes

.segment "ZEROPAGE"
_nmi_frames: .res 1
_nmi_flag:   .res 1
_nmi_errors: .res 1          ; times the NMI saw the wrong bank at $A000

.segment "STARTUP"
reset:
    sei
    cld
    ldx #$40
    stx $4017               ; disable APU frame IRQ
    ldx #$FF
    txs
    inx                     ; X = 0
    stx $2000               ; NMI off
    stx $2001               ; rendering off
    stx $4010               ; DMC IRQ off
    bit $2002
@vbl1:
    bit $2002
    bpl @vbl1

    lda #$00                ; clear RAM, put sprites off screen
    tax
@clear:
    sta $0000,x
    sta $0100,x
    sta $0300,x
    sta $0400,x
    sta $0500,x
    sta $0600,x
    sta $0700,x
    lda #$FF
    sta $0200,x
    lda #$00
    inx
    bne @clear
@vbl2:
    bit $2002
    bpl @vbl2

    ; MMC3: vertical mirroring, PRG-RAM enabled and write-protected, IRQ off.
    lda #$00
    sta $A000
    lda #$C0
    sta $A001
    sta $E000
    ; CHR banks: R0=0, R1=2 (2 KB units), R2..R5 = 4..7 (1 KB units).
    ldx #0
@chr:
    stx $8000
    lda chr_init,x
    sta $8001
    inx
    cpx #6
    bne @chr
    lda #0
    jsr mmc3_set_r6
    lda #1
    jsr mmc3_set_r7

    ; cc65 runtime: software stack at the top of RAM, then BSS, DATA and constructors.
    lda #<(__RAM_START__ + __RAM_SIZE__ + $80)
    sta sp
    lda #>(__RAM_START__ + __RAM_SIZE__ + $80)
    sta sp+1
    jsr zerobss
    jsr copydata
    jsr initlib
    lda #$88                ; NMI on, background table $0000, sprite table $1000, 8x8 sprites (R9.27)
    sta _ppu_ctrl
    sta $2000               ; enable NMI (rendering stays off in the spike)
    jsr _main
@halt:
    jmp @halt

chr_init:
    .byte 0, 2, 4, 5, 6, 7

.segment "LOWCODE"
; The NMI maps a stand-in "music bank" at $A000, as the real Sound_Engine update will (design 3.1),
; then restores both the bank and the select value of the interrupted code (rule 2 of the design).
nmi:
    pha
    txa
    pha
    tya
    pha
    lda _main_waiting
    beq nmi_lag                ; main loop still busy: this is a lag frame
    lda #0
    sta _main_waiting       ; the NMI owns the buffers from here on
    sta _lag_flag
    sta $2003
    lda #>_oam_buf
    sta $4014               ; OAM DMA first, while vblank is longest
    jsr ppu_flush           ; then the PPU update buffer, capped at the vblank budget
    jsr ppu_set_registers   ; then scroll, control and mask
nmi_ppu_done:
    jmp nmi_banks
nmi_lag:
    lda #1
    sta _lag_flag
    lda #0
    sta _ppu_last_bytes
    lda _lag_count
    cmp #$FF
    beq nmi_banks
    inc _lag_count
nmi_banks:
    jsr split_nmi           ; HUD scroll, HUD CHR pair and the IRQ, every frame (task 2.3)
    lda _mmc3_select
    pha                     ; select value of the interrupted code
    lda _bank_r7
    pha                     ; R7 bank of the interrupted code
    lda #5
    jsr mmc3_set_r7
    lda $A000
    cmp #$A5
    beq @bank_ok
    inc _nmi_errors
@bank_ok:
    pla
    jsr mmc3_set_r7         ; restores R7
    pla
    sta _mmc3_select        ; restores the select value, then the register
    sta $8000
    inc _nmi_frames
    lda #1
    sta _nmi_flag
    lda _lag_flag
    bne @no_handoff         ; lag frame: nothing was handed over
    lda #1
    sta _frame_ready        ; release wait_frame
@no_handoff:
    pla
    tay
    pla
    tax
    pla
    rti

.segment "VECTORS"
    .word nmi
    .word reset
    .word irq
