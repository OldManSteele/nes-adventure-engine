; Startup for the spike ROM: reset, MMC3 initialisation, cc65 runtime initialisation, NMI and IRQ stubs.
.export __STARTUP__ : absolute = 1
.export _nmi_frames, _nmi_flag, _nmi_errors
.export nmi, nmi_ppu_done              ; cycle counter hook (see frame.s)
.export nmi_irq_on, nmi_audio_call, nmi_audio_done, nmi_end   ; the cli, the sound update and the end of the NMI (tasks 3.1, 3.2, see audio.s)
.import _main, zerobss, copydata
.import __RAM_START__, __RAM_SIZE__
.import mmc3_set_r6, mmc3_set_r7
.importzp _bank_r7
.if .defined(ARENA) .or .defined(SPRITES)
.importzp _shared_sprite_chr_bank     ; the packer's absolute symbol: the 1 KB CHR bank of the Shared_Sprite_Bank
.endif
.importzp sp
.importzp _mmc3_select
.import ppu_flush, ppu_set_registers
.import split_nmi, irq             ; split.s: Scroll_Split NMI part and the IRQ handler
.import audio_nmi                  ; audio.s: Sound_Engine update with the music bank mapped
.import _oam_buf
.importzp _lag_flag, _lag_count, _frame_ready, _main_waiting, _ppu_ctrl, _ppu_last_bytes

.segment "ZEROPAGE"
_nmi_frames: .res 1
_nmi_errors: .res 1          ; times the NMI saw the wrong bank at $A000
.segment "TESTZP" : zeropage
_nmi_flag:   .res 1          ; test-only: set by every NMI, read only by the tests (task 5)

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
.ifdef GAME
    ; The game ROM: the palette black at once (the PPU is warm now, in this vblank), so that the screen is black from power on to the title (rendering is off: the PPU shows the backdrop). X = 0, A = 0.
    lda #$3F
    sta $2006
    stx $2006
    lda #$0F
@pal:
    sta $2007
    inx
    cpx #32
    bne @pal
.endif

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

    ; cc65 runtime: software stack at the top of RAM, then BSS and DATA. Constructors are not run (see below).
    lda #<(__RAM_START__ + __RAM_SIZE__ + $80)
    sta sp
    lda #>(__RAM_START__ + __RAM_SIZE__ + $80)
    sta sp+1
    jsr zerobss
    jsr copydata
                            ; no initlib: nothing uses cc65 constructors (DR6, task 8.1); build_tool/tests/test_no_constructors.py checks that
    lda #$88                ; NMI on, background table $0000, sprite table $1000, 8x8 sprites (R9.27)
    sta _ppu_ctrl
    sta $2000               ; enable NMI (rendering stays off in the spike)
    jsr _main
@halt:
    jmp @halt

chr_init:
.if .defined(ARENA) .or .defined(SPRITES)
    .byte 0, 2, _shared_sprite_chr_bank, 5, 6, 7   ; task 13.3 part F1: R2 is the Shared_Sprite_Bank (sprite Tiles 0 to 63, 1 KB); R3 stays the stand-in bank's Tiles 64 to 127 (letters, Swing, rings, explosion).
                                                   ; Task 13A.9 follow-up: the OAM builder ROMs (-D SPRITES: --sprites, --boss-sprites and the ROMs built on them) too, so the Player and the shared Sprites show their art
.else
    .byte 0, 2, 4, 5, 6, 7
.endif

.segment "LOWCODE"
; NMI order (design 3.3): OAM DMA, PPU buffer flush, PPU registers, Scroll_Split set-up, then `cli`, then the Sound_Engine update.
; The PPU work (everything up to and including split_nmi) runs with IRQs masked: the interrupt sets the I flag, so the split IRQ cannot
; start in the middle of a PPU write, and that part ends inside vblank. Then the NMI clears the I flag, so the split IRQ (scanline 30)
; can interrupt the sound update (decision DR9, task 3.2): a long update, such as an instrument reload at a loop point, no longer delays
; the split. The sound update runs on lag frames too, so the music tempo does not follow the main loop. The IRQ handler saves A, X and Y,
; touches only its own zero page, and restores $8000 from the RAM copy _mmc3_select, so it is safe wherever it lands in audio_nmi (every
; $8000 write in audio_nmi follows an update of the copy). rti restores the I flag of the interrupted code.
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
nmi_irq_on:
    cli                     ; the PPU work is done: the split IRQ may now interrupt the sound update (DR9)
nmi_audio_call:
    jsr audio_nmi           ; Sound_Engine update, music bank mapped and restored (task 3.1)
nmi_audio_done:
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
nmi_end:
    rti

.segment "VECTORS"
    .word nmi
    .word reset
    .word irq
