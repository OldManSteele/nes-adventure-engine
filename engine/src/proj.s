; The Player projectiles (task 10.1 part C; R23.3, R23.5, R23.21, R23.23, R23.24, R23.25, R23.35, R7.3; design 5.5). Built only with -D COMBAT (the combat test ROM of task 10.1);
; no other ROM links it. The C interface is in proj.h. Guide: docs/engineering-notes/task-10/10.1-weapons.md, part C.
;
; The code is in code bank 0 (the $8000 window, DR5) with the Physics_Step and weapon.s, so it reaches ph_*, wpn_row and the other routines with a plain jsr; the Metatile lookup
; (col_find) and the tables are in the fixed bank.
;
; Pool. 8 slots in structure-of-arrays form (design 3.2): slots 0 to 3 are the Player projectiles, slots 4 to 7 the Enemy projectiles (task 10.8 decision 37: was 8 Enemy slots) (declared here, driven by task 10.3).
;   proj_kind    0 = free, else the index in projectile_table plus 1
;   proj_age     frames the projectile has lived (updates run since it was created)
;   proj_xlo/hi  the center of the projectile's hitbox, x in 12.4 fixed point: 1/16 pixel, 0 to 65,535 = Room pixels 0 to 4,095.9 (R15.2: 12 bit coordinates)
;   proj_ylo/hi  the same for y
;   proj_vx/vy   signed 4.4 velocity in 1/16 pixel a frame (the projectile_table's own unit, so no conversion)
;   proj_owner   (Player slots only) the Weapon id that fired it: the per-Weapon maximum (R23.3) counts it, and part D takes the damage and piercing level from it
; The center is the center of the hitbox (R23.25); the hitbox is the projectile Sprite_Definition's hitbox size (projectile_box_table, sprites.py), w x h, with its first pixel at
; center - (w >> 1) and its last pixel w - 1 further: for w = 4 the pixels center - 2 to center + 1. projectile_box_table keeps it as 8 bytes a projectile (sprites.py).
;
; Spawn (R23.2, R23.8, R23.35; task 10.1 decisions 8 and the start point of part D). The center starts at the edge of the Player_Hitbox that the aim points to. Forward: the front
; edge at mid-height: x = the Player position + hitbox offset, plus the width when the Player faces right (the boundary between the hitbox and the pixel in
; front of it), y = position + offset + height / 2. Up: the top edge at the horizontal center: x = position + offset + width / 2, y = position + offset. (Straight down does not
; exist, R23.8.) A shot pattern creates its projectiles one after another; each counts against the Weapon's maximum (R23.35), so a pattern that does not fit creates fewer; a shot
; with no free Player slot creates none. The table's velocities are for a right-facing shot; vx is negated when the Player faces left. An arc projectile subtracts its lift from
; vy (saturating at -128).
;
; Update (one call per frame, after the Physics_Step and after the shot of this frame was spawned; the frame of the spawn runs it too, so a new projectile has moved once by the end
; of its first frame; part E: combat_frame calls it). For each live Player slot, in this order:
;   1. x += vx, y += vy; leaving the 16 bit range (a carry or a borrow) frees the slot.
;   2. An arc projectile adds its gravity to vy, at most 127 (7.9375 px/frame, R23.24). 3. age += 1. 4. The center outside the Room frees the slot (its Metatile column or row is past the Room's last one, R23.5).
;   5. A detonating projectile whose age reached the fuse detonates (R23.6). 6. At the lifetime the slot is freed (R23.25): a projectile created with lifetime L has moved L times and is gone after the L-th update.
;   7. A target that the hitbox overlaps is hit (combat.s hit_slot): the Weapon's damage, or the detonation, and the slot is freed (R23.4, R23.6, R23.37). 8. Any Metatile with Collision_Type solid that the hitbox
;   overlaps (one pixel is enough, R23.25) frees the slot, or detonates it (R23.6). Step 8 runs in the first update of a slot and in a frame in which an edge of the hitbox entered another Metatile.
;
; Scratch: ptr1 to ptr3, tmp1 to tmp4 of the cc65 runtime, and the zero page pool pj_* below (12 bytes of the 13 spare in the hot variable row, ram-budget.md). The routines are never
; called from the NMI or the IRQ.
.export _proj_kind, _proj_age, _proj_xlo, _proj_xhi, _proj_ylo, _proj_yhi, _proj_vx, _proj_vy, _proj_owner
.export _proj_full, _proj_init, _proj_spawn, _proj_spawn_swing, _proj_update, _proj_count, _proj_count_direct, set_row, slot_box, box_x, box_y
.ifndef ARENA
.export _proj_draw, _proj_draw_enemy              ; the arena has none (task 13.3 part F1: oam_build.s draws the shots)
.export _eproj_budget_ok, ep_budget
.endif
.exportzp pj_i, pj_a, pj_b, pj_f, pj_g, pj_ptr, pj_n  ; the pool is the scratch of combat.s as well (no routine of either runs inside the other)
.import _projectile_table, _projectile_box_table, _wpn_row, popa, col_find, _mt_props, _col_wlim, _col_ylim
.import _ph_x, _ph_y, _ph_flags, _ph_hbx, _ph_hby, _ph_hbw, _ph_hbh
.import cache_alloc, cache_free, hit_slot, detonate_slot, any_target, cb_x0, cb_xs, cb_y0, cb_ys, cb_srcx
.import _sprite_table, _oam_buf, _cam_x, _vcam_y, mmc3_set_r7
.ifdef STUN
.import stun_side
.endif
.ifndef ARENA
.include "config_generated.inc"                    ; SPRITE_BUDGET_ENEMY_PROJECTILES (R27.2, task 13.3 part E1)
.endif
.importzp ptr1, ptr2, ptr3, ptr4, tmp1, tmp2, tmp3, tmp4, _bank_r7, _sprite_table_bank
.ifndef ARENA
.importzp sreg                                      ; eproj_budget_ok (the arena imports it below)
.endif

PLAYER_SLOTS = 4
ALL_SLOTS    = 8
ENEMY_SLOTS  = 4
NONE         = $FF
AIM_FORWARD  = 0
AIM_UP       = 1                                    ; weapon.h: two Aim_Directions (task 13A.2)
FACING_LEFT  = $02                                  ; physics.h
MOTION_ARC   = 1                                    ; projectile_table
COL_SOLID    = 1                                    ; collide.h
E_MOTION     = 0                                    ; projectile_table entry: motion (2 reserved), speed, sprite, lifetime, gravity, lift, reserved 0, fuse, radius, pattern count
E_LIFETIME   = 3
E_GRAVITY    = 4
E_LIFT       = 5
E_PATTERNS   = 10
PROJ_STANDIN_TILE = $05                              ; the arena only: the 2 by 2 projectile dot of chr.s (engine fix list item 1)
R_BX         = 0                                    ; projectile_box_table row (16 bytes, sprites.py): the hitbox in pixels before and after the center (x, then y) at 0 to 3, the low
R_BY         = 2                                    ; bytes of the same four numbers in 1/16 pixel at 4 to 7, then the update fields
R_BXL        = 4
R_MOTION     = 8
R_SPEED      = 9
R_SPRITE     = 10
R_LIFETIME   = 11
R_GRAVITY    = 12
R_TURN       = 13
R_FUSE       = 14
R_RADIUS     = 15
PLAYFIELD_TOP = 32                                  ; the screen line of the Playfield's first row (R9, design 4)
OAM_HIDDEN   = $FF
PROJ_OAM_FIRST = 8                                  ; the Sprite_Budget's share for "Player projectiles and weapons": 8 entries after the Player's 8 (task 13.3 takes it from the config)
PROJ_OAM_COUNT = 8
EPROJ_OAM_FIRST = 16                                ; the Enemy projectiles' share in this test ROM: 8 entries after the Player's 8 and the Player projectiles' 8 (task 13.3 takes it from the config)
EPROJ_OAM_COUNT = 8
SPR_PALETTE  = 4                                    ; sprite_table entry (sprites.py)
SPR_HBW      = 6
SPR_HBH      = 7
SPR_HBX      = 8
SPR_HBY      = 9
SPR_FRAME0   = 10

.segment "ZEROPAGE"
pj_ptr:  .res 2                                     ; the projectile_table entry of the slot (or of the Weapon's projectile in a spawn)
pj_i:    .res 1                                     ; the slot (update); the shots made so far (spawn)
pj_a:    .res 1                                     ; update: the first Metatile column of the hitbox | spawn: the Weapon id
pj_b:    .res 1                                     ; the last column | the aim
pj_c:    .res 1                                     ; the first row | the projectile index
pj_d:    .res 1                                     ; the last row | the Weapon's maximum
pj_e:    .res 1                                     ; the rows of the Room | the shot count of the pattern
pj_f:    .res 2                                     ; the pixel x of the first column of cells | the offset of the next shot's velocity (low byte)
pj_g:    .res 2                                     ; the pixel y of the row of cells being tested
pj_n:    .res 1                                     ; 1 when some target is active (proj_update, proj_hit_targets): the hit pass of every slot is skipped with none
pj_wid = pj_a
pj_aim = pj_b
pj_pidx = pj_c
pj_max = pj_d
pj_cnt = pj_e
pj_k = pj_f

.segment "BSS"
_proj_kind:  .res ALL_SLOTS
_proj_age:   .res ALL_SLOTS
_proj_xlo:   .res ALL_SLOTS
_proj_xhi:   .res ALL_SLOTS
_proj_ylo:   .res ALL_SLOTS
_proj_yhi:   .res ALL_SLOTS
_proj_vx:    .res ALL_SLOTS
_proj_vy:    .res ALL_SLOTS
_proj_owner: .res PLAYER_SLOTS
.segment "BANK0"

.macro ADDW w                                       ; w (16 bit) += A
    clc
    adc w
    sta w
    bcc :+
    inc w+1
:
.endmacro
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

; ---- void proj_init(void): every slot free (a New Game, a Room load).
_proj_init:
    lda #0
    ldx #ALL_SLOTS - 1
:   sta _proj_kind,x
    dex
    bpl :-
    rts

; ---- unsigned char proj_count(unsigned char id): A = the number of active Player projectiles of Weapon id. X = 0. Clobbers Y, tmp1.
_proj_count:
_proj_count_direct:                                 ; the same routine under a second name: the probe declares it without the bank trampoline (weapon.s calls proj_active from bank 0)
.ifdef ARENA
.export _proj_active
_proj_active = _proj_count                          ; the game build: proj_active is proj_count (proj.h, task 10.7 part B2); the probes define their own, so the other ROMs do not see this
.endif
    sta tmp1
    ldy #0
    ldx #PLAYER_SLOTS - 1
@loop:
    lda _proj_kind,x
    beq @next
    lda _proj_owner,x
    cmp tmp1
    bne @next
    iny
@next:
    dex
    bpl @loop
    tya
    ldx #0
    rts

; ---- pj_ptr = the projectile_table entry of projectile index A. Clobbers A, X, Y.
entry_ptr:
    ldx #0
    asl a
    bcc :+
    inx
:   clc
    adc #<(_projectile_table + 1)
    sta pj_ptr
    txa
    adc #>(_projectile_table + 1)
    sta pj_ptr+1                                    ; the directory word of the entry
    ldy #0
    lda (pj_ptr),y
    clc
    adc #<_projectile_table
    tax
    iny
    lda (pj_ptr),y
    adc #>_projectile_table
    sta pj_ptr+1
    stx pj_ptr
    rts

; ---- unsigned char proj_spawn(unsigned char weapon_id, unsigned char aim): the projectiles of one shot of Weapon weapon_id in Aim_Direction aim (0 forward, 1 up). A = the number created, 0 for a Weapon without a projectile.
_proj_spawn:
    sta pj_aim
    jsr popa
    sta pj_wid
    jsr _wpn_row
    sta ptr1
    stx ptr1+1
    ldy #0
    lda (ptr1),y
    beq spawn_ranged
spawn_none:
    lda #0
    tax
    rts
spawn_ranged:
    ldy #4
    lda (ptr1),y
    cmp #NONE
    beq spawn_none
    sta pj_pidx
    ldy #5
    lda (ptr1),y
    sta tmp2                                        ; the pattern index
    ldy #6
    lda (ptr1),y
    sta pj_max
    jmp spawn_common
; ---- unsigned char proj_spawn_swing(unsigned char weapon_id): the swing projectile of a melee Weapon (R23.36), forward in the facing direction, from the same start point as a
; forward shot. It counts against no maximum (a melee row has none); only the free Player slots limit it. A = the number created, 0 for a Weapon without one.
_proj_spawn_swing:
    sta pj_wid
    lda #AIM_FORWARD
    sta pj_aim
    lda pj_wid
    jsr _wpn_row
    sta ptr1
    stx ptr1+1
    ldy #15
    lda (ptr1),y
    cmp #NONE
    beq spawn_none
    sta pj_pidx
    ldy #16
    lda (ptr1),y
    sta tmp2
    lda #NONE
    sta pj_max
spawn_common:
    lda pj_pidx
    jsr entry_ptr
    lda pj_ptr                                      ; ptr2 = the first pattern; walk to the Weapon's pattern (1 + 4 x count bytes each: 2 aims x 2 bytes, task 13A.2)
    clc
    adc #E_PATTERNS
    sta ptr2
    lda pj_ptr+1
    adc #0
    sta ptr2+1
    ldx tmp2
    beq @walked
@walk:
    ldy #0
    lda (ptr2),y
    asl a
    asl a
    sec                                             ; + 1 for the count byte
    adc ptr2
    sta ptr2
    bcc :+
    inc ptr2+1
:   dex
    bne @walk
@walked:
    ldy #0
    lda (ptr2),y
    sta pj_cnt
    inc ptr2                                        ; the velocities of aim 0
    bne :+
    inc ptr2+1
:   lda pj_cnt
    asl a
    sta tmp2                                        ; 2 x count: the size of one aim's velocities
    ldx pj_aim
    beq @aimed
@aim:
    lda tmp2
    ADDW ptr2
    dex
    bne @aim
@aimed:
    lda _ph_x+1                                     ; the spawn point: ptr1 = x, ptr3 = y (pixels, then 12.4): the edge the aim points to (task 10.1 part D). Forward: the
    sta ptr1                                        ; front edge at mid-height. Up: the top edge at the horizontal center of the Player_Hitbox.
    lda _ph_x+2
    sta ptr1+1
    lda _ph_hbx
    ADDW ptr1
    lda _ph_y+1
    sta ptr3
    lda _ph_y+2
    sta ptr3+1
    lda _ph_hby
    ADDW ptr3
    lda pj_aim
    cmp #AIM_UP
    bne @side
    lda _ph_hbw
    lsr a
    ADDW ptr1                                       ; the horizontal center; the top edge is the y already in ptr3
    jmp @start_done
@side:
.ifdef STUN
    jsr stun_side                                   ; task 29.2 spell 4 (R64.2): the front edge, or the horizontal center for a burst projectile (combat.s, code area $C000)
    ADDW ptr1
.else
    lda _ph_flags
    and #FACING_LEFT
    bne @sy
    lda _ph_hbw
    ADDW ptr1
.endif
@sy:
    lda _ph_hbh
    lsr a
    ADDW ptr3
@start_done:
.ifdef ARENA
.repeat 4                                           ; pixels to 12.4 (the arena: unrolled, task 10.8 part 3d)
    asl ptr1
    rol ptr1+1
    asl ptr3
    rol ptr3+1
.endrepeat
.else
    ldx #4
:   asl ptr1
    rol ptr1+1
    asl ptr3
    rol ptr3+1
    dex
    bne :-
.endif
    lda #0
    sta pj_i                                        ; the shots made
    sta pj_k                                        ; the offset of the next shot's velocities in the pattern
@shot:
    lda pj_i
    cmp pj_cnt
    bcc @more
    jmp @done
@more:
    lda pj_wid
    jsr _proj_count
    cmp pj_max
    bcs @done                                       ; the Weapon's maximum is reached
    ldx #0
@find:
    lda _proj_kind,x
    beq @found
    inx
    cpx #PLAYER_SLOTS
    bne @find
    beq @done                                       ; no free slot (always taken)
@found:
    lda pj_pidx
    clc
    adc #1
    sta _proj_kind,x
    lda #0
    sta _proj_age,x
    lda pj_wid
    sta _proj_owner,x
    lda ptr1
    sta _proj_xlo,x
    lda ptr1+1
    sta _proj_xhi,x
    lda ptr3
    sta _proj_ylo,x
    lda ptr3+1
    sta _proj_yhi,x
    ldy pj_k
    lda (ptr2),y
    sta tmp3
    lda _ph_flags
    and #FACING_LEFT
    beq :+
    lda tmp3
    eor #$FF
    clc
    adc #1
    sta tmp3
:   lda tmp3
    sta _proj_vx,x
    iny
    lda (ptr2),y
    sta _proj_vy,x
    ldy #E_MOTION
    lda (pj_ptr),y
    cmp #MOTION_ARC
    bne @shot_done
    ldy #E_LIFT
    lda _proj_vy,x
    sec
    sbc (pj_ptr),y
    bvc :+
    lda #$80                                        ; saturate at -128
:   sta _proj_vy,x
@shot_done:
    inc pj_i
    lda pj_k
    clc
    adc #2
    sta pj_k
    jmp @shot
@done:
    lda pj_i
    ldx #0
    rts

; ---- void proj_update(void): one frame of the Player projectiles (see the top of the file). Per live slot: set_row (the 16 byte row of the projectile), the moves, age, the Room
; edge, hit_slot (combat.s: the targets, before the wall: R23.37), the solid Metatile test (in the first update of a slot and in a frame in which an edge of the hitbox entered another
; Metatile), the fuse and the lifetime.
; An edge of the hitbox is a 12.4 coordinate x16 plus or minus an offset; its Metatile is the high byte of the sum. A move by v (signed, below 256 in 1/16 pixel) changes it exactly when the
; low byte of the new sum wrapped: for v > 0 when it is below v, for v < 0 when it is not below v as an unsigned byte. The first update of a slot (age 1) tests every cell.
_proj_update:
    lda _col_ylim+1                                 ; the rows of the Room: col_ylim (pixels) / 16
    ASL4
    sta pj_e
    lda _col_ylim
    LSR4
    ora pj_e
    sta pj_e
    jsr any_target                                  ; pj_n bit 0 = 1 when some target is active: with none, the hit pass of every slot is skipped (bits 6 and 7: box_x and box_y done; bit 5: unused;
    sta pj_n                                        ; bit 4: the hit pass cache is allocated, combat.s cache_alloc)
    beq :+
    jsr cache_alloc
    lda #$11
    sta pj_n
:
    lda #0
    sta pj_i
@slot:
    ldx pj_i
    lda _proj_kind,x
    bne @live
    jmp @next
@live:
    lda pj_n
    and #$31
    sta pj_n                                        ; no hitbox axis built yet
    jsr set_row
    lda _proj_vx,x                                  ; x += vx (a signed byte added to a 16 bit value)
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
    bcs @ymove                                      ; no borrow: still inside 0 to 4,095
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
    lda _proj_xhi,x                                 ; the center outside the Room (R23.5): its Metatile column or row is past the last (x16 / 256 is the Metatile column)
    cmp _col_wlim
    beq :+
    bcc :+
    jmp @free
:   lda _proj_yhi,x
    cmp pj_e
    bcc :+
    jmp @free
:
.ifdef PROJ_VIEW_FREE
    lda _proj_xlo,x                                 ; projectiles.yaml free_outside_view (game-wide): the center outside the Camera_View frees the slot. Same math as proj_draw: the screen x
    LSR4                                            ; of the center = (x16 / 16) - cam_x, outside 0 to 255 when the high byte is not 0
    sta tmp1
    lda _proj_xhi,x
    ASL4
    ora tmp1
    sec
    sbc _cam_x
    php
    lda _proj_xhi,x
    LSR4
    plp
    sbc _cam_x+1
    beq :+
    jmp @free
:   lda _proj_ylo,x                                 ; the Playfield line of the center = (y16 / 16) - vcam_y: negative (above the view) or 208 and more (below) frees; the Playfield is 208 lines
    LSR4
    sta tmp1
    lda _proj_yhi,x
    ASL4
    ora tmp1
    sec
    sbc _vcam_y
    sta tmp2
    php
    lda _proj_yhi,x
    LSR4
    plp
    sbc _vcam_y+1
    beq :+
    jmp @free
:   lda tmp2
    cmp #208
    bcc :+
    jmp @free
:
.endif
    ldy #R_FUSE                                     ; the fuse (R23.6): a detonating projectile detonates in the update in which its age reaches the fuse
    lda (pj_ptr),y
    beq @nofuse
    cmp _proj_age,x
    beq @dd
    bcs @nofuse                                     ; fuse > age
@dd:
    jmp @det
@nofuse:
    ldy #R_LIFETIME                                 ; the lifetime (R23.25): gone in the update in which its age reaches it, before any hit or wall
    lda _proj_age,x
    cmp (pj_ptr),y
    bcc :+
    jmp @free
:   jsr hit_slot                                    ; a target in the hitbox is hit before the wall is looked at (task 10.1 decision); C set: the slot is gone (hit or detonated)
    bcc @wall
    jmp @next
@wall:
    ldx pj_i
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
    sbc (pj_ptr),y                                  ; the first edge: x16 - the offset before the center
    cmp tmp1
    bcc @test
    iny
    lda _proj_xlo,x
    clc
    adc (pj_ptr),y                                  ; the last edge: x16 + the offset after it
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
    jsr slot_box                                    ; the hitbox in pixels
    lda cb_x0                                       ; the columns and rows of the hitbox: pixel / 16
    LSR4
    sta tmp1
    lda cb_x0+1
    ASL4
    ora tmp1
    sta pj_a
    ASL4                                            ; the pixel of the first column: pj_a x 16
    sta pj_f
    lda pj_a
    LSR4
    sta pj_f+1
    lda cb_x0
    clc
    adc cb_xs
    sta tmp1
    lda cb_x0+1
    adc #0
    ASL4
    sta tmp2
    lda tmp1
    LSR4
    ora tmp2
    sta pj_b
    lda cb_y0
    LSR4
    sta tmp1
    lda cb_y0+1
    ASL4
    ora tmp1
    sta pj_c
    ASL4
    sta pj_g
    lda pj_c
    LSR4
    sta pj_g+1
    lda cb_y0
    clc
    adc cb_ys
    sta tmp1
    lda cb_y0+1
    adc #0
    ASL4
    sta tmp2
    lda tmp1
    LSR4
    ora tmp2
    sta pj_d
    lda pj_c
    sta tmp3                                        ; the row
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
    bne @nextcol
    jmp @solid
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
    cmp pj_d
    beq @next
    inc tmp3
    lda pj_g
    clc
    adc #16
    sta pj_g
    bcc @row
    inc pj_g+1
    bne @row                                        ; always
@det:
    jsr detonate_slot                               ; combat.s: the area damage, and the slot is freed
    jmp @next
@free:
    ldx pj_i
    lda #0
    sta _proj_kind,x
    jmp @next
@solid:
    ldy #R_RADIUS                                   ; R23.6: a detonating projectile detonates on a solid Metatile, any other is destroyed (R23.5)
    lda (pj_ptr),y
    bne @det
    jmp @free
@next:
    inc pj_i
    lda pj_i
    cmp #PLAYER_SLOTS
    bcs @end
    jmp @slot
@end:
    lda pj_n
    and #$10
    beq :+
    jmp cache_free
:   rts

; ---- unsigned char proj_full(unsigned char weapon_id) (engine fix list item 12): A = 1 when one shot of the ranged Weapon would leave more live Player projectiles than the 4 Player slots (its
; pattern's projectile count plus the live ones), else 0. The attack gate (weapon.s) refuses the press then: no Ammo is spent, no shot, no state change (like the projectile maximum). A melee
; Weapon is never refused. (Minibosses and homing removed: this was proj_homing_full, which also limited the live homing projectiles.) Clobbers ptr1, ptr2, pj_ptr, pj_pidx, tmp1, tmp2.
_proj_full:
    sta pj_wid
    jsr _wpn_row
    sta ptr1
    stx ptr1+1
    ldy #0
    lda (ptr1),y
    bne @no                                         ; melee: the swing projectile has no maximum and no gate
    ldy #4
    lda (ptr1),y
    cmp #NONE
    beq @no
    sta pj_pidx
    ldy #5
    lda (ptr1),y
    sta tmp2                                        ; the pattern index
    lda pj_pidx
    jsr entry_ptr
    lda pj_ptr                                      ; the pattern: walk to it as spawn_common does (1 + 4 x count bytes each)
    clc
    adc #E_PATTERNS
    sta ptr2
    lda pj_ptr+1
    adc #0
    sta ptr2+1
    ldx tmp2
    beq @walked
@walk:
    ldy #0
    lda (ptr2),y
    asl a
    asl a
    sec
    adc ptr2
    sta ptr2
    bcc :+
    inc ptr2+1
:   dex
    bne @walk
@walked:
    ldy #0
    lda (ptr2),y
    sta tmp2                                        ; the projectiles of one shot
    lda #0
    sta ptr2                                        ; the live Player projectiles (ptr2 is free after the walk)
    ldx #PLAYER_SLOTS - 1
@count:
    lda _proj_kind,x
    beq :+
    inc ptr2
:   dex
    bpl @count
    lda ptr2                                        ; a whole shot pattern must fit the free Player slots, or the press is refused (no shot is clipped)
    clc
    adc tmp2
    cmp #PLAYER_SLOTS + 1
    bcs @yes
@no:
    ldx #0
    lda #0
    rts
@yes:
    ldx #0
    lda #1
    rts
; ---- set_row: X = slot. pj_ptr = the 16 byte row of the slot's projectile in projectile_box_table (1 + 16 x (kind - 1)). Keeps X. Clobbers A, tmp1.
set_row:
    lda _proj_kind,x
    sec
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
:   rts
; ---- box_x, box_y (and slot_box, both unless built): X = the live slot, pj_ptr = its row (set_row). The hitbox in pixels (R23.25) on one axis, for the target tests and the solid Metatile test: cb_x0 (cb_y0) = its first pixel
; (16 bit, at least 0), cb_xs (cb_ys) = its last pixel minus its first; box_x also sets cb_srcx = the center pixel x (the Hit_Source of a hit, R23.25). Keep X. Clobber A, Y, tmp1, tmp2, ptr3.
.macro PIXAXIS xlo, xhi, off, p0, psz, cen
    lda xlo,x
    LSR4
    sta tmp1
    lda xhi,x
    ASL4
    ora tmp1
    sta cen
    lda xhi,x
    LSR4
    sta cen+1                                       ; the center pixel
    ldy #off
    lda (pj_ptr),y
    sta tmp2                                        ; the pixels before the center
    iny
    lda (pj_ptr),y                                  ; the pixels after it
    sta tmp1
    clc
    adc tmp2
    sta psz                                         ; the extent: before + after
    lda cen
    sec
    sbc tmp2
    sta p0
    lda cen+1
    sbc #0
    sta p0+1
    bcs :+
    lda #0                                          ; the box starts before the Room: it starts at pixel 0 and ends at center + after
    sta p0
    sta p0+1
    lda cen
    clc
    adc tmp1
    sta psz
:
.endmacro
box_x:
    lda pj_n
    ora #$40
    sta pj_n
    PIXAXIS _proj_xlo, _proj_xhi, R_BX, cb_x0, cb_xs, cb_srcx
    rts
box_y:
    lda pj_n
    ora #$80
    sta pj_n
    PIXAXIS _proj_ylo, _proj_yhi, R_BY, cb_y0, cb_ys, ptr3
    rts
slot_box:
    lda pj_n
    and #$40
    bne :+
    jsr box_x
:   bit pj_n
    bmi :+
    jsr box_y
:   rts

; ---- void proj_draw(void): the OAM entries of the live Player projectiles (design 3.4 "OAM build", R23.25; a stand-in for the Sprite drawing system of task 13.3). The Camera_View is cam_x (the
; Room pixel x of the screen's left edge) and vcam_y (the Room pixel row of the first Playfield scanline; 0 in a Room that does not scroll vertically). Frame 0 of the projectile's
; Sprite_Definition is drawn with the center of its hitbox on the center of the projectile, so the drawn Sprite and the hitbox agree: the Sprite origin is the center pixel minus the hitbox
; offset and minus half the hitbox size, each Sprite is at the origin plus its offset, in the palette of the definition (no flip). The OAM entries PROJ_OAM_FIRST to PROJ_OAM_FIRST +
; PROJ_OAM_COUNT - 1 are the "Player projectiles and weapons" share of the Sprite_Budget (8 entries by default, R30.1) after the Player's 8; entries that are not used are hidden. A Sprite
; outside the screen (x outside 0 to 255, y outside the Playfield) takes no entry. The sprite_table is in the data window: R7 is mapped to it and restored. Sprite offsets and hitbox
; offsets are assumed to be within 64 pixels.
.ifndef ARENA                                       ; the arena's two draws are in code bank 6 (below; task 10.8 part 4)
.macro ADD_S8 lo, hi, dlo, dhi                      ; (dhi:dlo) = (hi:lo) + the signed byte in A
    sta tmp3
    asl a
    lda #0
    bcc :+
    lda #$FF
:   sta tmp4
    lda tmp3
    clc
    adc lo
    sta dlo
    lda tmp4
    adc hi
    sta dhi
.endmacro
_proj_draw:
    lda #PLAYER_SLOTS
    sta ptr4                                        ; the slot after the last to draw
    lda #(PROJ_OAM_FIRST + PROJ_OAM_COUNT) * 4
    sta pj_n                                        ; the OAM byte offset after the share
    lda #0
    sta pj_i
    lda #PROJ_OAM_FIRST * 4
    sta pj_g                                        ; the OAM byte offset of the next entry
    bne draw_common                                 ; always
; ---- void proj_draw_enemy(void) (task 10.3 part E): the same for the live Enemy projectiles, slots 4 to 7, into the fixed 8 OAM entries EPROJ_OAM_FIRST to + 7 (the "Enemy projectiles"
; share of the Sprite_Budget; a stand-in for task 13.3, which takes the first entry from the config). Entries that are not used are hidden.
_proj_draw_enemy:
    lda #ALL_SLOTS
    sta ptr4
    lda #(EPROJ_OAM_FIRST + EPROJ_OAM_COUNT) * 4
    sta pj_n
    lda #PLAYER_SLOTS
    sta pj_i
    lda #EPROJ_OAM_FIRST * 4
    sta pj_g
draw_common:
    lda _bank_r7
    pha
    lda #_sprite_table_bank
    jsr mmc3_set_r7
@slot:
    ldx pj_i
    lda _proj_kind,x
    bne :+
    jmp @next
:   jsr set_row
    ldy #R_SPRITE
    lda (pj_ptr),y
    asl a
    tay
    lda #0
    rol a
    sta ptr3+1                                      ; 2 x the sprite index: 0 to 510
    tya
    clc
    adc #<(_sprite_table + 1)
    sta ptr1
    lda ptr3+1
    adc #>(_sprite_table + 1)
    sta ptr1+1
    ldy #0
    lda (ptr1),y
    clc
    adc #<_sprite_table
    sta ptr2
    iny
    lda (ptr1),y
    adc #>_sprite_table
    sta ptr2+1                                      ; ptr2 = the entry
    ldy #SPR_HBW
    lda (ptr2),y
    lsr a
    sta tmp1
    ldy #SPR_HBX
    lda (ptr2),y
    clc
    adc tmp1
    sta tmp1                                        ; the hitbox offset + w / 2: the center's distance from the origin
    ldy #SPR_HBH
    lda (ptr2),y
    lsr a
    sta tmp2
    ldy #SPR_HBY
    lda (ptr2),y
    clc
    adc tmp2
    sta tmp2
    ldx pj_i                                        ; ptr1 = the screen x of the center, ptr3 = the OAM y of the center (16 bit)
    lda _proj_xlo,x
    LSR4
    sta pj_f
    lda _proj_xhi,x
    ASL4
    ora pj_f
    sec
    sbc _cam_x
    sta ptr1
    php                                             ; the borrow survives the shifts
    lda _proj_xhi,x
    LSR4
    plp
    sbc _cam_x+1
    sta ptr1+1
    lda _proj_ylo,x
    LSR4
    sta pj_f
    lda _proj_yhi,x
    ASL4
    ora pj_f
    sec
    sbc _vcam_y
    sta ptr3
    php
    lda _proj_yhi,x
    LSR4
    plp
    sbc _vcam_y+1
    sta ptr3+1
    lda ptr3
    clc
    adc #PLAYFIELD_TOP - 1                          ; the OAM y is the scanline minus 1
    sta ptr3
    bcc :+
    inc ptr3+1
:   ldy #0
    lda (ptr2),y
    sta pj_e                                        ; the Sprite count of the definition
    ldy #SPR_PALETTE
    lda (ptr2),y
    and #3
    sta pj_d
    lda ptr2
    clc
    adc #SPR_FRAME0
    sta ptr2
    bcc @sprite
    inc ptr2+1
@sprite:
    lda pj_e
    bne :+
    jmp @next
:
    lda pj_g
    cmp pj_n
    bcc :+
    jmp @done                                       ; the share is full
:   ldy #1
    lda (ptr2),y
    sec
    sbc tmp1                                        ; the Sprite's offset from the center
    ADD_S8 ptr1, ptr1+1, pj_a, pj_b
    lda pj_b
    bne @skip                                       ; outside 0 to 255
    ldy #2
    lda (ptr2),y
    sec
    sbc tmp2
    ADD_S8 ptr3, ptr3+1, pj_c, pj_b
    lda pj_b
    bne @skip
    lda pj_c
    cmp #PLAYFIELD_TOP - 1
    bcc @skip
    cmp #239
    bcs @skip
    ldy pj_g
    sta _oam_buf,y                                  ; Y
    sty tmp3
.ifdef ARENA
    lda #PROJ_STANDIN_TILE                          ; the arena: the 2 by 2 dot of chr.s (the sprite pattern table is still the stand-in bank until task 13.3)
.else
    ldy #0
    lda (ptr2),y                                    ; the tile
.endif
    ldy tmp3
    sta _oam_buf+1,y
    lda pj_d
    sta _oam_buf+2,y
    lda pj_a
    sta _oam_buf+3,y
    iny
    iny
    iny
    iny
    sty pj_g
@skip:
    lda ptr2
    clc
    adc #3
    sta ptr2
    bcc :+
    inc ptr2+1
:   dec pj_e
    jmp @sprite
@next:
    ldx pj_i
    inx
    stx pj_i
    cpx ptr4
    bcs @done
    jmp @slot
@done:
    ldy pj_g                                        ; hide the entries that were not used
:   cpy pj_n
    bcs @restore
    lda #OAM_HIDDEN
    sta _oam_buf,y
    iny
    iny
    iny
    iny
    bne :-
@restore:
    pla
    jsr mmc3_set_r7
    rts
.else
; ---- The arena (task 13.3 part F1): no proj_draw and no proj_draw_enemy. The OAM builder (oam_build.s) draws the Player projectiles and the Enemy projectiles from their sprite_table entries
; (the `spark` Sprite, hitbox center on the projectile center as above), so the two code bank 6 routines of task 10.8 part 4 and the stand-in dot Tile $05 (PROJ_STANDIN_TILE) are gone.
.segment "BANK0"
.endif
.ifndef ARENA                                       ; the arena: task 13.3 part F (eproj_spawn, enemy_a.s)
.ifdef GAME
.segment "CODE"                                     ; task 14.1: the game ROM's $E000 bank is full and its $C000 code area has room
.else
.segment "LOWCODE"
.endif
; ---- eproj_budget_ok (task 13.3 part E1, R27.2; called by eproj_spawn, enemy_a.s, code bank 4, once it has a free slot; in the $E000 bank because code banks 0 and 4 and the $C000 code area of the
; Boss and --flow ROMs have no room for it). In: tmp4 = the projectile index of the shot. Out: Y = 1 when its Sprite count plus those of the live Enemy projectiles (slots 4 to 7) is at most
; SPRITE_BUDGET_ENEMY_PROJECTILES, else Y = 0. A count is byte 0 of the sprite_table entry of the projectile (projectile_box_table byte 10); R7 maps the sprite_table meanwhile and is restored.
; Keeps tmp2 to tmp4, regsave, ptr2 and ptr4 (eproj_spawn's); clobbers A, X, ptr1, ptr3, tmp1, sreg.
_eproj_budget_ok:
    lda _bank_r7
    sta sreg
    lda #_sprite_table_bank
    jsr mmc3_set_r7
    ldx tmp4
    inx
    txa                                             ; its kind
    jsr ep_count
    sta tmp1                                        ; the sum, the new projectile first
    ldx #PLAYER_SLOTS
@live:
    lda _proj_kind,x
    beq @next
    jsr ep_count
    clc
    adc tmp1
    bcs @over
    sta tmp1
@next:
    inx
    cpx #ALL_SLOTS
    bcc @live
    lda tmp1
    jsr ep_budget
    ldy #1
    bcc @done
@over:
    ldy #0
@done:
    lda sreg
    jmp mmc3_set_r7                                 ; R7 as it was (keeps Y)
; Carry clear when A is at most the Enemy projectiles' budget. The operand of the cmp (the byte after ep_budget) is the budget plus 1; test_enemy_proj.py patches it in the ROM image to test the skip,
; which R27.2 and R30.5 (Sprite count x 4 slots at most the budget) keep a valid configuration from reaching.
ep_budget:
    cmp #SPRITE_BUDGET_ENEMY_PROJECTILES+1
    rts
; A = the Sprite count of the Enemy projectile of kind A (1 + the projectile index). Keeps X, clobbers Y, ptr1, ptr3.
ep_count:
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
:   ldy #R_SPRITE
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
    lda (ptr3),y
    rts
.endif
