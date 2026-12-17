; HOOK_ASM (task 13.6): shared by physics.s and combat.s, both bank 0 (the hook bank). Empty without -D HOOKS.
.ifdef HOOKS
; HOOK_ASM event, a0 operand, a1 operand (task 13.6): the Game_Hook call of C's HOOK_FIRE from this bank-0 code. Tests the event's bit of hook_mask (a const word in the fixed bank); when set, pushes
; event, a0 and a1 on the cc65 stack and calls hook_call with a2 = 0 in A. hook_call is in bank 0 (rom.HOOK_BANK), the bank that is mapped here, so no bank switch is needed. Clobbers A, X, Y and
; the C scratch (ptr1, ptr2, tmp1 to tmp4, sreg): used only where the code about to run reloads what it needs (the exits of ph_damage).
.import _hook_mask, _hook_call, pusha
.macro HOOK_ASM event, a0, a1
    .local @skip
    .if event < 8
    lda _hook_mask
    and #(1 << event)
    .else
    lda _hook_mask+1
    and #(1 << (event - 8))
    .endif
    beq @skip
    lda #event
    jsr pusha
    lda a0
    jsr pusha
    lda a1
    jsr pusha
    lda #0
    jsr _hook_call
@skip:
.endmacro
.else
.macro HOOK_ASM event, a0, a1
.endmacro
.endif
