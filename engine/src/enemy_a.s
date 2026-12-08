; The per-Enemy physics and the contact overlap test of the Enemy_Pool (task 10.2 parts F1 and F1b; R24.5 to R24.7, R24.21, R24.22, R26.3, R26.4, R26.6, R26.8, R3.15, R19.1;
; design 5.6). Built only with -D COMBAT, code bank 4 with enemy.c, which keeps the Lifecycle_State, the Archetype dispatch and the slow path of the contact damage.
;   unsigned char __fastcall__ enemy_step(unsigned char i)      the usual frame of an active Enemy after its Archetype update: enemy_physics, then 0 while the Player is invincible
;                                                              (damage_player does nothing then), else the result of enemy_overlap. 1 means: the caller runs `contact`.
;   void __fastcall__ enemy_physics(unsigned char i)           gravity, the terminal fall velocity, the move on y and the solid stop of one Enemy (R24.5 to R24.7, R24.21, R24.22).
;   void __fastcall__ enemy_knock(unsigned char i)             the Knockback motion on x of a stunned or knocked_back Enemy and its solid stop (R26.3, R26.4, R26.8, R26.20).
;   unsigned char __fastcall__ enemy_overlap(unsigned char i)  1 when the Enemy's contact damage is above 0 and its hitbox overlaps the Player_Hitbox by at least one pixel, else 0.
;   unsigned char __fastcall__ enemy_walk(unsigned char i)    one horizontal step of a walking Enemy (task 10.3 part B; R25.2 to R25.4): x:xf moves by the row's ER_SPEED (8.8) to the left when
;                                                              EF_LEFT is set, else to the right, with the Knockback motion's leading-column solid stop. Returns bit 0 = a wall (or the end of the
;                                                              world) blocked it, bit 1 = edge: the Enemy has gravity and the cell under its leading foot (the leading column of the box, the
;                                                              pixel row under the box, after the step) is not a solid Metatile. A flying Enemy (gravity 0) never reports an edge.
;   void __fastcall__ enemy_sine_v(unsigned char i)           the vertical half of a Sine_Flyer update (task 10.3 part D; R25.10 to R25.12): y = the spawn y (Archetype_State 0..1) + the offset of the
;                                                              phase (Archetype_State 4..5, the frame count in enemy_atimer), then the phase and the count advance (the count wraps at the period, the
;                                                              phase with it). The move goes through `phys` as a velocity of the whole distance (the flying Enemy has gravity 0), so a solid Metatile stops
;                                                              an Enemy with the Solid_Collision_Flag; the velocity is cleared again.
;   unsigned char __fastcall__ enemy_arch(unsigned char i)     the Archetype byte of the Enemy's row (the C dispatch switches on it).
; enemy_physics and enemy_knock replace the C functions `physics` and `knock` of part D with the same steps and results (the Model of test_enemy.py checks both, P13 included).
; The solid test looks at the leading edge only: the row of the box's last pixel and, for an Enemy that does not land in it, the row under the box (an Enemy resting there keeps no
; velocity); the row of the first pixel when rising; the column of the leading edge for the Knockback. The row under the box is tested only when it is another Metatile row, because
; the same row was just found free. A cell outside the Room is never solid (as in col_find).
; The Enemy hitbox faces right at origin + offset and is mirrored about the origin when the Enemy faces left (enemy.h): it starts at origin - offset - width.
; The cell lookup is col_find's (collide.s, the same Room map, limits and row pointers) done inline: one row set-up, then one indexed read for each column.
; Zero page (the cc65 runtime's scratch; no C code runs inside these routines): ptr4 = the row, tmp2 = i, tmp3:tmp4 = the new y (or x), sreg = the y of the row tested,
; ptr1 = the first column number, ptr3 = the map row, regsave+0..1 = the first cell's pixel, regsave+2 = the cell count - 1, regsave+3 = the loop counter.
.export _enemy_random_set, _enemy_random_next, _enemy_rand_state
.export _enemy_overlap, _enemy_step, _enemy_physics, _enemy_knock, _enemy_arch, _enemy_frame, _enemy_walk, _enemy_sine_v
.import _enemy_state, _enemy_timer, _enemy_count, _enemy_arch_update, _enemy_contact, _enemy_set_state, pusha
.import _enemy_def, _enemy_xf, _enemy_xl, _enemy_yl, _enemy_yf, _enemy_vyl, _enemy_vyh, _enemy_xyhi, _enemy_flags, _enemy_hit, _enemy_row_lo, _enemy_row_hi
.import _enemy_atimer, _enemy_astate, _enemy_param_table, _sine_table, _eproj_update
.import _ph_x, _ph_y, _ph_hbx, _ph_hby, _ph_hbw, _ph_hbh, _ph_inv, _mt_props
.import _col_mode, _col_ylim, _col_wlim, _col_rowlo, _col_rowhi
.importzp _stream_map
.importzp ptr1, ptr2, ptr3, ptr4, tmp1, tmp2, tmp3, tmp4, sreg, regsave
ER_CONTACT   = 1
ER_SPEED     = 2
ER_W         = 4
ER_H         = 5
ER_OX        = 6
ER_OY        = 7
ER_GRAVITY   = 8
ER_TERMINAL  = 10
ER_SOLID     = 13
ER_REACT     = 16
ER_KB_FRAMES = 17
ER_KB_SPEED  = 18
ER_STUN      = 20
ER_ARCH      = 23
EF_LEFT      = $01
EF_KB_RIGHT  = $02
COL_SOLID    = 1
COL_TYPE_MASK = 7
; N flag set when the signed 16 bit value alo/ahi is below blo/bhi
.macro LT16 alo, ahi, blo, bhi
.local ok
    sec
    lda alo
    sbc blo
    lda ahi
    sbc bhi
    bvc ok
    eor #$80
ok:
.endmacro
; ptr4 = the enemy_table row of Enemy A (row address table of combat.s); X = tmp2 = i. Clobbers A, Y.
.macro ROWPTR
    tax
    stx tmp2
    ldy _enemy_def,x
    lda _enemy_row_lo,y
    sta ptr4
    lda _enemy_row_hi,y
    sta ptr4+1
.endmacro
.segment "BANK4"
_enemy_arch:
    ROWPTR
    ldy #ER_ARCH
    lda (ptr4),y
    ldx #0
    rts
_enemy_step:
    ROWPTR
    jsr x0calc                  ; ptr2 = x0: the physics does not move on x, and keeps ptr2
    jsr phys
    lda _ph_inv
    bne no                      ; the Player is invincible: damage_player would do nothing
    ldy #ER_CONTACT
    lda (ptr4),y
    beq no                      ; contact damage 0: nothing
    jmp ovx
no: ldx #0
    lda #0
    rts
_enemy_overlap:
    ROWPTR
ov:                             ; X = i, ptr4 = the row
    ldy #ER_CONTACT
    lda (ptr4),y
    beq no                      ; contact damage 0: nothing
    jsr x0calc                  ; ptr2 = x0, X = i
ovx:                            ; ptr2 = x0
    ; px (tmp3:tmp4) = ph_x[1] + ph_x[2] * 256 + ph_hbx
    clc
    lda _ph_x+1
    adc _ph_hbx
    sta tmp3
    lda _ph_x+2
    adc #0
    sta tmp4
    ; x0 < px + pw
    clc
    lda tmp3
    adc _ph_hbw
    sta ptr1
    lda tmp4
    adc #0
    sta ptr1+1
    LT16 ptr2, ptr2+1, ptr1, ptr1+1
    bpl no
    ; px < x0 + w
    ldy #ER_W
    clc
    lda ptr2
    adc (ptr4),y
    sta ptr1
    lda ptr2+1
    adc #0
    sta ptr1+1
    LT16 tmp3, tmp4, ptr1, ptr1+1
    bpl no
    ; y0 (ptr3) = origin y + oy
    ldx tmp2
    lda _enemy_xyhi,x
    lsr
    lsr
    lsr
    lsr
    sta ptr3+1
    ldy #ER_OY
    lda (ptr4),y
    clc
    adc _enemy_yl,x
    sta ptr3
    lda (ptr4),y
    bpl :+
    lda #$FF
    bne :++
:   lda #0
:   adc ptr3+1                  ; carry from the low byte add; lda/bpl/bne do not change it
    sta ptr3+1
    ; py (tmp3:tmp4) = ph_y[1] + ph_y[2] * 256 + ph_hby
    clc
    lda _ph_y+1
    adc _ph_hby
    sta tmp3
    lda _ph_y+2
    adc #0
    sta tmp4
    ; y0 < py + ph
    clc
    lda tmp3
    adc _ph_hbh
    sta ptr1
    lda tmp4
    adc #0
    sta ptr1+1
    LT16 ptr3, ptr3+1, ptr1, ptr1+1
    bpl no2
    ; py < y0 + h
    ldy #ER_H
    clc
    lda ptr3
    adc (ptr4),y
    sta ptr1
    lda ptr3+1
    adc #0
    sta ptr1+1
    LT16 tmp3, tmp4, ptr1, ptr1+1
    bpl no2
    ldx #0
    lda #1
    rts
no2:
    ldx #0
    lda #0
    rts
_enemy_physics:
    ROWPTR
    jsr x0calc
    jmp phys
_enemy_knock:
    ROWPTR
    jmp knock
; ---- void enemy_frame(void): one gameplay frame of every entry (design 5.6, the update order of enemy.c):
;   spawning, dying: the timer only; at 0 the entry is active (spawning) or free (dying), through enemy_set_state.
;   active: the Archetype update (C), then enemy_step; on an overlap with a Player that can be hurt, enemy_contact (C) calls damage_player.
;   stunned, knocked_back: the Knockback motion and the physics, one frame less of the Hit_Reaction (active again at 0, R31.9), then the contact (skipped while the Player is
;   invincible: damage_player would do nothing).
; The entry number stays on the hardware stack across the C calls, which may use every zero page scratch byte.
LC_SPAWNING_B  = 1 << 5
LC_ACTIVE_B    = 2 << 5
LC_STUNNED_B   = 3 << 5
LC_KNOCKED_B   = 4 << 5
LC_DYING_B     = 5 << 5
LC_DESPAWNED   = 0
LC_ACTIVE      = 2
_enemy_frame:
    ldx #0
ef_loop:
    cpx _enemy_count
    bcc :+
    jmp _eproj_update           ; task 10.3 part E: the Enemy projectiles, once a frame (eproj.s, the same bank)
:   txa
    pha
    lda _enemy_state,x
    and #$E0
    cmp #LC_ACTIVE_B
    beq ef_active
    cmp #LC_SPAWNING_B
    beq ef_spawning
    cmp #LC_DYING_B
    beq ef_dying
    cmp #LC_STUNNED_B
    beq ef_react
    cmp #LC_KNOCKED_B
    beq ef_react
ef_next:
    pla
    tax
    inx
    bne ef_loop
ef_spawning:
    dec _enemy_timer,x
    bne ef_next
    lda #LC_ACTIVE
    bne ef_set
ef_dying:
    dec _enemy_timer,x
    bne ef_next
    lda #LC_DESPAWNED
ef_set:                         ; enemy_set_state(i, A)
    pha
    txa
    jsr pusha
    pla
    jsr _enemy_set_state
    jmp ef_next
ef_active:
    txa
    jsr _enemy_arch_update
    tsx
    lda $0101,x
    jsr _enemy_step
    beq ef_next
ef_contact:
    tsx
    lda $0101,x
    jsr _enemy_contact
    jmp ef_next
ef_react:
    txa
    ROWPTR
    jsr knock
    jsr x0calc
    jsr phys
    ldx tmp2
    lda _enemy_hit,x
    beq :+
    dec _enemy_hit,x
    bne :++
:   lda #LC_ACTIVE              ; R31.9: the Hit_Reaction is over
    pha
    txa
    jsr pusha
    pla
    jsr _enemy_set_state
:   lda _ph_inv
    bne ef_next
    beq ef_contact
; ---- x0calc: ptr2 = the first x pixel of the hitbox, x + ox facing right, x - ox - w facing left (signed 16 bit). In: tmp2 = i, ptr4 = the row. Out: X = i. Clobbers A, Y, tmp1.
x0calc:
    ldx tmp2
    lda _enemy_xyhi,x
    and #$0F
    sta tmp1                    ; tmp1:A = x
    lda _enemy_flags,x
    lsr                         ; C = EF_LEFT
    lda _enemy_xl,x
    ldy #ER_OX
    bcs @left
    clc                         ; x + ox
    adc (ptr4),y
    sta ptr2
    lda (ptr4),y
    bpl :+
    lda #$FF
    bne :++
:   lda #0
:   adc tmp1
    sta ptr2+1
    rts
@left:
    sec                         ; x - ox
    sbc (ptr4),y
    sta ptr2
    lda (ptr4),y
    bpl :+
    lda #$FF
    bne :++
:   lda #0
:   eor #$FF                    ; tmp1 - sign - borrow = tmp1 + ~sign + C
    adc tmp1
    sta ptr2+1
    ldy #ER_W                   ; - w
    sec
    lda ptr2
    sbc (ptr4),y
    sta ptr2
    bcs :+
    dec ptr2+1
:   rts
; ROWSETUP: the Metatile row of the pixel y = sreg, the way col_find (collide.s) finds it: C clear and ptr3 = the row's first map byte (index it with the column), or C set when y is
; outside the Room (no cell of the row is solid). Clobbers A, X; keeps Y.
.macro ROWSETUP
.local w16, ok, out, done
    lda _col_mode
    bne w16
    lda sreg+1                  ; the table of row pointers: y is below 208
    bne out
    lda sreg
    cmp _col_ylim
    bcs out
    lsr
    lsr
    lsr
    lsr
    tax
    lda _col_rowlo,x
    sta ptr3
    lda _col_rowhi,x
    sta ptr3+1
    clc
    bcc done
w16:
    lda sreg+1                  ; width 16: the row starts at map + (y & $FFF0)
    cmp _col_ylim+1
    bcc ok
    bne out
    lda sreg
    cmp _col_ylim
    bcs out
ok: lda sreg
    and #$F0
    clc
    adc _stream_map
    sta ptr3
    lda sreg+1
    adc _stream_map+1
    sta ptr3+1
    clc
    bcc done
out:
    sec
done:
.endmacro
; SOLIDY: Z clear (beq not taken) when the Metatile at column Y of the row ptr3 is solid. Clobbers A, X.
.macro SOLIDY
    lda (ptr3),y
    tax
    lda _mt_props,x
    and #COL_TYPE_MASK
    cmp #COL_SOLID
.endmacro
; ---- xcells: the columns of the box x0 (ptr2) to x0 + w - 1 for srow: ptr1 = the first column number (x0 >> 4; the high byte is only tested for 0, so $FF for a negative x0
; and 1 for 4096 and more), regsave+2 = columns - 1 = ((x0 & 15) + w - 1) >> 4 (negative: none, for w = 0 with x0 on a column boundary). Keeps ptr2. Clobbers A, Y, tmp1.
xcells:
    lda ptr2
    ldy #ER_W
    jsr span
    sta regsave+2
    lda ptr2+1
    asl
    asl
    asl
    asl
    sta tmp1
    lda ptr2
    lsr
    lsr
    lsr
    lsr
    ora tmp1
    sta ptr1
    lda ptr2+1
    bmi @hi                     ; negative: $FF
    cmp #$10
    lda #0
    rol                         ; 1 for 4096 and more, else 0
@hi:
    sta ptr1+1
    rts
; span: A = cells - 1 = ((lo & 15) + len - 1) >> 4 of a span that starts at the pixel lo (A on entry, its low byte) and is len = (ptr4),Y pixels long; $FF (none) for len 0
; on a cell boundary, 0 for len 0 inside a cell (the C loops of part D did the same). Clobbers tmp1.
span:
    and #$0F
    sta tmp1
    lda (ptr4),y
    beq @len0
    clc
    sbc #0                      ; len - 1 (C clear: subtracts 1)
    clc
    adc tmp1                    ; 0 to 269: bit 8 in C
    ror
    lsr
    lsr
    lsr
    rts
@len0:
    lda tmp1
    beq :+
    lda #0
    rts
:   lda #$FF
    rts
; ycells: the rows of the box y0 (sreg) to y0 + h - 1 for scol: regsave+0..1 = the first row pixel (y0 & $FFF0), regsave+2 = rows - 1. Clobbers A, Y, tmp1.
ycells:
    lda sreg
    and #$F0
    sta regsave
    lda sreg+1
    sta regsave+1
    lda sreg
    ldy #ER_H
    jsr span
    sta regsave+2
    rts
; ---- srow: A = 1 (Z clear) when a cell of the row at y = sreg, columns from xcells (ptr1, regsave+2), holds a solid Metatile, else A = 0 (Z set). A column outside the Room
; (a negative one, or one past the last column col_wlim) is not solid, as in col_find. Keeps ptr1, regsave.
srow:
    lda regsave+2
    bmi sr_none
    sta regsave+3
    ROWSETUP
    bcs sr_none
    lda ptr1+1
    sta tmp1
    ldy ptr1
sr_loop:
    lda tmp1
    bne sr_next                   ; a negative column, or 256 and more: outside
    cpy _col_wlim
    beq :+
    bcs sr_next
:   SOLIDY
    beq sr_hit
sr_next:
    dec regsave+3
    bmi sr_none
    iny
    bne sr_loop
    inc tmp1
    jmp sr_loop
sr_none:
    lda #0
    rts
sr_hit:
    lda #1
    rts
; ---- scol: the same for the column of the pixel x = ptr2, rows from cells (regsave+0..1 = the first row pixel, regsave+2). Clobbers sreg, regsave.
scol:
    lda regsave+2
    bmi sr_none
    sta regsave+3
    lda ptr2+1                  ; the column: x >> 4, inside when 0 to col_wlim
    cmp #$10
    bcs sr_none                 ; negative, or 4096 and more
    asl
    asl
    asl
    asl
    sta tmp1
    lda ptr2
    lsr
    lsr
    lsr
    lsr
    ora tmp1
    cmp _col_wlim
    beq :+
    bcs sc_none
:   tay
    lda regsave
    sta sreg
    lda regsave+1
    sta sreg+1
sc_loop:
    ROWSETUP
    bcs sc_next
    SOLIDY
    beq sc_hit
sc_next:
    dec regsave+3
    bmi sc_none
    lda sreg
    clc
    adc #16
    sta sreg
    bcc sc_loop
    inc sreg+1
    jmp sc_loop
sc_none:
    lda #0
    rts
sc_hit:
    lda #1
    rts
; ---- phys: the physics of one Enemy. In: X = tmp2 = i, ptr4 = the row, ptr2 = x0 (x0calc). Keeps ptr2.
phys:
    ldy #ER_GRAVITY
    lda (ptr4),y
    iny
    ora (ptr4),y
    bne @grav
    lda _enemy_vyl,x            ; no gravity: the velocity it has
    sta tmp3
    ora _enemy_vyh,x
    bne :+
    rts                         ; no gravity and no velocity: nothing moves (a flying Enemy, or one at rest)
:   lda _enemy_vyh,x
    sta tmp4
    jmp @move
@grav:
    dey                         ; vy += g
    clc
    lda _enemy_vyl,x
    adc (ptr4),y
    sta tmp3
    iny
    lda _enemy_vyh,x
    adc (ptr4),y
    sta tmp4
    ldy #ER_TERMINAL            ; vy = terminal when vy > terminal (signed)
    lda (ptr4),y
    cmp tmp3
    iny
    lda (ptr4),y
    sbc tmp4
    bvc :+
    eor #$80
:   bpl @vok
    lda (ptr4),y
    sta tmp4
    dey
    lda (ptr4),y
    sta tmp3
@vok:
    lda tmp3
    ora tmp4
    bne @move
    sta _enemy_vyl,x            ; vy is 0: only the velocity is stored
    sta _enemy_vyh,x
    rts
@move:
    lda tmp3
    sta _enemy_vyl,x
    lda tmp4
    sta _enemy_vyh,x
    lda _enemy_xyhi,x           ; py (tmp4:tmp3) = y + (vy >> 8) + the carry of the fraction add
    lsr
    lsr
    lsr
    lsr
    sta sreg+1
    clc
    lda _enemy_yf,x
    adc tmp3
    sta _enemy_yf,x
    lda _enemy_yl,x
    adc tmp4
    sta tmp3
    lda tmp4
    bmi @neg
    lda sreg+1
    adc #0
    jmp @hi
@neg:
    lda sreg+1
    adc #$FF
@hi:
    sta tmp4
    bmi @top
    cmp #$10
    bcs @bottom
    ldy #ER_SOLID
    lda (ptr4),y
    beq @store
    jsr solid_y
    jmp @store
@top:
    lda #0                      ; py < 0: 0, fraction and velocity cleared
    sta tmp3
    sta tmp4
    beq @zero
@bottom:
    lda #$FF                    ; py > 4095: 4095
    sta tmp3
    lda #$0F
    sta tmp4
@zero:
    lda #0
    sta _enemy_yf,x
    sta _enemy_vyl,x
    sta _enemy_vyh,x
@store:
    ldx tmp2
    lda tmp3
    sta _enemy_yl,x
    lda tmp4
    asl
    asl
    asl
    asl
    sta tmp1
    lda _enemy_xyhi,x
    and #$0F
    ora tmp1
    sta _enemy_xyhi,x
    rts
; ---- solid_y: the solid stop of a moving Enemy with the Solid_Collision_Flag (py in tmp4:tmp3, vy not 0, X = i).
solid_y:
    lda _enemy_vyh,x
    pha
    jsr xcells                  ; the columns of the box
    ldy #ER_OY                  ; sreg = py + oy, the first row of the box
    lda (ptr4),y
    clc
    adc tmp3
    sta sreg
    lda (ptr4),y
    bpl :+
    lda #$FF
    bne :++
:   lda #0
:   adc tmp4
    sta sreg+1
    pla
    bmi @up
    ldy #ER_H                   ; sreg = py + oy + h - 1, the last row of the box
    lda (ptr4),y
    clc
    adc sreg
    sta sreg
    bcc :+
    inc sreg+1
:   lda sreg
    bne :+
    dec sreg+1
:   dec sreg
    jsr srow
    bne @land
    lda sreg                    ; the row under the box: another Metatile row only when the last pixel is the bottom one of its row
    and #$0F
    cmp #$0F
    bne @free
    inc sreg
    bne :+
    inc sreg+1
:   jsr srow
    bne @rest
@free:
    rts
@land:                          ; py = (sreg & $FFF0) - h - oy: the box ends on the row above the solid Metatile
    lda sreg
    and #$F0
    ldy #ER_H
    sec
    sbc (ptr4),y
    sta tmp3
    lda sreg+1
    sbc #0
    sta tmp4
    jsr suboy
@rest:
    ldx tmp2                    ; landed, resting or stopped: no fraction and no velocity
    lda #0
    sta _enemy_yf,x
    sta _enemy_vyl,x
    sta _enemy_vyh,x
    rts
@up:
    jsr srow
    bne :+
    rts
:   lda sreg                    ; py = (sreg & $FFF0) + 16 - oy: the box starts on the row below the solid Metatile
    and #$F0
    clc
    adc #16
    sta tmp3
    lda sreg+1
    adc #0
    sta tmp4
    jsr suboy
    jmp @rest
suboy:                          ; tmp4:tmp3 -= oy (signed)
    ldy #ER_OY
    lda (ptr4),y
    ldy #0
    cmp #$80
    bcc :+
    dey
:   sty tmp1
    ldy #ER_OY
    sec
    lda tmp3
    sbc (ptr4),y
    sta tmp3
    lda tmp4
    sbc tmp1
    sta tmp4
    rts
; ---- knock: the Knockback motion (X = tmp2 = i, ptr4 = the row), the steps of the C function it replaced:
;   the motion runs for a Hit_Reaction of knockback (1), or of both (3) while more than stun - Knockback frames are left; x:xf moves by the Knockback speed (8.8) away from the
;   Hit_Source (EF_KB_RIGHT: to the right) and is clamped to 0..4095 (fraction 0); with the Solid_Collision_Flag the leading column of the box is tested over its rows and the box
;   stops on the boundary of a solid Metatile (moving left, a box past pixel 0 stops at 0); last, a negative x becomes 0.
knock:
    ldy #ER_REACT
    lda (ptr4),y
    cmp #3
    bne @k1
    ldy #ER_STUN
    lda (ptr4),y
    ldy #ER_KB_FRAMES
    sec
    sbc (ptr4),y
    jmp @gate
@k1:
    cmp #1
    beq :+
    rts                         ; stun alone, or none: no motion
:   lda #0
@gate:
    cmp _enemy_hit,x            ; left <= gate: the Knockback motion is over
    bcc :+
    rts
:   lda _enemy_flags,x
    and #EF_KB_RIGHT
    sta ptr1                    ; the direction of the step: 0 = left
    lda #ER_KB_SPEED
    sta ptr3                    ; the row offset of the speed (8.8)
    lda #0
    sta ptr1+1                  ; the result: 1 = stopped by a solid Metatile or the end of the world
; ---- mvx: the horizontal step of knock and walk (X = tmp2 = i, ptr4 = the row, ptr1 = the direction, ptr3 = the speed's row offset, ptr1+1 = 0): x:xf moves, is clamped, and stops at a solid
;   Metatile (ptr1+1 = 1 then). Ends with tmp4:tmp3 = the new x.
mvx:
    lda _enemy_xyhi,x
    and #$0F
    sta tmp4                    ; tmp4:tmp3:xf = x (signed 16 bit pixel and the fraction)
    lda _enemy_xl,x
    sta tmp3
    lda ptr1
    beq @kleft
    ldy ptr3
    clc
    lda _enemy_xf,x
    adc (ptr4),y
    sta _enemy_xf,x
    iny
    lda tmp3
    adc (ptr4),y
    sta tmp3
    bcc :+
    inc tmp4
:   jmp @clamp
@kleft:
    ldy ptr3
    sec
    lda _enemy_xf,x
    sbc (ptr4),y
    sta _enemy_xf,x
    iny
    lda tmp3
    sbc (ptr4),y
    sta tmp3
    bcs @clamp
    dec tmp4
@clamp:
    lda tmp4
    bpl :+
    lda #0                      ; x < 0: 0
    sta tmp3
    sta tmp4
    beq @czero
:   cmp #$10
    bcc @solid
    lda #$FF                    ; x > 4095: 4095
    sta tmp3
    lda #$0F
    sta tmp4
@czero:
    lda #1
    sta ptr1+1                  ; blocked by the end of the world
    lda #0
    sta _enemy_xf,x
@solid:
    ldy #ER_SOLID
    lda (ptr4),y
    bne :+
    jmp @kstore
:   jsr kx0                     ; ptr2 = x0 of the new x
    jsr ky0                     ; the rows of the box: y0 = y + oy, h rows
    jsr ycells                  ; regsave = the first row pixel, regsave+2 = rows - 1
    lda ptr1
    beq @sleft
    jsr xedge                   ; edge = x0 + w - 1
    jsr scol
    beq @unkx
    lda ptr2                    ; x0 = (edge & $FFF0) - w
    and #$F0
    ldy #ER_W
    sec
    sbc (ptr4),y
    sta ptr2
    bcs :+
    dec ptr2+1
:   jmp @stopped
@sleft:
    lda ptr2+1
    bpl :+
    lda #0                      ; x0 < 0: 0
    sta ptr2
    sta ptr2+1
    beq @stopped
:   jsr scol
    beq @unkx
    lda ptr2                    ; x0 = (x0 & $FFF0) + 16
    and #$F0
    clc
    adc #16
    sta ptr2
    bcc @stopped
    inc ptr2+1
@stopped:
    ldx tmp2
    lda #1
    sta ptr1+1                  ; blocked by a solid Metatile
    lda #0
    sta _enemy_xf,x
    jsr unkx                    ; x from x0
    jmp @neg
@unkx:
    jmp @kstore                 ; no stop: x is unchanged (x0 came from it)
@neg:
    lda tmp4
    bpl @kstore
    lda #0                      ; x < 0: 0
    sta tmp3
    sta tmp4
    ldx tmp2
    sta _enemy_xf,x
@kstore:
    ldx tmp2
    lda tmp3
    sta _enemy_xl,x
    lda _enemy_xyhi,x
    and #$F0
    sta tmp1
    lda tmp4
    and #$0F
    ora tmp1
    sta _enemy_xyhi,x
    rts
; ky0: sreg = y + oy (signed 16 bit). X = i. Clobbers A, X, Y.
ky0:
    ldx tmp2
    lda _enemy_xyhi,x
    lsr
    lsr
    lsr
    lsr
    sta sreg+1
    ldy #ER_OY
    lda (ptr4),y
    clc
    adc _enemy_yl,x
    sta sreg
    lda (ptr4),y
    bpl :+
    lda #$FF
    bne :++
:   lda #0
:   adc sreg+1
    sta sreg+1
    rts
; xedge: ptr2 = ptr2 + w - 1, the last pixel of a box that starts at ptr2. Clobbers A, Y.
xedge:
    ldy #ER_W
    clc
    lda ptr2
    adc (ptr4),y
    sta ptr2
    bcc :+
    inc ptr2+1
:   lda ptr2
    bne :+
    dec ptr2+1
:   dec ptr2
    rts
; ---- enemy_walk (R25.2 to R25.4): the step of mvx at the row's ER_SPEED toward EF_LEFT, then the edge test of a grounded Enemy: the cell of the pixel row under the box at its leading column
;   (the first pixel facing left, the last facing right; the box is mirrored, kx0) must be a solid Metatile, else bit 1 of the result. A cell outside the Room is not solid.
_enemy_walk:
    ROWPTR
    lda _enemy_flags,x
    and #EF_LEFT
    eor #EF_LEFT                ; 1 = to the right
    sta ptr1
    lda #ER_SPEED
    sta ptr3
    lda #0
    sta ptr1+1
    jsr mvx
    ldy #ER_GRAVITY
    lda (ptr4),y
    iny
    ora (ptr4),y
    beq @out                    ; no gravity: no edge test
    jsr kx0                     ; ptr2 = x0 of the new x
    lda _enemy_flags,x
    lsr
    bcs :+                      ; facing left: the leading pixel is the first
    jsr xedge
:   jsr ky0
    ldy #ER_H
    clc
    lda sreg
    adc (ptr4),y
    sta regsave                 ; the pixel row under the box
    lda sreg+1
    adc #0
    sta regsave+1
    lda #0
    sta regsave+2               ; one row
    jsr scol
    bne @out                    ; supported
    lda ptr1+1
    ora #2
    sta ptr1+1
@out:
    lda ptr1+1
    ldx #0
    rts
; ---- enemy_sine_v. Param row (enemy_param_table + 1 + def * 8): 0 amplitude, 1 period, 5-6 phase step. offset = (amplitude * sine_table[i6] + 127) / 255 (as (x + (x >> 8) + 1) >> 8, exact for this range),
;   negative in the second half of the phase; i6 = the low 6 bits of the phase high byte, mirrored (63 - i6) in the odd quarters. Scratch: tmp1 = def * 8, tmp3 = i * 8, tmp4 = the phase high byte.
_enemy_sine_v:
    tax
    stx tmp2
    lda _enemy_def,x
    asl
    asl
    asl
    sta tmp1
    txa
    asl
    asl
    asl
    sta tmp3
    tax                         ; X = i * 8
    ldy tmp1                    ; Y = def * 8
    lda _enemy_astate+5,x
    sta tmp4
    and #$3F
    sta regsave
    lda tmp4
    and #$40
    beq :+
    lda #63
    sec
    sbc regsave
    sta regsave
:   lda _enemy_param_table+1,y  ; the amplitude
    sta regsave+1
    clc                         ; the phase advances by the step; the count by 1, both wrap at the period
    lda _enemy_astate+4,x
    adc _enemy_param_table+6,y
    sta _enemy_astate+4,x
    lda _enemy_astate+5,x
    adc _enemy_param_table+7,y
    sta _enemy_astate+5,x
    ldx tmp2
    inc _enemy_atimer,x
    lda _enemy_atimer,x
    cmp _enemy_param_table+2,y
    bcc :+
    lda #0
    sta _enemy_atimer,x
    ldx tmp3
    sta _enemy_astate+4,x
    sta _enemy_astate+5,x
:   ldx regsave
    lda _sine_table,x
    sta ptr1
    lda #0
    sta ptr2
    sta ptr2+1
    ldx #8                      ; ptr2 = amplitude * entry, most significant bit first
@mul:
    asl ptr2
    rol ptr2+1
    asl ptr1
    bcc @nomul
    clc
    lda ptr2
    adc regsave+1
    sta ptr2
    bcc @nomul
    inc ptr2+1
@nomul:
    dex
    bne @mul
    clc                         ; + 127
    lda ptr2
    adc #127
    sta ptr2
    bcc :+
    inc ptr2+1
:   sec                         ; q = hi((x + hi(x) + 1))
    lda ptr2
    adc ptr2+1
    lda ptr2+1
    adc #0
    sta ptr1                    ; the magnitude, 0 to 64
    lda #0
    sta ptr1+1
    lda tmp4
    bpl @pos
    sec                         ; the second half of the phase: negative
    lda #0
    sbc ptr1
    sta ptr1
    lda #0
    sbc #0
    sta ptr1+1
@pos:
    ldx tmp3
    clc                         ; ptr1 = spawn y + offset - y
    lda _enemy_astate,x
    adc ptr1
    sta ptr1
    lda _enemy_astate+1,x
    adc ptr1+1
    sta ptr1+1
    ldx tmp2
    lda _enemy_xyhi,x
    lsr
    lsr
    lsr
    lsr
    sta tmp1
    sec
    lda ptr1
    sbc _enemy_yl,x
    sta ptr1
    lda ptr1+1
    sbc tmp1
    beq @dpos                   ; the distance clamped to -127..127 (a stopped Enemy is still catching up)
    cmp #$FF
    beq @dneg
    bmi @cneg
@cpos:
    lda #127
    bne @dset
@cneg:
    lda #$81
    bne @dset
@dpos:
    lda ptr1
    bpl @dset
    bmi @cpos
@dneg:
    lda ptr1
    bmi @dset
    bpl @cneg
@dset:
    beq @sdone                  ; no distance: nothing moves
    sta tmp1
    lda tmp2
    ROWPTR
    lda tmp1
    sta _enemy_vyh,x
    lda #0
    sta _enemy_vyl,x
    sta _enemy_yf,x
    jsr x0calc
    jsr phys
    ldx tmp2
    lda #0
    sta _enemy_vyl,x
    sta _enemy_vyh,x
@sdone:
    rts
; kx0: ptr2 = x0 of the x in tmp4:tmp3 (x + ox facing right, x - ox - w facing left). X = i. Clobbers A, Y, tmp1.
kx0:
    ldx tmp2
    ldy #ER_OX
    lda (ptr4),y
    ldy #0
    cmp #$80
    bcc :+
    dey
:   sty tmp1                    ; the sign of ox
    lda _enemy_flags,x
    lsr
    bcs @left
    ldy #ER_OX
    clc
    lda tmp3
    adc (ptr4),y
    sta ptr2
    lda tmp4
    adc tmp1
    sta ptr2+1
    rts
@left:
    ldy #ER_OX
    sec
    lda tmp3
    sbc (ptr4),y
    sta ptr2
    lda tmp4
    sbc tmp1
    sta ptr2+1
    ldy #ER_W
    sec
    lda ptr2
    sbc (ptr4),y
    sta ptr2
    bcs :+
    dec ptr2+1
:   rts
; unkx: tmp4:tmp3 = the x of the box start ptr2 (x0 + ox + w facing left, x0 - ox facing right). Clobbers A, Y, tmp1.
unkx:
    ldx tmp2
    ldy #ER_OX
    lda (ptr4),y
    ldy #0
    cmp #$80
    bcc :+
    dey
:   sty tmp1
    lda _enemy_flags,x
    lsr
    bcs @left
    ldy #ER_OX
    sec
    lda ptr2
    sbc (ptr4),y
    sta tmp3
    lda ptr2+1
    sbc tmp1
    sta tmp4
    rts
@left:
    ldy #ER_OX
    clc
    lda ptr2
    adc (ptr4),y
    sta tmp3
    lda ptr2+1
    adc tmp1
    sta tmp4
    ldy #ER_W
    clc
    lda tmp3
    adc (ptr4),y
    sta tmp3
    bcc :+
    inc tmp4
:   rts

; Enemy_Random (task 10.4 part B; R27.6 to R27.14, design 5.6, P18): a 16 bit xorshift (shifts 7, 9, 8; period 65535 over every nonzero state), the 2 bytes of the miscellaneous row of
; ram-budget.md. The state advances only in _enemy_random_next (R27.10).
;   void __fastcall__ enemy_random_set(unsigned int state)    sets the state (A = low, X = high byte) to the given value (R27.11); a Room load passes the seed of R27.9 (enemy_random_room, enemy.c).
;   unsigned char enemy_random_next(void)                      advances the state once: x ^= x << 7; x ^= x >> 9; x ^= x << 8, and returns the high byte (X = 0). Clobbers tmp1.
.segment "BSS"
_enemy_rand_state: .res 2
.segment "BANK4"
_enemy_random_set:
    sta _enemy_rand_state
    stx _enemy_rand_state+1
    rts
_enemy_random_next:
    lda _enemy_rand_state+1
    lsr a                       ; carry = bit 0 of the high byte
    lda _enemy_rand_state
    ror a                       ; (x << 7) high byte
    sta tmp1
    lda #0
    ror a                       ; (x << 7) low byte: bit 0 of the low byte in bit 7
    eor _enemy_rand_state
    sta _enemy_rand_state
    lda _enemy_rand_state+1
    eor tmp1
    sta _enemy_rand_state+1
    lsr a                       ; x >> 9 is the high byte >> 1 in the low byte
    eor _enemy_rand_state
    sta _enemy_rand_state
    eor _enemy_rand_state+1     ; x << 8: the low byte into the high byte
    sta _enemy_rand_state+1
    ldx #0
    rts
