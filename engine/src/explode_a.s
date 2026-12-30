; The arena's explosion in assembler (engine fix list item 13; the C version cost about 10,000 cycles a pass with 5 Enemies). Built only with -D ARENA, code bank 2 (reached through
; the bank trampoline of tour.c, wrapped-call), no RAM of its own: the state is the caller's blast_t (explode.h; x, y: 2 bytes each at 0 and 2, t 4, slot 5, room 6, shot 7).
; explode_frame follows the Player projectile of kind BLAST_KIND and keeps the explosion's state exactly as the C version did (the rules are in explode.c): the center of the projectile, t (the passes the explosion
; still lasts, held by a pause, ended by a Room change). Task 13.3 part F2: it no longer draws; oam_build.s draws the 8 Sprites of the explosion (effects category) from the blast_t while t is not 0, on a ring of
; radius ex_r[t] (and 3/4 of it on the diagonals). ex_kind and ex_frames are in explode.c (generated constants of the build); pool_has_free stays there.
; Scratch (the cc65 zero page, free between two C statements): ptr1 the blast_t, tmp1 and tmp2 for the center.
.export _explode_frame
.import _ex_kind, _ex_frames
.import _proj_kind, _proj_xlo, _proj_xhi, _proj_ylo, _proj_yhi, _rl_index, _ph_paused
.importzp ptr1, tmp1, tmp2
EX_NONE   = $FF
.ifdef GAME
.segment "BANK8"                                          ; task 15 part B2: the game ROM (code bank 2 of that ROM is full); bank 8 since 2026-12 (bank 7 was 98 percent full)
.else
.segment "BANK2"
.endif
_explode_frame:
    sta ptr1
    stx ptr1 + 1
    ldy #6
    lda (ptr1), y
    cmp _rl_index
    beq @same
    lda _rl_index                                   ; a Room change ends a tracked projectile and an explosion
    sta (ptr1), y
    lda #EX_NONE
    ldy #5
    sta (ptr1), y
    ldy #4
    lda #0
    sta (ptr1), y                                   ; the explosion ends
@same:
    ldy #5
    lda (ptr1), y                                   ; slot
    cmp #EX_NONE
    beq @noslot
    tax
    lda _proj_kind, x
    cmp _ex_kind
    beq @follow
.ifdef GAME
    ldy #4                                          ; the game ROM (2026-12): when another explosion was showing, the center was not copied while this projectile flew (see @follow);
    lda (ptr1), y                                   ; it is then the projectile's own last position (a freed slot keeps it). Otherwise the last copied center, as before.
    beq :+
    jsr @center
:   ldy #5
.endif
    lda #EX_NONE                                    ; the slot is free: it detonated
    sta (ptr1), y
    ldy #4
    lda _ex_frames
    sta (ptr1), y
    jmp @tcheck
@noslot:
    ldy #7
    lda (ptr1), y                                   ; a shot this pass: look for a new projectile of the kind
    beq @tcheck
    ldx #0
@find:
    lda _proj_kind, x
    cmp _ex_kind
    beq @found
    inx
    cpx #4
    bne @find
    jmp @tcheck
@found:
    txa
    ldy #5
    sta (ptr1), y
@follow:
.ifdef GAME
    ldy #4                                          ; the game ROM (2026-12): while an explosion is showing, a new shot is followed but does not move it
    lda (ptr1), y
    bne @tcheck
    jsr @center
    jmp @tcheck
@center:                                            ; X = the slot: the center pixel (12.4 fixed point) = (hi << 4) | (lo >> 4) into bytes 0 to 3. Keeps X.
.endif
    lda _proj_xhi, x
    sta tmp1
    asl a
    asl a
    asl a
    asl a
    sta tmp2
    lda _proj_xlo, x
    lsr a
    lsr a
    lsr a
    lsr a
    ora tmp2
    ldy #0
    sta (ptr1), y
    lda tmp1
    lsr a
    lsr a
    lsr a
    lsr a
    iny
    sta (ptr1), y
    lda _proj_yhi, x
    sta tmp1
    asl a
    asl a
    asl a
    asl a
    sta tmp2
    lda _proj_ylo, x
    lsr a
    lsr a
    lsr a
    lsr a
    ora tmp2
    iny
    sta (ptr1), y
    lda tmp1
    lsr a
    lsr a
    lsr a
    lsr a
    iny
    sta (ptr1), y
.ifdef GAME
    rts
.endif
@tcheck:
    ldy #4
    lda (ptr1), y
    beq @ret
    ldx _ph_paused                                  ; a pause holds the explosion
    bne @ret
    sec
    sbc #1
    sta (ptr1), y
@ret:
    rts
