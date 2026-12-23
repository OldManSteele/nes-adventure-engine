; Hazards and the Bottomless_Pit of the game ROM (task 18.2; R19.5 to R19.9, design 5.15). Code bank 7; linked only into the --game ROM (-D GAME), so every other ROM keeps its bytes.
;   void hazard_frame(void)   game.c calls it (call_bank, bank 7; with -D ENV through env_hazard_frame below) once in every gameplay frame, after the Physics_Step, the Camera, the Transition triggers and the combat code.
; Nothing while the state is DEAD, FROZEN or IN_TRANSITION (a down Doorway whose region the hitbox overlaps has begun its Transition: the pit does not apply, R19.9).
;   The Bottomless_Pit (R19.9): the Player_Hitbox top (y + hby, signed 16 bit) is at or below the bottom edge of the Room (col_ylim = rows * 16): ph_inv = 0 and
;     damage_player(Health, DMG_HAZARD) through its register entry ph_damage (code bank 0): Health 0, the state DEAD (the normal death path, flow.c sees it), no Knockback,
;     regardless of invincibility. The top passes the edge a few frames after the fall begins, long before the 16 bit Y position could wrap (no clamp of Y).
;   A hazard Metatile (R19.5 to R19.8): while ph_inv is 0, the game is not paused and the Room has a hazard Metatile (hz_rooms of hazard.c, by rl_index), the cells under the hitbox (from the cell of its first pixel to the cell of its
;     last one, both axes, clipped to the Room) are read straight from the Metatile_Map: the row pointer once for each row (col_rowlo / col_rowhi, or stream_map + 16 *
;     row for the width-16 map, as col_find), then one byte for each column. A cell is a hazard when the Collision_Type of its props is 3; a dynamic Metatile (GATES)
;     of type 3 asks the override list (col_ov_props: a covering entry gives empty or solid). On a hit: n = the hazard cells, t = the sum of their centers 16 * col + 8,
;     and damage_player(hz_damage, DMG_HAZARD, source) gives the damage, the invincibility, the Knockback or the death at 0 Health (R19.8, no Knockback). damage_player
;     uses the source only for the direction of the Knockback (the Player's center pc = x + hbx + hbw / 2 against it): the source is pc + 1 when n * pc is below t (the
;     Player is left of the mean horizontal center of R19.6: knocked left), pc - 1 when above (knocked right) and pc when equal (the facing tie-break of R19.1, R26.3).
; Zero page: ptr1, ptr2 (pixels, then the source), ptr3 (the row pointer), tmp1, tmp2 (amount for ph_damage), sreg (the last column, the last row). Clobbers A, X, Y.
; A pixel is divided by 16 with the tables hz_lo and hz_hi (a Room is at most 4096 pixels on each axis).
.importzp ptr1, ptr2, ptr3, tmp1, tmp2, sreg, _stream_map
.import _ph_x, _ph_y, _ph_hbx, _ph_hby, _ph_hbw, _ph_hbh, _ph_inv, _ph_paused, _ph_state, _ph_health, ph_damage, _call_bank
.import _col_ylim, _col_wlim, _col_mode, _col_rowlo, _col_rowhi, _mt_props, _hz_damage, _hz_rooms, _rl_index
.importzp tmp4, ptr4
.ifdef GATES
.import col_ov_props, col_dyn_mask
.endif
.export _hazard_frame
.ifdef ENV
.import _env_frame
.export _env_hazard_frame
.endif
ST_DEAD          = 6
ST_FROZEN        = 7
ST_IN_TRANSITION = 8
DMG_HAZARD       = 1
COL_TYPE_MASK    = 7
COL_HAZARD       = 3
.segment "BSS"
hz_n:   .res 1                                      ; hazard cells found
hz_t:   .res 2                                      ; the sum of their centers (16 * column + 8)
hz_c0:  .res 1                                      ; the first column
hz_row: .res 1                                      ; the row being read
.segment "BANK7"
.ifdef ENV
; void env_hazard_frame(void): env_frame (env.c, this bank) and then hazard_frame, so that a project with Environments pays for one banked call from game.c, not two.
_env_hazard_frame:
    jsr _env_frame
.endif
_hazard_frame:
    lda _ph_state
    cmp #ST_DEAD
    beq @rts
    cmp #ST_FROZEN
    beq @rts
    cmp #ST_IN_TRANSITION
    beq @rts
    lda _ph_y+1                                     ; ptr1 = top = y + hby (signed 16 bit)
    clc
    adc _ph_hby
    sta ptr1
    lda _ph_y+2
    adc #0
    sta ptr1+1
    bmi @not_pit                                    ; above the top of the Room
    lda ptr1
    cmp _col_ylim
    lda ptr1+1
    sbc _col_ylim+1
    bcc @not_pit
    lda #0                                          ; R19.9: the pit, regardless of invincibility
    sta _ph_inv
    lda _ph_health                                  ; the amount is the Health left (so the Player damaged hook gets the Health lost), at least 1
    bne :+
    lda #1
:   sta tmp2
    lda #0
    sta ptr1
    sta ptr1+1
    jmp hz_hit
@rts:
    rts
@not_pit:
    lda _ph_inv
    ora _ph_paused
    bne @rts
    ldx _rl_index                                   ; a Room with no hazard Metatile (hz_rooms, the Build_Tool's table): no scan
    lda _hz_rooms,x
    beq @rts
    jmp hz_scan
; ph_damage in code bank 0 through the trampoline: ptr1 = source, tmp2 = amount; call_bank (mmc3.s, not the arena's) leaves X in tmp3, the kind.
hz_hit:
    lda #<ph_damage
    sta ptr4
    lda #>ph_damage
    sta ptr4+1
    lda #0
    sta tmp4
    ldx #DMG_HAZARD
    jmp _call_bank
hz_none:
    rts
; The scan. ptr1 = top (signed, below col_ylim here).
hz_scan:
    lda #0
    sta hz_n
    sta hz_t
    sta hz_t+1
    lda ptr1                                        ; Y:X = bottom + 1 = top + hbh
    clc
    adc _ph_hbh
    tax
    lda ptr1+1
    adc #0
    bmi hz_none                                     ; wholly above the Room
    tay
    cpx _col_ylim                                   ; past the bottom of the Room: rows * 16, so the last row is rows - 1
    sbc _col_ylim+1
    bcc :+
    ldx _col_ylim
    ldy _col_ylim+1
:   txa                                             ; Y:X = bottom; bottom + 1 = 0 means wholly above the Room
    bne :+
    tya
    beq hz_none
    dey
:   dex
    lda hz_lo,x                                     ; sreg+1 = the last row = bottom / 16
    ora hz_hi,y
    sta sreg+1
    ldx ptr1                                        ; hz_row = the first row = top / 16, 0 when top is negative
    ldy ptr1+1
    bpl :+
    ldx #0
    ldy #0
:   lda hz_lo,x
    ora hz_hi,y
    sta hz_row
    lda _ph_x+1                                     ; ptr1 = left = x + hbx
    clc
    adc _ph_hbx
    sta ptr1
    lda _ph_x+2
    adc #0
    sta ptr1+1
    lda ptr1                                        ; Y:X = right + 1 = left + hbw
    clc
    adc _ph_hbw
    tax
    lda ptr1+1
    adc #0
    tay
    txa                                             ; Y:X = right
    bne :+
    dey
:   dex
    tya
    bmi hz_none                                     ; wholly left of the Room
    cmp #$10
    bcs @wlim                                       ; 4096 or more: past the last column
    lda hz_lo,x                                     ; sreg = the last column = right / 16, at most col_wlim
    ora hz_hi,y
    cmp _col_wlim
    bcc :+
@wlim:
    lda _col_wlim
:   sta sreg
    ldx ptr1                                        ; hz_c0 = the first column = left / 16, 0 when left is negative
    ldy ptr1+1
    bpl :+
    ldx #0
    ldy #0
:   cpy #$10
    bcs @past                                       ; the first pixel is past the Room
    lda hz_lo,x
    ora hz_hi,y
    cmp _col_wlim
    beq :+
    bcc :+
@past:
    rts
:   sta hz_c0
@row:                                               ; ptr3 = the row pointer
    ldx hz_row
    lda _col_mode
    bne @w16
    lda _col_rowlo,x
    sta ptr3
    lda _col_rowhi,x
    sta ptr3+1
    jmp @cells
@w16:
    txa                                             ; stream_map + 16 * row (the high part first: lsr writes the carry)
    lsr a
    lsr a
    lsr a
    lsr a
    sta tmp1
    txa
    asl a
    asl a
    asl a
    asl a
    clc
    adc _stream_map
    sta ptr3
    lda tmp1
    adc _stream_map+1
    sta ptr3+1
@cells:
    ldy hz_c0
@cell:
    lda (ptr3),y
    tax
    lda _mt_props,x
    and #COL_TYPE_MASK
    cmp #COL_HAZARD
    beq @hazard
@next:
    cpy sreg
    bcs @row_end
    iny
    bne @cell
@row_end:
    lda hz_row
    cmp sreg+1
    bcs @done
    inc hz_row
    bne @row
@none:
    rts
@hazard:
.ifdef GATES
    lda _mt_props,x
    bit col_dyn_mask
    beq @count
    jsr hz_dynamic                                  ; a dynamic Metatile: the override list decides
    cmp #COL_HAZARD
    bne @next
@count:
.endif
    inc hz_n
    tya                                             ; t += 16 * column + 8 (the high part first: lsr writes the carry)
    lsr a
    lsr a
    lsr a
    lsr a
    sta tmp1
    tya
    asl a
    asl a
    asl a
    asl a
    ora #8
    clc
    adc hz_t
    sta hz_t
    lda tmp1
    adc hz_t+1
    sta hz_t+1
    jmp @next
@done:
    lda hz_n
    beq @none
    lda _ph_x+1                                     ; ptr2 = pc = x + hbx + hbw / 2
    clc
    adc _ph_hbx
    sta ptr2
    lda _ph_x+2
    adc #0
    sta ptr2+1
    lda _ph_hbw
    lsr a
    clc
    adc ptr2
    sta ptr2
    bcc :+
    inc ptr2+1
:   lda #0                                          ; ptr1 = n * pc (16 bit; n is a few cells)
    sta ptr1
    sta ptr1+1
    ldx hz_n
:   lda ptr1
    clc
    adc ptr2
    sta ptr1
    lda ptr1+1
    adc ptr2+1
    sta ptr1+1
    dex
    bne :-
    lda ptr1+1                                      ; the source: pc + 1, pc - 1 or pc

    cmp hz_t+1
    bne :+
    lda ptr1
    cmp hz_t
    beq @source
:   bcc @plus                                       ; n * pc below t: the Player is left of the mean center
    lda ptr2                                        ; pc - 1
    bne :+
    dec ptr2+1
:   dec ptr2
    jmp @source
@plus:
    inc ptr2
    bne @source
    inc ptr2+1
@source:
    lda ptr2
    sta ptr1
    lda ptr2+1
    sta ptr1+1
    lda _hz_damage
    sta tmp2
    jmp hz_hit
; x / 16 for a pixel x from 0 to 4095: hz_lo[low byte] | hz_hi[high byte].
hz_lo:
.repeat 256, i
    .byte i >> 4
.endrepeat
hz_hi:
.repeat 16, i
    .byte (i << 4) & $FF
.endrepeat
.ifdef GATES
; A dynamic hazard cell (rare): col_ov_props wants ptr1 = y pixel, ptr2 = x pixel, A = props, and clobbers Y, ptr3, tmp1. Out: A = the Collision_Type. Keeps Y and ptr3.
hz_dynamic:
    tya
    pha
    lda ptr3
    pha
    lda ptr3+1
    pha
    tya                                             ; ptr2 = 16 * column
    asl a
    asl a
    asl a
    asl a
    sta ptr2
    tya
    lsr a
    lsr a
    lsr a
    lsr a
    sta ptr2+1
    lda hz_row                                      ; ptr1 = 16 * row
    asl a
    asl a
    asl a
    asl a
    sta ptr1
    lda hz_row
    lsr a
    lsr a
    lsr a
    lsr a
    sta ptr1+1
    lda _mt_props,x
    jsr col_ov_props
    and #COL_TYPE_MASK
    sta tmp1
    pla
    sta ptr3+1
    pla
    sta ptr3
    pla
    tay
    lda tmp1
    rts
.endif
