; The Save_Record checksum of task 13A.4 part B (R52.2; the reference is checksum() in build_tool/nesbuild/save.py). Linked only into the --flow ROM, code bank 7 with save.c.
; unsigned int __fastcall__ save_sum(const unsigned char *r): c1 = $5A, c2 = $A5; for each of the SAVE_OFF_CHECKSUM bytes before the checksum field c1 += byte, c2 += c1 (modulo 256).
; Returns c1 | c2 << 8 (A = c1, X = c2). Uses the cc65 scratch ptr1, tmp1 and tmp2 only (a leaf routine). About 22 cycles a byte.
.include "save_record.inc"
.importzp ptr1, tmp1, tmp2
.export _save_sum
.segment "BANK7"
_save_sum:
    sta ptr1
    stx ptr1+1
    lda #$A5
    sta tmp2
    lda #$5A
    ldy #0
@loop:
    clc
    adc (ptr1),y
    sta tmp1
    clc
    adc tmp2
    sta tmp2
    lda tmp1
    iny
    cpy #SAVE_OFF_CHECKSUM
    bne @loop
    ldx tmp2
    rts
