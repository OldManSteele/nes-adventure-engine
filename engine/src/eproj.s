; The Enemy projectiles (task 10.3 part E; R23.24, R23.25, R27.1, R27.2, R19.1; design 5.5, 5.16). Built only with -D COMBAT (the combat test ROM). Code bank 4 with enemy.c and enemy_a.s.
; The slots are 4 to 7 of the structure-of-arrays pool of proj.s (proj_kind ... proj_vy, 8 entries each: the 4 Enemy slots, task 10.8 decision 37, are inside the "Player projectiles 4 x 8 and Enemy
; projectiles" row of ram-budget.md; no RAM is added). Spawn is eproj_spawn in enemy.c (C, once a shot). Update is `eproj_update`: enemy_frame (enemy_a.s) calls it once, after
; the Enemy loop, with a plain jsr (no banked call: both are in bank 4). Draw is `proj_draw_enemy` in proj.s (bank 0, the 8 fixed OAM entries 16 to 23 of this test ROM).
;
; Update of each live slot 4 to 11, in this order (the order of proj_update, proj.s, for the same fields):
;   1. x += vx, y += vy (12.4 fixed point); a carry or a borrow out of 16 bits frees the slot. 2. An arc projectile adds its gravity to vy, at most 127. 3. age += 1.
;   4. The center outside the Room frees the slot (R23.5). 5. age >= lifetime frees the slot (R23.25: gone in the update in which the age reaches it, before any hit or wall).
;   6. The hitbox overlaps the Player_Hitbox by one pixel or more and the Player is not invincible (ph_inv = 0): eproj_hit (enemy.c, C) calls damage_player(Enemy_Weapon damage,
;      PH_DMG_HIT, the center x of the projectile) and the slot is freed (R19.1, R27.1). While the Player is invincible the projectile does not hit and is not destroyed: it flies on
;      (the requirements name no other case; the Enemy contact does the same).
;   7. Any Metatile with Collision_Type solid that the hitbox overlaps (one pixel is enough, R23.25) frees the slot. The test runs in the first update of a slot and in a frame in which
;      an edge of the hitbox entered another Metatile (as in proj.s).
; Motion: straight and arc. (The homing motion was removed; the motion id 2 is reserved.) A
; detonation (fuse, radius) is not used by Enemy projectiles: they are destroyed on a solid Metatile and at the lifetime.
; The hitbox is the 16 byte row of projectile_box_table (fixed bank; sprites.py), the same row that the Player projectiles use.
; Scratch: ptr1 to ptr4, tmp1 to tmp4, sreg, regsave (the cc65 runtime's) and the zero page pool pj_* of proj.s; no routine of proj.s or combat.s runs inside it. The C call of the hit
; leaves pj_* alone. regsave+0..1 = the first pixel x of the hitbox, regsave+2 = its extent, sreg:sreg+1 = the first pixel y, regsave+3 = its extent (y).
.export _eproj_update
.import _proj_kind, _proj_age, _proj_xlo, _proj_xhi, _proj_ylo, _proj_yhi, _proj_vx, _proj_vy, _projectile_box_table
.import _eproj_hit, col_find, _mt_props, _col_wlim, _col_ylim
.import _ph_x, _ph_y, _ph_hbx, _ph_hby, _ph_hbw, _ph_hbh, _ph_inv
.importzp pj_ptr, pj_i, pj_a, pj_b, pj_f, pj_g, pj_n
.importzp ptr1, ptr2, ptr3, ptr4, tmp1, tmp2, tmp3, tmp4, sreg, regsave
FIRST_SLOT   = 4
ALL_SLOTS    = 8
COL_SOLID    = 1
R_BX         = 0
R_BY         = 2
R_BXL        = 4
R_MOTION     = 8
R_LIFETIME   = 11
R_GRAVITY    = 12
MOTION_ARC   = 1
bx0 = regsave
bxs = regsave + 2
by0 = sreg
bys = regsave + 3
.macro LSR4
    lsr a
    lsr a
    lsr a
    lsr a
.endmacro
.macro ASL4
    asl a
    asl a
    asl a
    asl a
.endmacro
.macro PIXAXIS lo, hi, off, p0, psz                  ; X = slot, pj_ptr = its row: the hitbox on one axis in pixels (p0 16 bit, psz = last minus first), clamped at 0 as in proj.s
    lda lo,x
    LSR4
    sta tmp1
    lda hi,x
    ASL4
    ora tmp1
    sta tmp3                                        ; the center pixel
    lda hi,x
    LSR4
    sta tmp4
    ldy #off
    lda (pj_ptr),y
    sta tmp2                                        ; the pixels before the center
    iny
    lda (pj_ptr),y                                  ; the pixels after it
    sta tmp1
    clc
    adc tmp2
    sta psz
    lda tmp3
    sec
    sbc tmp2
    sta p0
    lda tmp4
    sbc #0
    sta p0+1
    bcs :+
    lda #0                                          ; the box starts before the Room
    sta p0
    sta p0+1
    lda tmp3
    clc
    adc tmp1
    sta psz
:
.endmacro
.macro OVERLAP phpos, phoff, phsz, b0, bs           ; jumps to @nohit unless the Player_Hitbox and the projectile hitbox share a pixel on this axis
    lda phpos
    clc
    adc phoff
    sta ptr1
    lda phpos+1
    adc #0
    sta ptr1+1                                      ; the first pixel of the Player_Hitbox
    lda ptr1
    clc
    adc phsz
    sta ptr2
    lda ptr1+1
    adc #0
    sta ptr2+1                                      ; one past its last pixel
    lda ptr2
    sec
    sbc b0
    sta tmp1
    lda ptr2+1
    sbc b0+1
    bpl :+
    jmp @nohit
:
    ora tmp1
    bne :+
    jmp @nohit
:   ;                                     ; the projectile starts at or after that pixel
    lda b0
    clc
    adc bs
    sta ptr2
    lda b0+1
    adc #0
    sta ptr2+1                                      ; the projectile's last pixel
    lda ptr2
    sec
    sbc ptr1
    lda ptr2+1
    sbc ptr1+1
    bpl :+
    jmp @nohit
:
.endmacro
.ifdef PLATFORM
.segment "BANK11"                                   ; with -D PLATFORM code bank 4 is full: eproj_update and eproj_hit (enemy.c) run in code bank 11; enemy_frame calls it through _call_bank
.else
.segment "BANK4"
.endif
; ---- void eproj_update(void): one frame of the Enemy projectiles (the order is at the top of the file). Clobbers everything.
_eproj_update:
    lda _proj_kind + 4                              ; no live slot (the usual frame): 4 reads and out
    ora _proj_kind + 5
    ora _proj_kind + 6
    ora _proj_kind + 7
    bne :+
    rts
:   lda #FIRST_SLOT
    sta pj_i
@slot:
    ldx pj_i
    lda _proj_kind,x
    bne @live
    jmp @next
@live:
    sec                                             ; pj_ptr = the 16 byte row of the projectile in projectile_box_table (1 + 16 x (kind - 1))
    sbc #1
    sta tmp1
    LSR4
    clc
    adc #>(_projectile_box_table + 1)
    sta pj_ptr+1
    lda tmp1
    ASL4
    clc
    adc #<(_projectile_box_table + 1)
    sta pj_ptr
    bcc :+
    inc pj_ptr+1
:   lda _proj_vx,x                                  ; x += vx (a signed byte added to a 16 bit value)
    bmi @xneg
    clc
    adc _proj_xlo,x
    sta _proj_xlo,x
    lda _proj_xhi,x
    adc #0
    sta _proj_xhi,x
    bcc @ymove
    jmp @free
@xneg:
    clc
    adc _proj_xlo,x
    sta _proj_xlo,x
    lda _proj_xhi,x
    adc #$FF
    sta _proj_xhi,x
    bcs @ymove
    jmp @free
@ymove:
    lda _proj_vy,x
    sta pj_f                                        ; the velocity of this move, for the Metatile test (gravity changes vy below)
    bmi @yneg
    clc
    adc _proj_ylo,x
    sta _proj_ylo,x
    lda _proj_yhi,x
    adc #0
    sta _proj_yhi,x
    bcc @gravity
    jmp @free
@yneg:
    clc
    adc _proj_ylo,x
    sta _proj_ylo,x
    lda _proj_yhi,x
    adc #$FF
    sta _proj_yhi,x
    bcs @gravity
    jmp @free
@gravity:
    ldy #R_MOTION
    lda (pj_ptr),y
.ifdef SPLASH
    and #$7F                                        ; task 30 part B2: bit 7 is hurts_player
.endif
    cmp #MOTION_ARC
    bne @age
    ldy #R_GRAVITY
    lda (pj_ptr),y
    clc
    adc _proj_vy,x
    bvc :+
    lda #127                                        ; the downward limit, 7.9375 px/frame
:   sta _proj_vy,x
@age:
    inc _proj_age,x
    lda _proj_xhi,x                                 ; the center outside the Room (R23.5): its Metatile column or row is past the last
    cmp _col_wlim
    beq :+
    bcc :+
    jmp @free
:   lda _col_ylim+1                                 ; the rows of the Room: col_ylim (pixels) / 16
    ASL4
    sta tmp1
    lda _col_ylim
    LSR4
    ora tmp1
    sta tmp1
    lda _proj_yhi,x
    cmp tmp1
    bcc :+
    jmp @free
:   ldy #R_LIFETIME                                 ; the lifetime (R23.25): gone in the update in which its age reaches it, before any hit or wall
    lda _proj_age,x
    cmp (pj_ptr),y
    bcc :+
    jmp @free
:   lda _ph_inv                                     ; the Player_Hitbox: no hit while the Player is invincible (the projectile flies on)
    beq :+
    jmp @nohit
:   PIXAXIS _proj_xlo, _proj_xhi, R_BX, bx0, bxs
    OVERLAP _ph_x+1, _ph_hbx, _ph_hbw, bx0, bxs
    ldx pj_i
    PIXAXIS _proj_ylo, _proj_yhi, R_BY, by0, bys
    OVERLAP _ph_y+1, _ph_hby, _ph_hbh, by0, bys
    lda pj_i                                        ; a hit: damage_player (C, wrapped call to bank 0) with the Enemy_Weapon's damage; the slot is freed
    jsr _eproj_hit
    jmp @free
@nohit:
    ldx pj_i
@wall:
    lda _proj_age,x
    cmp #1
    bne :+
    jmp @test                                       ; the first update tests everything
:   ldy #R_BXL
    lda _proj_vx,x
    beq @ycheck                                     ; no horizontal move: no horizontal edge changed Metatile
    bmi @xneg2
    sta tmp1                                        ; v > 0: an edge changed Metatile when its new low byte is below v
    lda _proj_xlo,x
    sec
    sbc (pj_ptr),y
    cmp tmp1
    bcc @test
    iny
    lda _proj_xlo,x
    clc
    adc (pj_ptr),y
    cmp tmp1
    bcc @test
    jmp @ycheck
@xneg2:
    sta tmp1                                        ; v < 0: when its new low byte is not below v (as a byte)
    lda _proj_xlo,x
    sec
    sbc (pj_ptr),y
    cmp tmp1
    bcs @test
    iny
    lda _proj_xlo,x
    clc
    adc (pj_ptr),y
    cmp tmp1
    bcs @test
@ycheck:
    ldy #R_BXL + 2
    lda pj_f
    bne :+
    jmp @next                                       ; no vertical move either
:   bmi @yneg2
    sta tmp1
    lda _proj_ylo,x
    sec
    sbc (pj_ptr),y
    cmp tmp1
    bcc @test
    iny
    lda _proj_ylo,x
    clc
    adc (pj_ptr),y
    cmp tmp1
    bcc @test
    jmp @next
@yneg2:
    sta tmp1
    lda _proj_ylo,x
    sec
    sbc (pj_ptr),y
    cmp tmp1
    bcs @test
    iny
    lda _proj_ylo,x
    clc
    adc (pj_ptr),y
    cmp tmp1
    bcs @test
    jmp @next
@test:
    ldx pj_i
    PIXAXIS _proj_xlo, _proj_xhi, R_BX, bx0, bxs
    ldx pj_i
    PIXAXIS _proj_ylo, _proj_yhi, R_BY, by0, bys
    lda bx0                                         ; the columns and rows of the hitbox: pixel / 16
    LSR4
    sta tmp1
    lda bx0+1
    ASL4
    ora tmp1
    sta pj_a
    ASL4                                            ; the pixel of the first column: pj_a x 16
    sta pj_f
    lda pj_a
    LSR4
    sta pj_f+1
    lda bx0
    clc
    adc bxs
    sta tmp1
    lda bx0+1
    adc #0
    ASL4
    sta tmp2
    lda tmp1
    LSR4
    ora tmp2
    sta pj_b
    lda by0
    LSR4
    sta tmp1
    lda by0+1
    ASL4
    ora tmp1
    sta tmp3                                        ; the first row (the row counter)
    ASL4
    sta pj_g
    lda tmp3
    LSR4
    sta pj_g+1
    lda by0
    clc
    adc bys
    sta tmp1
    lda by0+1
    adc #0
    ASL4
    sta tmp2
    lda tmp1
    LSR4
    ora tmp2
    sta ptr4                                        ; the last row
@row:
    lda pj_f
    sta ptr2
    lda pj_f+1
    sta ptr2+1
    lda pj_a
    sta tmp4                                        ; the column
@col:
    lda pj_g
    sta ptr1
    lda pj_g+1
    sta ptr1+1
    jsr col_find                                    ; keeps ptr2; outside the Room: C set
    bcs @nextcol
    tay
    lda _mt_props,y
    and #7
    cmp #COL_SOLID
    beq @free
@nextcol:
    lda tmp4
    cmp pj_b
    beq @rowdone
    inc tmp4
    lda ptr2
    clc
    adc #16
    sta ptr2
    bcc @col
    inc ptr2+1
    bne @col                                        ; always
@rowdone:
    lda tmp3
    cmp ptr4
    beq @next
    inc tmp3
    lda pj_g
    clc
    adc #16
    sta pj_g
    bcc @row
    inc pj_g+1
    bne @row                                        ; always
@free:
    ldx pj_i
    lda #0
    sta _proj_kind,x
@next:
    inc pj_i
    lda pj_i
    cmp #ALL_SLOTS
    bcs :+
    jmp @slot
:   rts
