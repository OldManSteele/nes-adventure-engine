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
; Spawn (R23.2, R23.8, R23.35; task 10.1 decisions 8 and the start point of part D). The center starts at the edge of the Player_Hitbox that the aim points to. Forward, up-forward and
; down-forward: the front edge at mid-height: x = the Player position + hitbox offset, plus the width when the Player faces right (the boundary between the hitbox and the pixel in
; front of it), y = position + offset + height / 2. Up: the top edge at the horizontal center: x = position + offset + width / 2, y = position + offset. (Straight down does not
; exist, R23.8.) A shot pattern creates its projectiles one after another; each counts against the Weapon's maximum (R23.35), so a pattern that does not fit creates fewer; a shot
; with no free Player slot creates none. The table's velocities are for a right-facing shot; vx is negated when the Player faces left. An arc projectile subtracts its lift from
; vy (saturating at -128).
;
; Update (one call per frame, after the Physics_Step and after the shot of this frame was spawned; the frame of the spawn runs it too, so a new projectile has moved once by the end
; of its first frame; part E: combat_frame calls it). For each live Player slot, in this order:
;   1. A homing projectile turns toward the nearest target and sets its velocity (combat.s homing_turn). 2. x += vx, y += vy; leaving the 16 bit range (a carry or a borrow) frees the slot.
;   3. An arc projectile adds its gravity to vy, at most 127 (7.9375 px/frame, R23.24). 4. age += 1. 5. The center outside the Room frees the slot (its Metatile column or row is past the Room's last one, R23.5).
;   6. A detonating projectile whose age reached the fuse detonates (R23.6). 7. At the lifetime the slot is freed (R23.25): a projectile created with lifetime L has moved L times and is gone after the L-th update.
;   8. A target that the hitbox overlaps is hit (combat.s hit_slot): the Weapon's damage, or the detonation, and the slot is freed (R23.4, R23.6, R23.37). 9. Any Metatile with Collision_Type solid that the hitbox
;   overlaps (one pixel is enough, R23.25) frees the slot, or detonates it (R23.6). Step 9 runs in the first update of a slot and in a frame in which an edge of the hitbox entered another Metatile.
;
; Scratch: ptr1 to ptr3, tmp1 to tmp4 of the cc65 runtime, and the zero page pool pj_* below (12 bytes of the 13 spare in the hot variable row, ram-budget.md). The routines are never
; called from the NMI or the IRQ.
.export _proj_kind, _proj_age, _proj_xlo, _proj_xhi, _proj_ylo, _proj_yhi, _proj_vx, _proj_vy, _proj_owner
.export _proj_homing_full, _proj_tgt, choose_searcher, _proj_init, _proj_spawn, _proj_spawn_swing, _proj_update, _proj_count, _proj_count_direct, _proj_draw, _proj_draw_enemy, _proj_head, set_row, slot_box, box_x, box_y
.exportzp pj_i, pj_a, pj_b, pj_f, pj_g, pj_ptr, pj_n  ; the pool is the scratch of combat.s as well (no routine of either runs inside the other)
.import _projectile_table, _projectile_box_table, _wpn_row, popa, col_find, _mt_props, _col_wlim, _col_ylim
.import _ph_x, _ph_y, _ph_flags, _ph_hbx, _ph_hby, _ph_hbw, _ph_hbh
.import cache_alloc, cache_free, hit_slot, detonate_slot, homing_turn, any_target, cb_x0, cb_xs, cb_y0, cb_ys, cb_srcx, cb_view
.import _sprite_table, _oam_buf, _cam_x, _vcam_y, mmc3_set_r7
.importzp ptr1, ptr2, ptr3, ptr4, tmp1, tmp2, tmp3, tmp4, _bank_r7, _sprite_table_bank

PLAYER_SLOTS = 4
ALL_SLOTS    = 8
ENEMY_SLOTS  = 4
NONE         = $FF
AIM_FORWARD  = 0
AIM_UP       = 2
FACING_LEFT  = $02                                  ; physics.h
MOTION_ARC   = 1                                    ; projectile_table
COL_SOLID    = 1                                    ; collide.h
E_MOTION     = 0                                    ; projectile_table entry: motion, speed, sprite, lifetime, gravity, lift, turn rate, fuse, radius, pattern count
E_LIFETIME   = 3
E_GRAVITY    = 4
E_LIFT       = 5
E_PATTERNS   = 10
MOTION_HOMING = 2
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
_proj_head:  .res 8                                 ; the heading of a homing projectile, 0 to 63 steps of the 64-step circle (0 right, 16 up, 32 left, 48 down): slots 0 to 3 are the Player's,
                                                    ; 4 to 7 the four Enemy slots (task 10.3; task 10.8 decision 37: all of them). It is set from the velocity on the projectile's first update (age 0).
_proj_tgt:   .res PLAYER_SLOTS                      ; a Player homing projectile (an Enemy one has one target, the Player, R23.34): bits 0 to 6 the target it found on its last search, $7F none (set on
                                                    ; the first update, dropped when the target is no longer in the Camera_View); bit 7 marks the slot that searched last (design 5.5: one a frame, in turn)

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
    lda #$7F
    ldx #PLAYER_SLOTS - 1
:   sta _proj_tgt,x                                 ; no homing projectile has a target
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

; ---- unsigned char proj_spawn(unsigned char weapon_id, unsigned char aim): the projectiles of one shot of Weapon weapon_id in Aim_Direction aim (0 forward, 1 up-forward, 2 up,
; 3 down-forward). A = the number created, 0 for a Weapon without a projectile.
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
    lda pj_ptr                                      ; ptr2 = the first pattern; walk to the Weapon's pattern (1 + 8 x count bytes each)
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
    lda _ph_x+1                                     ; the spawn point: ptr1 = x, ptr3 = y (pixels, then 12.4): the edge the aim points to (task 10.1 part D). Forward and the
    sta ptr1                                        ; diagonals: the front edge at mid-height. Up: the top edge at the horizontal center of the Player_Hitbox.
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
    lda _ph_flags
    and #FACING_LEFT
    bne @sy
    lda _ph_hbw
    ADDW ptr1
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

; ---- void proj_update(void): one frame of the Player projectiles (see the top of the file). Per live slot: set_row (the 16 byte row of the projectile), the homing turn, the moves, age, the Room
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
    jsr any_target                                  ; pj_n bit 0 = 1 when some target is active: with none, the hit pass of every slot is skipped (bits 6 and 7: box_x and box_y done; bit 5: the
    sta pj_n                                        ; homing projectile that searches in this update is chosen; bit 4: the hit pass cache is allocated, combat.s cache_alloc)
    beq :+
    jsr cache_alloc
    lda #$11
    sta pj_n
:
    lda #0
    sta cb_view                                     ; the Camera_View mask of homing is computed by the first homing projectile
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
    ldy #R_MOTION
    lda (pj_ptr),y
    cmp #MOTION_HOMING
    bne @move
    jsr homing_turn                                 ; combat.s: the heading toward the nearest target in the Camera_View, then the velocity
    ldx pj_i
@move:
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
:   ldy #R_FUSE                                     ; the fuse (R23.6): a detonating projectile detonates in the update in which its age reaches the fuse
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

; ---- unsigned char proj_homing_full(unsigned char weapon_id) (task 10.2 part F): A = 1 when one shot of the ranged Weapon would leave more than PROJ_HOMING_MAX (2) live homing Player
; projectiles (its pattern's projectile count plus the live ones), or (engine fix list item 12, any ranged Weapon) more live Player projectiles than the 4 Player slots, else 0. The attack gate (weapon.s) refuses the press then: no Ammo is spent, no shot, no state change (like the
; projectile maximum). A melee Weapon is never refused; a Weapon whose projectile does not home is refused only when its whole pattern does not fit the free slots. Clobbers ptr1, ptr2, pj_ptr, pj_wid, pj_pidx, tmp1 to tmp3.
PROJ_HOMING_MAX = 2
_proj_homing_full:
    sta pj_wid
    jsr _wpn_row
    sta ptr1
    stx ptr1+1
    ldy #0
    lda (ptr1),y
.ifdef ARENA
    bne @no_far                                     ; melee: the swing projectile has no maximum and no gate
    ldy #4
    lda (ptr1),y
    cmp #NONE
    bne :+
@no_far:
    jmp @no                                         ; (the arena's count loop below puts @no out of branch range)
:
.else
    bne @no                                         ; melee: the swing projectile has no maximum and no gate
    ldy #4
    lda (ptr1),y
    cmp #NONE
    beq @no
.endif
    sta pj_pidx
    ldy #5
    lda (ptr1),y
    sta tmp2                                        ; the pattern index
    lda pj_pidx
    jsr entry_ptr
    ldy #E_MOTION
    lda (pj_ptr),y
    sta pj_wid                                      ; the motion of the Weapon's projectile (pj_wid is free after wpn_row)
    lda pj_ptr                                      ; the pattern: walk to it as spawn_common does (1 + 8 x count bytes each)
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
    sta tmp3                                        ; the live homing Player projectiles
    sta ptr2                                        ; the live Player projectiles of any kind (ptr2 is free after the walk)
    ldx #PLAYER_SLOTS - 1
.ifdef ARENA
    lda pj_wid
    cmp #MOTION_HOMING
    beq @live
@count:                                             ; the arena: a Weapon whose projectile does not home counts only the live slots (task 10.8 part 3d: no set_row per slot)
    lda _proj_kind,x
    beq :+
    inc ptr2
:   dex
    bpl @count
    bmi @counted                                    ; always
.endif
@live:
    lda _proj_kind,x
    beq @n
    inc ptr2
    jsr set_row                                     ; clobbers tmp1 and pj_ptr
    ldy #R_MOTION
    lda (pj_ptr),y
    cmp #MOTION_HOMING
    bne @n
    inc tmp3
@n: dex
    bpl @live
@counted:
    lda ptr2                                        ; engine fix list item 12: a whole shot pattern must fit the free Player slots, or the press is refused (no shot is clipped)
    clc
    adc tmp2
    cmp #PLAYER_SLOTS + 1
    bcs @yes
    lda pj_wid
    cmp #MOTION_HOMING
    bne @no
    lda tmp3
    clc
    adc tmp2
    cmp #PROJ_HOMING_MAX + 1
    bcs @yes
@no:
    ldx #0
    lda #0
    rts
@yes:
    ldx #0
    lda #1
    rts
; ---- choose_searcher: called by the first live homing slot of a proj_update (pj_n bit 5 clear; sets it). The searcher is the next live homing Player slot after the one that searched last (bit 7 of
; _proj_tgt; slot 0 first when no slot has it), round the 4 slots; the caller is one, so there is one. Its bit 7 is set and the old one's cleared. Restores pj_ptr to the row of pj_i.
; Clobbers A, X, Y, tmp1, tmp2.
choose_searcher:
    lda pj_n
    ora #$20
    sta pj_n
    ldx #PLAYER_SLOTS - 1
@last:
    lda _proj_tgt,x
    bmi @clear
    dex
    bpl @last
    ldx #PLAYER_SLOTS - 1                           ; none searched yet: start after slot 3, at slot 0
    bne @start
@clear:
    and #$7F
    sta _proj_tgt,x
@start:
    lda #PLAYER_SLOTS
    sta tmp2
@l: inx
    txa
    and #PLAYER_SLOTS - 1
    tax
    lda _proj_kind,x
    beq @n
    jsr set_row
    ldy #R_MOTION
    lda (pj_ptr),y
    cmp #MOTION_HOMING
    beq @f
@n: dec tmp2
    bne @l
@f: lda _proj_tgt,x
    ora #$80
    sta _proj_tgt,x
    ldx pj_i
    jmp set_row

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
; ---- The arena (task 10.8 part 4): proj_draw and proj_draw_enemy in code bank 6, called with a plain jsr from tour_run (proj.h), the same OAM bytes as the routine above at about half the
; cycles: the sprite_table entry, the hitbox center and the Sprite count and palette are looked up once for a run of slots with the same projectile kind (the arena's projectiles all use one
; Sprite_Definition), and the per-Sprite sign extension is inline. Scratch: pj_a the kind looked up (0: none yet), pj_b its Sprite count, pj_d its palette, tmp1 and tmp2 the hitbox center's
; distance from the origin, sreg its frame 0; ptr1 and ptr3 the slot's center (screen x, OAM y, 16 bit), ptr2 the Sprite, pj_e the Sprites left, regsave+0 and +1 the Sprite's x and y.
.importzp regsave, sreg
.segment "BANK6"
_proj_draw:
    lda #PLAYER_SLOTS
    sta ptr4                                        ; the slot after the last to draw
    lda #(PROJ_OAM_FIRST + PROJ_OAM_COUNT) * 4
    sta pj_n                                        ; the OAM byte offset after the share
    lda #0
    sta pj_i
    lda #PROJ_OAM_FIRST * 4
    sta pj_g                                        ; the OAM byte offset of the next entry
    bne adraw                                       ; always
_proj_draw_enemy:
    lda #ALL_SLOTS
    sta ptr4
    lda #(EPROJ_OAM_FIRST + EPROJ_OAM_COUNT) * 4
    sta pj_n
    lda #PLAYER_SLOTS
    sta pj_i
    lda #EPROJ_OAM_FIRST * 4
    sta pj_g
adraw:
    lda #0
    sta pj_a
@slot:
    ldx pj_i
    lda _proj_kind,x
    bne :+
    jmp @next
:   cmp pj_a
    bne @new
    ldy pj_b
    cpy #1
    bne :+
    jmp @fast
:   jmp @center
@new:
    ldx pj_a
    bne :+
    pha                                             ; the first kind: R7 is mapped to the sprite_table (and mapped back at the end; no switch in a pass without a live slot)
    lda _bank_r7
    sta regsave+2
    lda #_sprite_table_bank
    jsr mmc3_set_r7
    pla
:   sta pj_a                                        ; a new kind: its projectile_box_table row (set_row), the sprite_table entry, the hitbox center, the count and palette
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
:   ldy #R_SPRITE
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
    ldy #0
    lda (ptr2),y
    sta pj_b                                        ; the Sprite count of the definition
    ldy #SPR_PALETTE
    lda (ptr2),y
    and #3
    sta pj_d
    lda ptr2
    clc
    adc #SPR_FRAME0
    sta sreg
    lda ptr2+1
    adc #0
    sta sreg+1
    lda pj_b
    cmp #1
    beq :+
    jmp @center
:   ldy #SPR_FRAME0 + 2                             ; one Sprite (every arena projectile): sreg = its y offset from the center (s8) minus vcam_y plus the Playfield's OAM y, tmp1:tmp2 = its
    lda (ptr2),y                                    ; x offset minus cam_x (16 bit); then a slot costs one 16 bit add per axis (the same sums as below, in another order)
    sec
    sbc tmp2
    ldx #0
    cmp #$80
    bcc :+
    dex
:   sec
    sbc _vcam_y
    sta sreg
    txa
    sbc _vcam_y+1
    sta sreg+1
    lda sreg
    clc
    adc #PLAYFIELD_TOP - 1
    sta sreg
    bcc :+
    inc sreg+1
:   dey
    lda (ptr2),y
    sec
    sbc tmp1
    ldx #0
    cmp #$80
    bcc :+
    dex
:   sec
    sbc _cam_x
    sta tmp1
    txa
    sbc _cam_x+1
    sta tmp2
@fast:
    lda pj_g
    cmp pj_n
    bcc :+
    jmp @done                                       ; the share is full
:   ldx pj_i
    lda _proj_xhi,x                                 ; x: the pixel (16 bit) + tmp1:tmp2
    LSR4
    sta pj_f+1
    lda _proj_xlo,x
    LSR4
    sta pj_f
    lda _proj_xhi,x
    ASL4
    ora pj_f
    clc
    adc tmp1
    sta regsave
    lda pj_f+1
    adc tmp2
    bne @fnext                                      ; outside 0 to 255
    lda _proj_yhi,x                                 ; y: the pixel + sreg
    LSR4
    sta pj_f+1
    lda _proj_ylo,x
    LSR4
    sta pj_f
    lda _proj_yhi,x
    ASL4
    ora pj_f
    clc
    adc sreg
    sta regsave+1
    lda pj_f+1
    adc sreg+1
    bne @fnext
    lda regsave+1
    cmp #PLAYFIELD_TOP - 1
    bcc @fnext
    cmp #239
    bcs @fnext
    ldy pj_g
    sta _oam_buf,y
    lda #PROJ_STANDIN_TILE
    sta _oam_buf+1,y
    lda pj_d
    sta _oam_buf+2,y
    lda regsave
    sta _oam_buf+3,y
    tya
    clc
    adc #4
    sta pj_g
@fnext:
    inx
    stx pj_i
    cpx ptr4
    bcc :+
    jmp @done
:   lda _proj_kind,x                                ; the next live slot of the same kind takes the short way again
    beq @fnext
    cmp pj_a
    bne :+
    jmp @fast
:   jmp @slot
@center:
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
:   lda sreg
    sta ptr2
    lda sreg+1
    sta ptr2+1
    lda pj_b
    sta pj_e
@sprite:
    lda pj_e
    beq @next
    lda pj_g
    cmp pj_n
    bcc :+
    jmp @done                                       ; the share is full
:   ldy #1
    lda (ptr2),y
    sec
    sbc tmp1                                        ; the Sprite's offset from the center (8 bit), sign extended into X
    ldx #0
    cmp #$80
    bcc :+
    dex
:   clc
    adc ptr1
    sta regsave
    txa
    adc ptr1+1
    bne @skip                                       ; outside 0 to 255
    ldy #2
    lda (ptr2),y
    sec
    sbc tmp2
    ldx #0
    cmp #$80
    bcc :+
    dex
:   clc
    adc ptr3
    sta regsave+1
    txa
    adc ptr3+1
    bne @skip
    lda regsave+1
    cmp #PLAYFIELD_TOP - 1
    bcc @skip
    cmp #239
    bcs @skip
    ldy pj_g
    sta _oam_buf,y                                  ; Y
    lda #PROJ_STANDIN_TILE                          ; the 2 by 2 dot of chr.s (the sprite pattern table is still the stand-in bank until task 13.3)
    sta _oam_buf+1,y
    lda pj_d
    sta _oam_buf+2,y
    lda regsave
    sta _oam_buf+3,y
    tya
    clc
    adc #4
    sta pj_g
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
    lda pj_n                                        ; hide the entries that were not used: (pj_n - pj_g) / 4 of them, by a jump into the unrolled stores
    sec
    sbc pj_g
    beq @restore
    lsr a
    lsr a
    sta tmp3
    asl a
    adc tmp3                                        ; 3 bytes a store (C clear)
    sta tmp3
    lda #<@hide_end
    sec
    sbc tmp3
    sta ptr2
    lda #>@hide_end
    sbc #0
    sta ptr2+1
    ldy pj_g
    lda #OAM_HIDDEN
    jmp (ptr2)
    .repeat 8, k
    sta _oam_buf + (7 - k) * 4,y
    .endrepeat
@hide_end:
@restore:
    lda pj_a
    beq :+
    lda regsave+2
    jmp mmc3_set_r7
:   rts
.segment "BANK0"
.endif
