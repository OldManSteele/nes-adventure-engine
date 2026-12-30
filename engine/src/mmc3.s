; MMC3 bank switching and the cc65 wrapped-call trampoline (design 3.1, decision D4).
;
; Rules:
;  - The RAM copy of the $8000 bank-select value is updated BEFORE the register is written, so an NMI
;    that restores $8000 from the copy can never leave a stale register number behind.
;  - Bank R6 maps the $8000 window (code window). R7 maps the $A000 window (data window).
;  - _call_bank is the wrapper for #pragma wrapped-call: tmp4 holds the bank, ptr4 the target address.

.export _mmc3_set_r6, _mmc3_set_r7, mmc3_set_r6, mmc3_set_r7, _call_bank
.exportzp _bank_r6, _bank_r7, _mmc3_select
.importzp tmp1, tmp2, tmp3, tmp4, ptr4

MMC3_SELECT = $8000
MMC3_DATA   = $8001
PRG_MODE0   = $00           ; bit 6 clear: R6 at $8000, fixed bank at $C000
SEL_R6      = PRG_MODE0 | $06
SEL_R7      = PRG_MODE0 | $07

.segment "ZEROPAGE"
_mmc3_select: .res 1        ; copy of the last value written to $8000
_bank_r6:     .res 1        ; bank currently mapped at $8000
_bank_r7:     .res 1        ; bank currently mapped at $A000

.segment "LOWCODE"

; A = bank number. Preserves X and Y.
mmc3_set_r6:
_mmc3_set_r6:
    sta _bank_r6
    lda #SEL_R6
    sta _mmc3_select
    sta MMC3_SELECT
    lda _bank_r6
    sta MMC3_DATA
    rts

; A = bank number. Preserves X and Y.
mmc3_set_r7:
_mmc3_set_r7:
    sta _bank_r7
    lda #SEL_R7
    sta _mmc3_select
    sta MMC3_SELECT
    lda _bank_r7
    sta MMC3_DATA
    rts

.ifdef GAME
.export _mmc3_set_chr_window
; Task 14.1 part C: A = the first of three consecutive 1 KB CHR banks, mapped as R3, R4 and R5 (the sprite window at $1400 to $1FFF; R2 is the Shared_Sprite_Bank). Called only with the Playfield black (rload.c
; set_area_banks). The RAM copy of the select value goes first, as in mmc3_set_r6, so an NMI or the split IRQ that restores $8000 from it cannot leave a stale register number behind. Clobbers A and X.
_mmc3_set_chr_window:
    ldx #3
@next:
    stx _mmc3_select
    stx MMC3_SELECT
    sta MMC3_DATA
    clc
    adc #1
    inx
    cpx #6
    bne @next
    rts
.endif
; Wrapper for calls into the $8000 window. Arguments in A and X pass through to the callee.
; Return values in A, X (and sreg) survive; the previous bank is restored on return.
.ifdef ARENA
; The arena (task 13.3 part F1b, speed): the same call in about 90 cycles instead of about 160 (the arena's loop makes 8 of them a frame): A is kept in tmp3 instead of on the stack, X is never
; touched (the callee gets it and returns it), the two bank switches are mmc3_set_r6 written in place (the RAM copy first, as there). On return A, X, Y, the carry and sreg are the callee's and the
; previous bank is mapped; tmp1 holds A, as before (tmp2 is not written).
_call_bank:
    sta tmp3                ; original A
    lda _bank_r6
    pha                     ; previous bank
    lda tmp4
    sta _bank_r6
    lda #SEL_R6
    sta _mmc3_select
    sta MMC3_SELECT
    lda _bank_r6
    sta MMC3_DATA
    lda tmp3
    jsr @call
    sta tmp1                ; keep return value
    pla                     ; previous bank
    sta _bank_r6
    lda #SEL_R6
    sta _mmc3_select
    sta MMC3_SELECT
    lda _bank_r6
    sta MMC3_DATA
    lda tmp1
    rts
@call:
    jmp (ptr4)
.else
.ifdef GAME                 ; the game ROM (2026-12): A in tmp1, not on the stack; every other ROM keeps its bytes
_call_bank:
    sta tmp1                ; original A: kept in tmp1, not on the stack (the mage game, 2026-12: 5 stack bytes a banked call instead of 7; no NMI or IRQ code writes tmp1)
    stx tmp3                ; original X: the callee finds it in tmp3 as before (hazard_a.s reads it there); mmc3_set_r6 keeps X
    lda _bank_r6
    pha                     ; previous bank
    lda tmp4
    jsr mmc3_set_r6
    lda tmp1
    jsr @call
    sta tmp1                ; keep return value
    stx tmp2
    pla                     ; previous bank
    jsr mmc3_set_r6
    ldx tmp2
    lda tmp1
    rts
.else
_call_bank:
    pha                     ; original A
    txa
    pha                     ; original X
    lda _bank_r6
    pha                     ; previous bank
    lda tmp4
    jsr mmc3_set_r6
    tsx
    lda $0102,x             ; original X
    sta tmp3
    lda $0103,x             ; original A
    ldx tmp3
    jsr @call
    sta tmp1                ; keep return value
    stx tmp2
    pla                     ; previous bank
    jsr mmc3_set_r6
    pla                     ; discard saved X
    pla                     ; discard saved A
    ldx tmp2
    lda tmp1
    rts
.endif
@call:
    jmp (ptr4)
.endif
