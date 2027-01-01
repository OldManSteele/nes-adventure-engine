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
.export _eproj_spawn, _enemy_arch_update, _enemy_overlap, _enemy_step, _enemy_physics, _enemy_knock, _enemy_arch, _enemy_frame, _enemy_walk, _enemy_sine_v, _enemy_sine_h
.import _enemy_state, _enemy_timer, _enemy_count, _enemy_contact, _enemy_set_state, pusha, popa
.import _enemy_def, _enemy_xf, _enemy_xl, _enemy_yl, _enemy_yf, _enemy_vyl, _enemy_vyh, _enemy_xyhi, _enemy_flags, _enemy_hit, _enemy_row_lo, _enemy_row_hi
.import _enemy_atimer, _enemy_astate, _enemy_param_table, _sine_table, _eproj_update
.ifdef PLATFORM
.import platform_update, _call_bank      ; R65 (platform_a.s, code bank 11)
.endif
.ifdef FREEZE
.import _enemy_frz_lo, _enemy_frz_hi
.endif
.import _enemy_grace, _enemy_grace_table, _rl_type, _cam_x, _vcam_y
.import _proj_kind, _proj_age, _proj_xlo, _proj_xhi, _proj_ylo, _proj_yhi, _proj_vx, _proj_vy, _projectile_table
.ifndef ARENA
.import _eproj_budget_ok
.else
.import _projectile_box_table, _sprite_table, mmc3_set_r7     ; task 13.3 part F1: the R27.2 check of the arena's Enemy shots (ep_check below)
.importzp _bank_r7, _sprite_table_bank
.include "config_generated.inc"     ; SPRITE_BUDGET_ENEMY_PROJECTILES
.endif
.ifdef GAME_SOUNDS
.include "sound_hook.inc"           ; SOUND_EVENT (task 13.4 part D1): task 29.2 sounds (R46.13) uses it for the events thaw and lava_fireball
.endif
.import _ph_x, _ph_y, _ph_hbx, _ph_hby, _ph_hbw, _ph_hbh, _ph_inv, _mt_props
.import _col_mode, _col_ylim, _col_wlim, _col_rowlo, _col_rowhi
.ifdef DRIFT
.import _drift_lo, _drift_hi                    ; task 13B.6: the drift velocity of each Metatile (Fixed_Point_8_8, low and high byte arrays)
.endif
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
EF_FROZEN    = $80                ; task 29.2 part B (-D FREEZE): a frozen Enemy: enemy_frame only counts its time down (enemy_frz_lo/hi); oam_build.s draws it with the frozen palette, combat.s sets and restarts it
EF_HIDDEN    = $40                ; task 29.2 (-D FIREBALL): a waiting Fireball: not drawn, no contact, no target (combat.s, oam_build.s)
EF_GRACE     = $20                ; Spawn_Grace (R29.32): the grace counter has started (the Enemy has been inside the Camera_View)
.ifdef DRIFT
DRIFT_SPEED  = $FF              ; task 13B.6: the ptr3 value that tells mvx to take the speed from ptr2 (a row offset is never $FF)
.endif
COL_SOLID    = 1
COL_PLATFORM = 2                ; engine fix list item 3: srow and scol with X = COL_PLATFORM also find platforms (one-way, from above)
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
.ifdef FIREBALL
    ldy #ER_ARCH                ; a Fireball has no physics step (it moves in fireball_update); a hidden one has no contact either
    lda (ptr4),y
    cmp #ARX_FIREBALL
    bne @phys
    lda _enemy_flags,x
    and #EF_HIDDEN
    bne no
    beq @inv                    ; always
@phys:
.endif
    jsr phys
.ifdef DRIFT
    jsr enemy_drift             ; task 13B.6: a Metatile with a drift under the feet carries the Enemy (R54.2)
    jsr x0calc                  ; ptr2 = x0 of the (possibly moved) Enemy for the overlap test
.endif
@inv:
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
; ---- the Archetype update (task 10.8 part 3b; the C functions enemy_arch_update, patrol_update and shooter_update of enemy.c, which cost about 3,000 cycles a frame for 5 Enemies, in assembler; same rules, see the
;   comment in enemy.c). Called by enemy_frame for active entries only: stunned and knocked_back ones never get here (R31.7).
;   void __fastcall__ enemy_arch_update(unsigned char i)       dispatch on ER_ARCH: 1 Patrol, 2 Shooter, 3 Sine_Flyer, any other (NONE, the stubs): nothing.
;   patrol_update (A = i)                                       R25.2 to R25.4: enemy_walk; a wall or an edge flips EF_LEFT, an edge also puts x, xyhi and xf back (the Enemy never overhangs an edge).
;   shooter_update (A = i)                                      R25.5 to R25.9, R27.2: see enemy.c. All sums are signed 16 bit and cannot overflow (x0 is 0 to 4095, the Player's box and the offsets are bytes).
ARX_PATROL     = 1
ARX_SHOOTER    = 2
ARX_SINE_FLYER = 3
ARX_FIREBALL   = 9
ARX_PLATFORM   = 10              ; R65: the moving platform
; PRPTR: ptr3 = enemy_param_table + 1 + def * 8 (the 8 byte row of the Enemy's definition: 0 range in Tiles, 1 fire interval, 2 flags (bit 0 patrol); 16 bit, def may be any byte). In: X = i. Clobbers A, Y.
.macro PRPTR
    ldy _enemy_def,x
    tya
    lsr
    lsr
    lsr
    lsr
    lsr
    clc
    adc #>(_enemy_param_table+1)
    sta ptr3+1
    tya
    asl
    asl
    asl
    clc
    adc #<(_enemy_param_table+1)
    sta ptr3
    bcc :+
    inc ptr3+1
:
.endmacro
_enemy_arch_update:
    ROWPTR                      ; X = tmp2 = i, ptr4 = the row
    ldy #ER_ARCH
    lda (ptr4),y
    cmp #ARX_PATROL
    beq patrol_update
    cmp #ARX_SHOOTER
    beq shooter_update
.ifdef FIREBALL
    cmp #ARX_FIREBALL
    bne :+
.ifdef PLATFORM
    lda #11                     ; with platforms bank 4 is full: fireball_update is in code bank 11 (below), called as platform_update is
    sta tmp4
    lda #<fireball_update
    sta ptr4
    lda #>fireball_update
    sta ptr4+1
    jmp _call_bank
.else
    jmp fireball_update
.endif
:
.endif
.ifdef PLATFORM
    cmp #ARX_PLATFORM
    bne :+
    lda #11                     ; R65: platform_update (platform_a.s, code bank 11), X = i
    sta tmp4
    lda #<platform_update
    sta ptr4
    lda #>platform_update
    sta ptr4+1
    jmp _call_bank
:
.endif
    cmp #ARX_SINE_FLYER
    bne :+
    txa
    jmp _enemy_sine_h
:   rts
patrol_update:                  ; X = i (A is not read)
    txa
    pha                         ; i
    lda _enemy_xl,x
    pha
    lda _enemy_xyhi,x
    pha
    lda _enemy_xf,x
    pha
    txa
    jsr _enemy_walk             ; A = bit 0 a wall, bit 1 an edge
    tay
    pla
    sta tmp3                    ; xf
    pla
    sta tmp4                    ; xyhi
    pla
    sta ptr1                    ; xl
    pla
    tax                         ; i
    cpy #0
    beq @out
    tya
    and #2
.ifdef PATROL_TURN
    bne @edge
    jsr patrol_wall
    jmp @flip
@edge:
.else
    beq @flip
.endif
    lda ptr1                    ; an edge: the step is taken back
    sta _enemy_xl,x
    lda tmp4
    sta _enemy_xyhi,x
    lda tmp3
    sta _enemy_xf,x
@flip:
    lda _enemy_flags,x
    eor #EF_LEFT
    sta _enemy_flags,x
@out:
    rts
shooter_update:                 ; X = i
    PRPTR                       ; ptr3 = the param row (X kept)
    ldy #2
    lda (ptr3),y
    lsr                         ; C = the patrol flag
    bcc sh_np
    jsr patrol_update           ; clobbers every scratch byte; tmp2 = i again (enemy_walk's ROWPTR)
    ldx tmp2
    PRPTR
    txa
    ROWPTR                      ; X = tmp2 = i, ptr4 = the row
sh_np:
    lda _enemy_atimer,x
    beq :+
    dec _enemy_atimer,x
:   jsr x0calc                  ; ptr2 = the first pixel of the hitbox (mirrored when facing left), X = i
    ldy #ER_W                   ; ptr2 = the center x of the Enemy hitbox
    lda (ptr4),y
    lsr
    clc
    adc ptr2
    sta ptr2
    bcc :+
    inc ptr2+1
:   lda _ph_hbw                 ; tmp4:tmp3 = the center x of the Player_Hitbox: ph_x + hbx + (hbw >> 1)
    lsr
    clc
    adc _ph_hbx
    sta tmp3
    lda #0
    adc _ph_x+2
    sta tmp4
    clc
    lda tmp3
    adc _ph_x+1
    sta tmp3
    bcc :+
    inc tmp4
:   sec                         ; d = the Player's center minus the Enemy's, tmp4:tmp3
    lda tmp3
    sbc ptr2
    sta tmp3
    lda tmp4
    sbc ptr2+1
    sta tmp4
    asl                         ; C = d is negative
    lda #0
    rol
    sta regsave                 ; left
    ldy #2
    lda (ptr3),y
    and #1
    bne :+                      ; a patrolling Shooter keeps its walking direction
    lda _enemy_flags,x
    and #<~EF_LEFT
    ora regsave
    sta _enemy_flags,x
:   lda _enemy_atimer,x
    ora _enemy_grace,x          ; no shot while the fire interval or the Spawn_Grace (R29.32) has frames left: the first shot is at the later of the two
    beq :+
    rts
:   lda regsave
    beq :+
    sec                         ; |d|
    lda #0
    sbc tmp3
    sta tmp3
    lda #0
    sbc tmp4
    sta tmp4
:   ldy #0                      ; range * 16 (ptr1)
    lda (ptr3),y
    asl
    asl
    asl
    asl
    sta ptr1
    lda (ptr3),y
    lsr
    lsr
    lsr
    lsr
    sta ptr1+1
    LT16 ptr1, ptr1+1, tmp3, tmp4
    bpl :+
    rts                         ; the Player is farther than the range
:    jsr ky0                     ; sreg = y0 of the Enemy hitbox
    clc                         ; tmp4:tmp3 = py = ph_y + hby
    lda _ph_y+1
    adc _ph_hby
    sta tmp3
    lda _ph_y+2
    adc #0
    sta tmp4
    clc                         ; y0 < py + hbh
    lda tmp3
    adc _ph_hbh
    sta ptr1
    lda tmp4
    adc #0
    sta ptr1+1
    LT16 sreg, sreg+1, ptr1, ptr1+1
    bmi :+
    rts
:    ldy #ER_H                   ; py < y0 + h
    clc
    lda sreg
    adc (ptr4),y
    sta ptr1
    lda sreg+1
    adc #0
    sta ptr1+1
    LT16 tmp3, tmp4, ptr1, ptr1+1
    bmi :+
    rts
:   ldx tmp2                    ; fire toward the Player's side for this call only
    txa
    pha                         ; i
    lda _enemy_flags,x
    pha                         ; f
    and #<~EF_LEFT
    ora regsave
    sta _enemy_flags,x
    txa
    jsr pusha
    lda #0
    jsr _eproj_spawn            ; A = 1 when a shot was made (C code: every scratch byte is gone)
    tay
    pla
    sta ptr1                    ; f
    pla
    tax                         ; i
    lda ptr1
    sta _enemy_flags,x
    cpy #0
    beq sh_ret
    PRPTR
    ldy #1
    lda (ptr3),y
    sta _enemy_atimer,x         ; the fire interval
sh_ret:
    rts
; ---- unsigned char __fastcall__ eproj_spawn(unsigned char i, unsigned char aim) (task 10.8 part 3b; the C function of enemy.c in assembler, same results; the text is the comment of enemy.c).
;   The center of the Enemy hitbox (x0calc and ky0 give its first pixel on each axis, signed 16 bit; below 0 it is 0), shifted to 12.4 fixed point (the low 16 bits, as the C int shift),
;   the first free Enemy slot of proj_kind (4 to 7), the velocity of the projectile_table entry (e[11 + aim * 2], e[12 + aim * 2]; vx negated when the Enemy faces left; an arc entry, e[0] = 1, subtracts
;   the lift e[5] from vy, at least -128). Scratch: ptr1 to ptr4, tmp1 to tmp4, sreg and regsave (regsave = the slot, regsave+1 = vy), as the C function left them free.
PROJ_ENEMY_FIRST = 4
PROJ_SLOT_END    = 8
_eproj_spawn:
    sta tmp3                    ; aim
    jsr popa                    ; A = i
    ROWPTR                      ; X = tmp2 = i, ptr4 = the row
    PRPTR                       ; ptr3 = the param row
    ldy #3
    lda (ptr3),y                ; the Enemy_Weapon's projectile index, $FF none
    cmp #$FF
    beq es_none
    sta tmp4
    lda tmp3
    cmp #2
    bcs es_none                 ; aim above 1 (task 13A.2: the table has 2 aims: forward, up)
    ldx #PROJ_ENEMY_FIRST
:   lda _proj_kind,x
    beq es_slot
    inx
    cpx #PROJ_SLOT_END
    bcc :-
es_none:
    ldx #0
    txa
    rts
es_slot:
    stx regsave                 ; the slot
.ifndef ARENA
    jsr _eproj_budget_ok        ; R27.2 (task 13.3 part E1): Y = 0 when the Sprites of the live Enemy projectiles plus the new one's are above the Enemy projectiles' Sprite_Budget (proj.s, the $E000 bank;
    tya                         ; it keeps tmp2 to tmp4, regsave and ptr4)
    beq es_none                 ; no shot (tried again next frame)
.else
    jsr ep_check                ; R27.2 (task 13.3 part F1): the same rule in the arena, with the Sprite count of the last kind looked up kept (ep_check, below)
    bcs es_none                 ; no shot (tried again next frame)
.endif
.ifdef GAME_SOUNDS
    SOUND_EVENT AEV_ENEMY_FIRE  ; 2026-12 (R46.13): a shot is made (the Sprite budget passed): the event enemy_fire (keeps A, X, Y; no zero page)
.endif
    jsr x0calc                  ; ptr2 = the first pixel x of the hitbox
    jsr ky0                     ; sreg = the first pixel y
    ldy #ER_W
    lda (ptr4),y
    lsr
    clc
    adc ptr2
    sta ptr2
    bcc :+
    inc ptr2+1
:   ldy #ER_H
    lda (ptr4),y
    lsr
    clc
    adc sreg
    sta sreg
    bcc :+
    inc sreg+1
:   lda ptr2+1
    bpl :+
    lda #0                      ; x < 0: 0
    sta ptr2
    sta ptr2+1
:   lda sreg+1
    bpl :+
    lda #0                      ; y < 0: 0
    sta sreg
    sta sreg+1
:   ldx #4                      ; x <<= 4, y <<= 4
:   asl ptr2
    rol ptr2+1
    asl sreg
    rol sreg+1
    dex
    bne :-
    lda #0                      ; ptr3 = &projectile_table[1 + idx * 2] (16 bit)
    sta ptr3+1
    lda tmp4
    asl
    rol ptr3+1
    clc
    adc #<(_projectile_table+1)
    sta ptr3
    lda ptr3+1
    adc #>(_projectile_table+1)
    sta ptr3+1
    ldy #0
    lda (ptr3),y                ; the entry's offset
    clc
    adc #<_projectile_table
    tax
    iny
    lda (ptr3),y
    adc #>_projectile_table
    sta ptr3+1
    stx ptr3                    ; ptr3 = the entry e
    lda tmp3                    ; Y = 11 + aim * 2
    asl
    clc
    adc #11
    tay
    lda (ptr3),y
    sta tmp3                    ; vx
    iny
    lda (ptr3),y
    sta regsave+1               ; vy
    ldx tmp2
    lda _enemy_flags,x
    lsr
    bcc :+
    sec                         ; facing left: vx = -vx
    lda #0
    sbc tmp3
    sta tmp3
:   ldy #0
    lda (ptr3),y
    cmp #1
    bne es_store                ; not an arc
    ldy #5                      ; vy = vy - lift, at least -128: v = vy - lift as 16 bit (the high byte is the sign of vy minus the borrow)
    lda regsave+1
    sec
    sbc (ptr3),y
    sta tmp1                    ; the low byte
    lda regsave+1
    bmi :+                      ; (lda and the branches keep the carry of the subtraction)
    lda #0
    beq :++
:   lda #$FF
:   sbc #0
    beq es_use                  ; v is 0 to 127
    cmp #$FF
    bne es_min                  ; v is below -256
    lda tmp1
    bmi es_use                  ; v is -128 to -1
es_min:
    lda #$80
    sta tmp1
es_use:
    lda tmp1
    sta regsave+1
es_store:
    ldx regsave
    lda tmp4
    clc
    adc #1
    sta _proj_kind,x
    lda #0
    sta _proj_age,x
    lda ptr2
    sta _proj_xlo,x
    lda ptr2+1
    sta _proj_xhi,x
    lda sreg
    sta _proj_ylo,x
    lda sreg+1
    sta _proj_yhi,x
    lda tmp3
    sta _proj_vx,x
    lda regsave+1
    sta _proj_vy,x
    ldx #0
    lda #1
    rts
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
.ifdef PLATFORM
    lda #11                     ; with platforms eproj_update is in code bank 11 (eproj.s), called as platform_update is
    sta tmp4
    lda #<_eproj_update
    sta ptr4
    lda #>_eproj_update
    sta ptr4+1
    jmp _call_bank
.else
    jmp _eproj_update           ; task 10.3 part E: the Enemy projectiles, once a frame (eproj.s, the same bank)
.endif
:   txa
    pha
.ifdef FREEZE
    lda _enemy_flags,x          ; task 29.2 part B (R60.3, R60.5): a frozen active, stunned or knocked_back Enemy has no update, no physics and no contact: only its time counts down; at 0 the flag
    bpl @nofz                   ; goes and the Enemy runs on as before (its Lifecycle_State, Behavior_State, velocity and Archetype_State were not touched). Frozen for the N frames after the hit.
    lda _enemy_state,x
    and #$E0
    cmp #LC_ACTIVE_B
    bcc @nofz
    cmp #LC_DYING_B
    bcs @nofz
    lda _enemy_frz_lo,x
    ora _enemy_frz_hi,x
    beq @thaw
    lda _enemy_frz_lo,x
    bne :+
    dec _enemy_frz_hi,x
:   dec _enemy_frz_lo,x
    jmp ef_next
@thaw:
    lda _enemy_flags,x
    and #<~EF_FROZEN
    sta _enemy_flags,x
.ifdef GAME_SOUNDS
    SOUND_EVENT AEV_THAW                ; task 29.2 sounds (R46.13): a frozen Enemy thaws
.endif
@nofz:
.endif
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
    jsr grace_tick              ; an Enemy placed in the Room load (entry wave) is on screen: its grace counts from this first gameplay frame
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
    tax
    jsr grace_tick              ; after the Archetype update: the frame on which the counter is G still sees it above 0, so G frames are blocked (R29.32)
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
    jsr grace_tick              ; keeps X
    txa
    ROWPTR
    jsr knock
    jsr x0calc
    jsr phys
.ifdef DRIFT
    jsr enemy_drift             ; task 13B.6: a stunned or knocked back Enemy that stands on a drifting Metatile is carried too
.endif
    ldx tmp2
    lda _enemy_hit,x
    beq :+
    dec _enemy_hit,x
    bne :++
.ifdef STUN
:   lda #0
    sta _enemy_timer,x          ; spell 4: the spell-stun mark goes with the reaction (a later Hit_Reaction of a hit has its Knockback again)
    lda #LC_ACTIVE              ; R31.9: the Hit_Reaction is over
.else
:   lda #LC_ACTIVE              ; R31.9: the Hit_Reaction is over
.endif
    pha
    txa
    jsr pusha
    pla
    jsr _enemy_set_state
:   lda _ph_inv
.ifdef STUN
    beq ef_contact              ; ef_next is out of a branch's reach with the spell-stun lines
    jmp ef_next
.else
    bne ef_next
    beq ef_contact
.endif
; ---- grace_tick (R29.32; X = i, kept; clobbers A, Y, tmp1, tmp2): while enemy_grace[i] is above 0 and the Enemy's origin has been inside the Camera_View (EF_GRACE latches the first such frame), the
; counter goes down by 1. enemy_frame runs only on gameplay frames, so no Room_Transition frame counts. The view is the one of spawn.s: along the scroll axis cam_x .. cam_x + 255 (rl_type 1) or
; vcam_y .. vcam_y + 191 (rl_type 2); a Non_Scrolling Room: x 0 to 255, y 0 to 191.
grace_tick:
    lda _enemy_grace,x
    beq @r
    lda _enemy_flags,x
    and #EF_GRACE
    bne @dec
    lda _rl_type
    cmp #1
    beq @h
    cmp #2
    beq @v
    lda _enemy_xyhi,x           ; Non_Scrolling: the 12 bit x and y below 256 and 192
    and #$0F
    bne @r
    lda _enemy_xyhi,x
    and #$F0
    bne @r
    lda _enemy_yl,x
    cmp #192
    bcs @r
    bcc @on
@h: lda _enemy_xyhi,x
    and #$0F
    sta tmp2
    lda _enemy_xl,x
    sec
    sbc _cam_x
    lda tmp2
    sbc _cam_x+1
    bne @r                      ; x - cam_x is not 0 to 255
    beq @on
@v: lda _enemy_xyhi,x
    lsr a
    lsr a
    lsr a
    lsr a
    sta tmp2
    lda _enemy_yl,x
    sec
    sbc _vcam_y
    sta tmp1
    lda tmp2
    sbc _vcam_y+1
    bne @r
    lda tmp1
    cmp #192
    bcs @r
@on:
    lda _enemy_flags,x
    ora #EF_GRACE
    sta _enemy_flags,x
@dec:
    dec _enemy_grace,x
@r: rts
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
    lda sreg+1                  ; the table of row pointers: y is below 192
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
; SOLIDY kinds: C clear (bcc taken) when the Collision_Type of the Metatile at column Y of the row ptr3 is 1 to kinds: kinds COL_SOLID (1) finds solid only, COL_PLATFORM (2) solid
; or platform (engine fix list item 3). Clobbers A, X.
.macro SOLIDY kinds
    lda (ptr3),y
    tax
    lda _mt_props,x
    and #COL_TYPE_MASK
    sec
    sbc #1                      ; empty (0) becomes 255: never
    cmp kinds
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
; ---- srow: A = 1 (Z clear) when a cell of the row at y = sreg, columns from xcells (ptr1, regsave+2), holds a solid Metatile (X = COL_SOLID) or a solid or platform one
; (X = COL_PLATFORM), else A = 0 (Z set). A column outside the Room (a negative one, or one past the last column col_wlim) is not solid, as in col_find. Keeps ptr1, regsave+2;
; regsave+0 holds the kinds.
srow:
    stx regsave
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
:   SOLIDY regsave
    bcc sr_hit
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
; ---- scol: the same for the column of the pixel x = ptr2, rows from cells (regsave+0..1 = the first row pixel, regsave+2), X the kinds as for srow. Clobbers sreg, regsave, tmp1.
.ifdef GAME                     ; the game ROM only (2026-12): every other ROM keeps its bytes
scolh:
    ldx #0                      ; kinds 0: a hazard Metatile (Collision_Type 3), the cell a walking Enemy turns around in front of (enemy_walk)
    beq scolk
.endif
scolp:
    ldx #COL_PLATFORM           ; solid or platform: the support under a walking Enemy's leading foot
    bne scolk
scol:
    ldx #COL_SOLID
scolk:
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
    stx tmp1                    ; the kinds
    lda regsave
    sta sreg
    lda regsave+1
    sta sreg+1
sc_loop:
    ROWSETUP
    bcs sc_next
.ifdef GAME
    lda (ptr3),y                ; SOLIDY tmp1, with kinds 0 meaning a hazard (the game ROM, 2026-12)
    tax
    lda _mt_props,x
    and #COL_TYPE_MASK
    ldx tmp1
    bne :+
    cmp #3
    beq sc_hit
    bne sc_next
:   sec
    sbc #1
    cmp tmp1
    bcc sc_hit
.else
    SOLIDY tmp1
    bcc sc_hit
.endif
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
    ldx #COL_SOLID
    jsr srow
    bne @land
    ldx tmp2                    ; a platform (engine fix list item 3) stops the box only when its last pixel crossed the platform's top in this move: dy = py - y > (sreg & 15).
    sec                         ; dy is 0 to 127 (falling, |vy| < 128 pixels), so the low bytes give it exactly
    lda tmp3
    sbc _enemy_yl,x
    sta regsave
    lda sreg
    and #$0F
    cmp regsave
    bcs @nocross
    ldx #COL_PLATFORM
    jsr srow
    bne @land
@nocross:
    lda sreg                    ; the row under the box: another Metatile row only when the last pixel is the bottom one of its row
    and #$0F
    cmp #$0F
    bne @free
    inc sreg
    bne :+
    inc sreg+1
:   ldx #COL_PLATFORM           ; resting on a solid Metatile or on a platform
    jsr srow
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
    ldx #COL_SOLID              ; moving up: platforms are passed (one-way)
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
.ifdef STUN
    lda _enemy_timer,x          ; spell 4 (R64.3): a stun of a stun Weapon (combat.s stun_try marks enemy_timer $FF) holds the Enemy in place: no Knockback motion, whatever its Hit_Reaction
    cmp #$FF
    bne :+
    rts
:
.endif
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
.ifdef DRIFT
    cpy #DRIFT_SPEED            ; task 13B.6: enemy_drift gives the speed in ptr2 (8.8, positive) instead of a row offset
    bne @rrow
    clc
    lda _enemy_xf,x
    adc ptr2
    sta _enemy_xf,x
    lda tmp3
    adc ptr2+1
    sta tmp3
    bcc @rdone
    inc tmp4
@rdone:
    jmp @clamp
@rrow:
.endif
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
.ifdef DRIFT
    cpy #DRIFT_SPEED
    bne @lrow
    sec
    lda _enemy_xf,x
    sbc ptr2
    sta _enemy_xf,x
    lda tmp3
    sbc ptr2+1
    sta tmp3
    bcs @ldone
    dec tmp4
@ldone:
    jmp @clamp
@lrow:
.endif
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
kstore:                         ; also enemy_sine_h: x = tmp4:tmp3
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
.ifdef DRIFT
; ---- enemy_drift (task 13B.6; R54.2, R54.3): an Enemy with gravity (a grounded one; a flying Enemy has none and is never carried) whose box stands on a Metatile with a drift (the Metatile under
;   the middle column of the box, in the pixel row under the box) moves by the drift speed in the drift direction: the step of mvx (the same clamp to the world and the same stop at a solid
;   Metatile as its own walk), with the speed given in ptr2 and ptr3 = DRIFT_SPEED (mvx has that branch under -D DRIFT only). The result of the step is not used
;   (a drift that meets a wall does not turn a Patrol around). In: tmp2 = i, ptr4 = the row. Keeps tmp2 and ptr4; leaves ptr2 stale (the callers that need x0 call x0calc).
enemy_drift:
    ldy #ER_GRAVITY
    lda (ptr4),y
    iny
    ora (ptr4),y
    bne ed_go                   ; no gravity: not grounded
ed_out:
    ldx tmp2
    rts
ed_go:
    jsr x0calc                  ; ptr2 = x0
    ldy #ER_W
    lda (ptr4),y
    lsr
    clc
    adc ptr2                    ; ptr2 = the middle column of the box
    sta ptr2
    bcc :+
    inc ptr2+1
:   jsr ky0                     ; sreg = y + oy
    ldy #ER_H
    lda (ptr4),y
    clc
    adc sreg                    ; sreg = the pixel row under the box
    sta sreg
    bcc :+
    inc sreg+1
:   ROWSETUP
    bcc :+
    jmp ed_out
:   lda ptr2+1                  ; the column: x >> 4, inside when 0 to col_wlim (as scol)
    cmp #$10
    bcc :+
    jmp ed_out
:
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
    bcc :+
    jmp ed_out
:   tay
    lda (ptr3),y
    tax
    lda _drift_lo,x
    sta tmp3
    lda _drift_hi,x
    sta tmp4
    ora tmp3
    bne :+
    jmp ed_out                  ; no drift here
:
    lda #1                      ; ptr1 = the direction for mvx: 1 right, 0 left
    sta ptr1
    lda tmp4
    bpl :+
    lda #0
    sta ptr1
    sec                         ; the magnitude
    sbc tmp3
    sta tmp3
    lda #0
    sbc tmp4
    sta tmp4
:   lda tmp3                    ; ptr2 = the speed (8.8, positive); ptr3 = DRIFT_SPEED: mvx takes the speed from ptr2 instead of the row
    sta ptr2
    lda tmp4
    sta ptr2+1
    lda #DRIFT_SPEED
    sta ptr3
    lda #0
    sta ptr1+1
    ldx tmp2
    jsr mvx
    ldx tmp2
    rts
.endif
.ifdef PATROL_TURN
; A wall (-D PATROL_TURN, the game ROM of a project with an asymmetric Patrol hitbox, 2026-12, task 31.7): mvx stopped the box flush with the wall in the old facing. The hitbox is mirrored with the facing (x0 = x + ox facing right, x - ox - w facing left), so a box
; that is not symmetric about x (2 * ox + w not 0, the gnome: 2) would overhang the wall by d = 2 * ox + w pixels after the turn: the next step found the wall again (a flip every frame) and the vertical
; physics stood the Enemy on top of the wall Tile, 16 pixels higher each time. So x moves by d (facing right before: x + d, facing left before: x - d) and the new box is flush with the same wall.
patrol_wall:                    ; X = i, ptr4 = the row; clobbers A, Y, tmp1, tmp3
    ldy #ER_OX
    lda (ptr4),y
    asl
    ldy #ER_W
    clc
    adc (ptr4),y                ; d, signed
    beq @done                   ; a symmetric box: nothing to do
    sta tmp1
    lda _enemy_flags,x
    and #EF_LEFT
    beq :+
    lda #0                      ; facing left before the turn: x - d
    sec
    sbc tmp1
    sta tmp1
:   ldy #0
    lda tmp1
    bpl :+
    dey
:   sty tmp3                    ; the sign of the delta
    clc
    lda _enemy_xl,x
    adc tmp1
    sta _enemy_xl,x
    lda _enemy_xyhi,x
    and #$0F
    adc tmp3
    bmi @wneg
    sta tmp3
    lda _enemy_xyhi,x
    and #$F0
    ora tmp3
    sta _enemy_xyhi,x
    jmp @done
@wneg:                          ; below x 0: 0
    lda #0
    sta _enemy_xl,x
    lda _enemy_xyhi,x
    and #$F0
    sta _enemy_xyhi,x
    jmp @done
@done:
    rts
.endif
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
    jsr scolp                   ; a solid or platform Metatile supports the leading foot (engine fix list item 3)
.ifdef GAME
    beq @edge
    lda regsave                 ; supported: a hazard Metatile in the bottom row of the box at the leading column is treated like an edge (the game ROM, 2026-12: an Enemy turns around in front of spikes)
    bne :+
    dec regsave+1
:   dec regsave
    jsr scolh
    beq @out
.else
    bne @out                    ; supported
.endif
@edge:
    lda ptr1+1
    ora #2
    sta ptr1+1
@out:
    lda ptr1+1
    ldx #0
    rts
; ---- enemy_sine_h (engine fix list item 2; R25.11): the whole Sine_Flyer update. One step of enemy_walk at the row's speed in the facing direction (never toward the Player); a stop by a solid
;   Metatile (Solid_Collision_Flag) or by x 0 or 4095 turns it around. Else, when the hitbox reached an end of the Room, it turns around and its box (mirrored for the new facing) is put flush
;   with that end (x0 = 0, or x0 + w = (col_wlim + 1) * 16, the width the collision code uses), x kept in 0 to 4095, xf = 0. Then enemy_sine_v (the vertical offset from the spawn y only). A Sine_Flyer is flying: gravity 0, so enemy_walk does no
;   edge test and leaves tmp4:tmp3 = the new x. Scratch: regsave = the low byte of the last Room pixel.
_enemy_sine_h:
    pha
    jsr _enemy_walk             ; A = the result (ptr4 = the row, tmp2 = i)
    ora #0
    beq :+
    jsr @flip
    jmp @wave
:
    jsr kx0                     ; ptr2 = x0
    ldx tmp2
    lda _enemy_flags,x
    lsr
    bcc @right
    lda ptr2+1                  ; facing left: x0 <= 0 is the left end
    bmi @lend
    ora ptr2
    bne @wave
@lend:
    lda #0
    sta ptr2
    sta ptr2+1
    beq @fix
@right:
    lda ptr2+1
    bmi @wave
    jsr xedge                   ; ptr2 = the last pixel of the box
    lda _col_wlim
    lsr
    lsr
    lsr
    lsr
    sta tmp1                    ; tmp1:regsave = the last pixel of the Room, col_wlim * 16 + 15
    lda _col_wlim
    asl
    asl
    asl
    asl
    ora #$0F
    sta regsave
    lda ptr2
    cmp regsave
    lda ptr2+1
    sbc tmp1
    bcc @wave                   ; inside the Room
    ldy #ER_W                   ; x0 = the last pixel + 1 - w
    sec
    lda regsave
    sbc (ptr4),y
    sta ptr2
    lda tmp1
    sbc #0
    sta ptr2+1
    inc ptr2
    bne @fix
    inc ptr2+1
@fix:
    jsr @flip                   ; turn first, so the box of the new facing (mirrored) is the one flush with the end
    jsr unkx                    ; tmp4:tmp3 = x from x0
    lda tmp4                    ; x is 0 to 4095 (a positive ox can put x below 0 at the left end)
    bpl :+
    lda #0
    sta tmp3
    sta tmp4
:   cmp #$10
    bcc :+
    lda #$FF
    sta tmp3
    lda #$0F
    sta tmp4
:   jsr kstore
    ldx tmp2
    lda #0
    sta _enemy_xf,x
    beq @wave
@flip:
    ldx tmp2
    lda _enemy_flags,x
    eor #EF_LEFT
    sta _enemy_flags,x
    rts
@wave:
    pla
    jmp _enemy_sine_v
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
.ifdef ARENA
; ---- ep_check (task 13.3 part F1, R27.2, the arena): tmp4 = the projectile index of the new Enemy shot. C clear when its Sprite count plus those of the live Enemy projectiles (slots 4 to 7) is at
; most SPRITE_BUDGET_ENEMY_PROJECTILES, else C set. The Sprite count of a kind is byte 0 of the sprite_table entry of its projectile (projectile_box_table byte 10, as eproj_budget_ok of proj.s reads it);
; ep_ck and ep_cc keep the last kind looked up and its count, so a shot costs a compare and an add per live slot while the kinds repeat (every arena Shooter fires `bullet`; the table is constant), and
; R7 is mapped to the sprite_table (and back) only for another kind. Keeps tmp2 to tmp4, regsave, ptr2 and ptr4 (eproj_spawn's); clobbers A, X, Y, ptr1, ptr3, sreg.
.segment "BSS"
ep_ck:  .res 1                  ; the kind (1 and up; 0 none yet)
ep_cc:  .res 1                  ; its Sprite count
.segment "BANK4"
ep_check:
    ldx tmp4
    inx
    txa                         ; the new shot's kind
    jsr ep_cnt
    sta sreg
    ldx #PROJ_ENEMY_FIRST
@live:
    lda _proj_kind,x
    beq @next
    jsr ep_cnt
    clc
    adc sreg
    bcs @over
    sta sreg
@next:
    inx
    cpx #PROJ_SLOT_END
    bcc @live
    lda sreg
    cmp #SPRITE_BUDGET_ENEMY_PROJECTILES+1      ; C set: above the budget
    rts
@over:
    sec
    rts
; A = a kind: A = its Sprite count. Keeps X.
ep_cnt:
    cmp ep_ck
    bne @miss
    lda ep_cc
    rts
@miss:
    sta ep_ck
    stx sreg+1
    lda _bank_r7
    pha
    lda #_sprite_table_bank
    jsr mmc3_set_r7
    lda ep_ck                   ; the row of the kind in projectile_box_table: + 1 + (kind - 1) * 16
    sec
    sbc #1
    sta ptr3
    lsr a
    lsr a
    lsr a
    lsr a
    clc
    adc #>(_projectile_box_table + 1)
    sta ptr1+1
    lda ptr3
    asl a
    asl a
    asl a
    asl a
    clc
    adc #<(_projectile_box_table + 1)
    sta ptr1
    bcc :+
    inc ptr1+1
:   ldy #10                     ; the Sprite_Definition index (proj.s R_SPRITE)
    lda (ptr1),y
    asl a
    tay
    lda #0
    rol a
    sta ptr1+1
    tya
    clc
    adc #<(_sprite_table + 1)
    sta ptr1
    lda ptr1+1
    adc #>(_sprite_table + 1)
    sta ptr1+1
    ldy #0
    lda (ptr1),y
    clc
    adc #<_sprite_table
    sta ptr3
    iny
    lda (ptr1),y
    adc #>_sprite_table
    sta ptr3+1
    ldy #0
    lda (ptr3),y                ; byte 0: the Sprite count
    sta ep_cc
    pla
    jsr mmc3_set_r7
    ldx sreg+1
    lda ep_cc
    rts
.endif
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
; ---- enemy_spawn (task 10.8; it was a C function with arch_init in enemy.c that cost about 1,650 cycles of its own plus the cc65 helpers). unsigned char __fastcall__ enemy_spawn(unsigned char def,
; unsigned int x, unsigned int y): y in A:X, x and def on the software stack (x at (sp)+0..1, def at (sp)+2; the callee drops the 3 bytes). Returns the entry (X = 0) or ENEMY_NONE (0xFF) when
; def is not below the row count or no entry has the Lifecycle_State despawned (state bits 7..5 = 0). The first free entry is used. Fields as the C text wrote them (R27.4): the shared bytes 0, the
; 8 Archetype_State bytes 0, state spawning (1 << 5), timer 1, the row's Health, x low, y low and (x high & 15) | (y high << 4) as the pool stores them; then the Archetype's init by the row's ER_ARCH
; (1 Patrol, 2 Shooter, 3 Sine_Flyer; any other: Archetype_State byte 1 = ARCH_NONE_MARK):
;   Patrol: EF_LEFT. Shooter: enemy_atimer = min(255, fire interval + 7 * i) (the interval is byte 1 of the Enemy's 8 byte row of enemy_param_table), EF_LEFT when its flag byte 2 has bit 0 (patrol).
;   Sine_Flyer: Archetype_State 0 = y low, 1 = y high & 15, EF_LEFT when the Player's x (ph_x+1..2) is below the Enemy's 12 bit x.
; No Enemy_Random use (the C text had none). Scratch: tmp1 = y low, tmp2 = y high, tmp3 = def, tmp4 = x high & 15, ptr4 = the row; X = the entry; Y = the offset into a table.
.export _enemy_spawn
.import _enemy_table, _enemy_health, _enemy_place, _enemy_aphase
.importzp sp
ARCH_PATROL    = 1
ARCH_SHOOTER   = 2
ARCH_SINE      = 3
ARCH_FIREBALL  = 9
ARCH_NONE_MARK = $5A
_enemy_spawn:
    sta tmp1                    ; y low
    stx tmp2                    ; y high
    ldy #2
    lda (sp),y                  ; def
    cmp _enemy_table            ; the row count
    bcs @none
    sta tmp3
    ldx #0
@find:
    lda _enemy_state,x
    and #$E0
    beq @free
    inx
    cpx _enemy_count
    bne @find
@none:
    ldx #$FF                    ; the C text returned (unsigned char) 0xFF
    stx tmp1
    jsr @drop
    lda tmp1
    ldx #0
    rts
@free:
    ldy #0
    lda (sp),y
    sta _enemy_xl,x
    iny
    lda (sp),y
    and #$0F
    sta tmp4                    ; x high & 15
    lda tmp2
    asl a
    asl a
    asl a
    asl a                       ; (y >> 8) << 4: the bits 12 to 15 of y are dropped
    ora tmp4
    sta _enemy_xyhi,x
    lda tmp1
    sta _enemy_yl,x
    lda tmp3
    sta _enemy_def,x
    tay
    lda _enemy_grace_table,y    ; the Spawn_Grace of the Enemy definition (physics.yaml spawn_grace or the Enemy's own), in frames (R29.32)
    sta _enemy_grace,x
    lda _enemy_row_lo,y
    sta ptr4
    lda _enemy_row_hi,y
    sta ptr4+1
    ldy #0                      ; ER_HEALTH
    lda (ptr4),y
    sta _enemy_health,x
    lda #1
    sta _enemy_timer,x
    lda #$20                    ; LC_SPAWNING << LC_SHIFT
    sta _enemy_state,x
    lda #0
    sta _enemy_xf,x
    sta _enemy_yf,x
    sta _enemy_vyl,x
    sta _enemy_vyh,x
    sta _enemy_flags,x
    sta _enemy_place,x
    sta _enemy_hit,x
    sta _enemy_aphase,x
    sta _enemy_atimer,x
    txa
    asl a
    asl a
    asl a
    tay                         ; Y = i * 8, the Archetype_State
    lda #0
    sta _enemy_astate,y
    sta _enemy_astate+1,y
    sta _enemy_astate+2,y
    sta _enemy_astate+3,y
    sta _enemy_astate+4,y
    sta _enemy_astate+5,y
    sta _enemy_astate+6,y
    sta _enemy_astate+7,y
    ldy #ER_ARCH
    lda (ptr4),y
    cmp #ARCH_SHOOTER
    beq @shooter
    bcs @high                   ; 3 and above
    cmp #ARCH_PATROL
    beq @left
@none_mark:
    txa
    asl a
    asl a
    asl a
    tay
    lda #ARCH_NONE_MARK
    sta _enemy_astate+1,y
    bne @done                   ; always (the mark is not 0)
@high:
.ifdef FIREBALL
    cmp #ARCH_FIREBALL
    beq @fireball
.endif
    cmp #ARCH_SINE
    bne @none_mark
    txa
    asl a
    asl a
    asl a
    tay
    lda tmp1
    sta _enemy_astate,y         ; the centre line: the spawn y
    lda tmp2
    and #$0F
    sta _enemy_astate+1,y
    lda _ph_x+1                 ; the Player's x below the Enemy's 12 bit x: it starts facing left
    cmp _enemy_xl,x
    lda _ph_x+2
    sbc tmp4
    bcs @done
@left:
    lda #EF_LEFT
    sta _enemy_flags,x
    bne @done                   ; always
@shooter:
    lda tmp3                    ; def < 32: def * 8 fits a byte
    asl a
    asl a
    asl a
    tay
    cpx #37                     ; 7 * 37 is above 255 (the timer is a byte)
    bcs @cap
    txa
    asl a
    sta tmp4
    asl a
    clc
    adc tmp4                    ; 6 i (at most 216)
    sta tmp4
    txa
    adc tmp4                    ; 7 i (at most 252; the carry is clear)
    clc
    adc _enemy_param_table+2,y  ; the fire interval
    bcc @t
@cap:
    lda #255
@t: sta _enemy_atimer,x
    lda _enemy_param_table+3,y  ; flags: bit 0 patrol
    and #1
    bne @left
@done:
    stx tmp1
    jsr @drop
    lda tmp1
    ldx #0
    rts
@drop:                          ; the 3 argument bytes off the software stack
    lda sp
    clc
    adc #3
    sta sp
    bcc @dr
    inc sp+1
@dr:
    rts
.ifdef FIREBALL
@fireball:                      ; task 29.2: the placement y and the wait of the Archetype_State, hidden; the phase 0 is waiting
    txa
    asl a
    asl a
    asl a
    sta tmp3                    ; the def is not needed any more: tmp3 = i * 8
    tay
    lda tmp1
    sta _enemy_astate,y
    lda tmp2
    and #$0F
    sta _enemy_astate+1,y
    PRPTR
    ldy #5
    lda (ptr3),y
    pha
    iny
    lda (ptr3),y
    ldy tmp3
    sta _enemy_astate+3,y
    pla
    sta _enemy_astate+2,y
    lda _enemy_flags,x
    ora #EF_HIDDEN
    sta _enemy_flags,x
    jmp @done
.endif
.ifdef FIREBALL
; ---- fireball_update (task 29.2; R61; design 5.26). X = tmp2 = i. Archetype_State (enemy_astate + i * 8): 0-1 the placement y (low, high & 15), 2-3 the frames of the wait left (u16), 4 the phase
;   (0 waiting, 1 flying; a later part adds 2 frozen here, with its timer in 5-6). The param row (enemy_param_table): 0-1 the initial upward velocity (8.8), 2 the gravity in 1/16 px/frame squared,
;   5-6 the wait in frames. The velocity is enemy_vyl/vyh (8.8, signed, negative up) and the position y the usual yl, yf and the high nibble of enemy_xyhi. Waiting: EF_HIDDEN is set; each frame the
;   counter goes down by 1 and at 0 the Fireball starts: it is shown, v = -velocity, and the first step below runs on that frame. Flying: v += gravity, then y += v (the model of
;   physics.hopper_apex); once v >= 0 and y reaches the placement y, y is put back on it, v = 0, the wait starts again and the Fireball is hidden. Clobbers A, Y, tmp1, ptr3.
.macro ASTY
    txa
    asl a
    asl a
    asl a
    tay
.endmacro
.export fireball_update           ; a symbol of the .lbl file: the build tests look for it (it exists only with -D FIREBALL)
.ifdef PLATFORM
.segment "BANK11"               ; with -D PLATFORM code bank 4 is over its limit: fireball_update runs in code bank 11 (enemy_arch_update calls it through _call_bank, as platform_update)
.endif
fireball_update:
    ASTY
    lda _enemy_astate+4,y
    bne fb_fly
    lda _enemy_astate+2,y       ; waiting: the counter down by 1 (it is never 0 here: a launch needs 1 -> 0)
    sec
    sbc #1
    sta _enemy_astate+2,y
    lda _enemy_astate+3,y
    sbc #0
    sta _enemy_astate+3,y
    ora _enemy_astate+2,y
    beq :+
    rts
:   lda _enemy_flags,x          ; launch
    and #<~EF_HIDDEN
    sta _enemy_flags,x
.ifdef GAME_SOUNDS
    SOUND_EVENT AEV_LAVA_FIREBALL       ; task 29.2 sounds (R46.13): the Fireball launches from its pit
.endif
    lda _enemy_state,x          ; 2026-12: Behavior_State 0 (idle) while it rises, 1 (walk) while it falls, so its Sprite_Definition shows the right way up (idle and walk Animations)
    and #$E0
    sta _enemy_state,x
    lda #1
    sta _enemy_astate+4,y
    PRPTR                       ; ptr3 = the param row (X kept, Y clobbered)
    ldy #0
    sec
    lda #0
    sbc (ptr3),y
    sta _enemy_vyl,x
    iny
    lda #0
    sbc (ptr3),y
    sta _enemy_vyh,x
fb_fly:
    PRPTR
    ldy #2
    lda (ptr3),y                ; the gravity g (1 to 16): g * 16 in 8.8 = high nibble to the high byte, low nibble << 4 to the low byte
    pha
    lsr a
    lsr a
    lsr a
    lsr a
    sta tmp1                    ; the high byte of g * 16
    pla
    asl a
    asl a
    asl a
    asl a                       ; the low byte
    clc
    adc _enemy_vyl,x
    sta _enemy_vyl,x
    lda _enemy_vyh,x
    adc tmp1
    sta _enemy_vyh,x
    lda _enemy_yf,x             ; y += v (24 bit: the high nibble of enemy_xyhi, yl, yf)
    clc
    adc _enemy_vyl,x
    sta _enemy_yf,x
    lda _enemy_yl,x
    adc _enemy_vyh,x
    sta _enemy_yl,x
    lda #0
    ldy _enemy_vyh,x
    bpl :+
    lda #$0F
:   adc #0
    asl a
    asl a
    asl a
    asl a
    clc
    adc _enemy_xyhi,x
    sta _enemy_xyhi,x
    lda _enemy_vyh,x
    bpl :+
    jmp fb_ret                  ; still rising (a jmp: fb_ret is out of a branch's reach)
:   lda _enemy_state,x          ; falling: Behavior_State 1 (the walk Animation: the frames that point down)
    and #$E0
    ora #1
    sta _enemy_state,x
    ASTY
    lda _enemy_xyhi,x
    lsr a
    lsr a
    lsr a
    lsr a
    sta tmp1                    ; y high
    lda _enemy_yl,x
    cmp _enemy_astate,y
    lda tmp1
    sbc _enemy_astate+1,y
    bcc fb_ret                  ; above the placement y
    lda _enemy_astate,y         ; landed: y = the placement y, hidden, waiting
    sta _enemy_yl,x
    lda _enemy_xyhi,x
    and #$0F
    sta tmp1
    lda _enemy_astate+1,y
    asl a
    asl a
    asl a
    asl a
    ora tmp1
    sta _enemy_xyhi,x
    lda #0
    sta _enemy_yf,x
    sta _enemy_vyl,x
    sta _enemy_vyh,x
    sta _enemy_astate+4,y
    lda _enemy_flags,x
    ora #EF_HIDDEN
    sta _enemy_flags,x
    PRPTR
    ldy #5
    lda (ptr3),y
    pha
    iny
    lda (ptr3),y
    sta tmp1
    ASTY
    lda tmp1
    sta _enemy_astate+3,y
    pla
    sta _enemy_astate+2,y
fb_ret:
    rts
.ifdef PLATFORM
.segment "BANK4"
.endif
.endif
