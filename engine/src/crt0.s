; Startup for the spike ROM: reset, MMC3 initialisation, cc65 runtime initialisation, NMI and IRQ stubs.
.export __STARTUP__ : absolute = 1
.export _nmi_frames, _nmi_flag, _nmi_errors
.import _main, zerobss, copydata, initlib
.import __RAM_START__, __RAM_SIZE__
.import mmc3_set_r6, mmc3_set_r7
.importzp _bank_r7
.importzp sp
.importzp _mmc3_select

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
    lda #$80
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
    pla
    tay
    pla
    tax
    pla
    rti

irq:
    pha
    lda _mmc3_select
    sta $8000
    pla
    rti

.segment "VECTORS"
    .word nmi
    .word reset
    .word irq
