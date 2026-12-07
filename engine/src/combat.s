; Targets, the shared damage function and the melee Swing (task 10.1 part D; R23.4, R23.11, R23.12, R23.19, R23.36, R23.37, R26.11 to R26.13, R26.24, R26.25, R32.8; design 5.5, 5.17).
; Built only with -D COMBAT (the combat test ROM of task 10.1); no other ROM links it. The C interface is in combat.h. Guide: docs/task-guides/task-10/10.1-weapons.md, part D.
;
; Code bank 0 with the Physics_Step, weapon.s and proj.s: plain jsr into them. The Hit_Reaction and the death of a target are stand-ins that task 10.2 replaces.
;
; The target seam. The targets are the tgt_* arrays of combat.h (TGT_COUNT entries). Task 10.1's probe defines them in test RAM (combat_probe.c); task 10.2 replaces them with the
; Enemy_Pool and the Boss_Slot, and keeps apply_player_damage_to_target and the two hit routines below, which read only these fields of a target:
;   tgt_flags   TF_ACTIVE (alive and in play), TF_SWUNG (the hit-by-this-Swing bit, R23.12, R23.19), TF_INVULN (Invulnerable_Flag), TF_BOSS (a Boss or Miniboss: the Boss_Vulnerable_Flag applies),
;               TF_DEAD (set by the stand-in death)
;   tgt_xlo/xhi, tgt_ylo/yhi   the top left pixel of the target's hitbox (16 bit pixels of the Room); tgt_w, tgt_h   its size in pixels (1 or more)
;   tgt_armor (Armor_Level 0 to 3), tgt_health
;   stand-ins: tgt_boss_vuln (the Boss_Vulnerable_Flag of the Boss_Slot, 1 = set), tgt_react (hit reactions applied), tgt_deflect (deflect feedbacks), tgt_srclo/hi (the last Hit_Source x)
;
; apply_player_damage_to_target(target, weapon, hit_source_x) (R23.4, R23.12, R26.11 to R26.13, R32.8). One function for projectiles, Swings and (part E) detonations, so R26.24 and R26.25
; hold in every case. The result: HIT_NONE (the target is not active: nothing happens), HIT_DEFLECT (an Invulnerable_Flag, a Boss with the Boss_Vulnerable_Flag clear, or an Armor_Level above
; the Weapon's Armor_Piercing_Level: Health unchanged, no Hit_Reaction, deflect feedback), HIT_DAMAGE (Health reduced by the full damage, at least 0, and a Hit_Reaction), HIT_KILL (Health
; reached 0: no Hit_Reaction, the target is defeated). The caller destroys a hitting projectile in every case but HIT_NONE (R23.4, R23.37, R26.11, R26.12).
;
; Projectile hits (proj_hit_targets): after proj_update, each live Player projectile whose hitbox overlaps a target's hitbox (any pixel, R23.25) hits the lowest-indexed such target, deals the
; damage of the owning Weapon with the projectile's center as the Hit_Source, and is destroyed. A projectile that proj_update already destroyed (a solid Metatile, the lifetime, the Room
; edge) hits nothing. A projectile that defines a detonation also deals this direct hit until part E replaces it with the area damage (R23.6).
;
; Swing (swing_step, one call per frame after wpn_frame and the attack press): during the active frames the Melee_Hitbox is active. Its offset (the weapon row: width, height, s8 x and y) is from
; the center of the Player_Hitbox: facing right the box starts at center + offset and extends right and down by its size; facing left it is mirrored about the vertical line through the
; center (its right edge is the center minus the x offset). On the first active frame (the swing timer equals the active frames) every hit bit is cleared and the swing projectile, when the
; Weapon has one, is created (R23.36, spends nothing). Each active target that overlaps is hit once per Swing (its TF_SWUNG bit), with the center of the box as the Hit_Source; the box
; destroys nothing (R23.12). The first-active-frame test needs no state of its own.
;
; Scratch: ptr1, tmp1 to tmp4 of the cc65 runtime and pj_i, pj_a, pj_b of proj.s's zero page pool (no routine of either file runs inside the other), plus the 10 bytes of BSS below.
.export _apply_player_damage_to_target, _swing_step, _proj_hit_targets, _combat_frame
.export hit_slot, detonate_slot, homing_turn, any_target, bearing, cb_x0, cb_xs, cb_y0, cb_ys, cb_srcx, cb_view
.export _heading_dir                                ; the 64-step heading table (the Chaser of task 17.1 reuses it)
.import _wpn_row, _wpn_swing_phase, _wpn_swing_timer, _wpn_fire_id, _proj_spawn_swing, _proj_spawn, _proj_update, _wpn_frame, _wpn_try_fire, popa, pusha
.import _proj_kind, _proj_age, _proj_xlo, _proj_xhi, _proj_ylo, _proj_yhi, _proj_vx, _proj_vy, _proj_owner, _proj_head, _proj_tgt, choose_searcher, set_row, box_x, box_y
.import _ph_x, _ph_y, _ph_flags, _ph_hbx, _ph_hby, _ph_hbw, _ph_hbh
.import _tgt_flags, _tgt_xlo, _tgt_xhi, _tgt_ylo, _tgt_yhi, _tgt_w, _tgt_h, _tgt_armor, _tgt_health
.import _tgt_boss_vuln, _tgt_react, _tgt_deflect, _tgt_srclo, _tgt_srchi
.import _cam_x, _vcam_y
.importzp ptr1, ptr2, ptr3, tmp1, tmp2, tmp3, tmp4, pj_i, pj_a, pj_b, pj_f, pj_g, pj_ptr, pj_n
TGT_COUNT    = 5
PLAYER_SLOTS = 4
TF_ACTIVE    = $01
TF_SWUNG     = $02
TF_INVULN    = $04
TF_BOSS      = $08
TF_DEAD      = $10
HIT_NONE     = 0
HIT_DAMAGE   = 1
HIT_DEFLECT  = 2
HIT_KILL     = 3
C_ACTIVE     = 13                                   ; weapon row fields (weapons.py)
FACING_LEFT  = $02
SW_ACTIVE    = 2
WF_SHOT      = 1                                    ; weapon.h
R_SPEED      = 9                                    ; projectile_box_table row (proj.s)
R_TURN       = 13
R_RADIUS     = 15
RADIUS_SCREEN = 255
.segment "BSS"
cb_x0:   .res 2                                     ; the box of the attacker (a projectile hitbox or the Melee_Hitbox): its first pixel, x and y (16 bit, inclusive)
cb_y0:   .res 2
cb_xs:   .res 1                                     ; its extent minus 1 (last pixel minus first), at most 255
cb_ys:   .res 1
cb_srcx: .res 2                                     ; the Hit_Source x: the center pixel of the projectile (also a scratch of build_melee_box and of homing_turn)
cb_mask: .res 1                                     ; homing_turn: bit 16 of the best squared distance
cb_view: .res 1                                     ; the targets that overlap the Camera_View (bit t), computed by the first homing projectile of a proj_update; bit 7 set once valid
.segment "BANK0"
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
.macro ADDW w                                       ; w (16 bit) += A
    clc
    adc w
    sta w
    bcc :+
    inc w+1
:
.endmacro
; One axis of the overlap test, in 8 bit arithmetic: d = target first pixel - box first pixel (16 bit). The box covers 0 to asz after its first pixel, the target covers d to d + size - 1,
; so they overlap when 0 <= d <= asz, or when d < 0 and d + size - 1 >= 0 (then d is $FFxx and d.lo + size - 1 reaches 256). C set when they overlap. X = the target. Clobbers A, tmp1.
.macro AXIS a0, asz, blo, bhi, bsz
    lda blo,x
    sec
    sbc a0
    sta tmp1
    lda bhi,x
    sbc a0+1
    beq @pos
    cmp #$FF
    bne @miss
    lda bsz,x                                       ; d < 0: the target's last pixel must reach the box
    clc
    adc tmp1
    bcc @miss
    beq @miss                                       ; d.lo + size = 256 is d + size - 1 = -1: short by one pixel
    sec
    rts
@pos:
    lda tmp1
    cmp asz
    beq @ok
    bcs @miss
@ok:
    sec
    rts
@miss:
    clc
    rts
.endmacro
; The same test, inline, falling through when the extents overlap and jumping to `miss` when not (the x pass of proj_hit_targets runs it for every target of every projectile).
.macro AXIS_INLINE a0, asz, blo, bhi, bsz, miss
    lda blo,x
    sec
    sbc a0
    sta tmp1
    lda bhi,x
    sbc a0+1
    beq :+                                          ; d in 0 to 255
    cmp #$FF
    bne miss
    lda bsz,x
    clc
    adc tmp1
    bcc miss
    beq miss
    bcs :++                                         ; always: overlap
:   lda tmp1
    cmp asz
    beq :+
    bcs miss
:
.endmacro
ov_x:
    AXIS cb_x0, cb_xs, _tgt_xlo, _tgt_xhi, _tgt_w
ov_y:
    AXIS cb_y0, cb_ys, _tgt_ylo, _tgt_yhi, _tgt_h
; ---- apply_core: A = the Weapon id, X = the target, cb_srcx = the Hit_Source x. Result in A (HIT_*), X clobbered. Keeps pj_i and pj_a. Clobbers ptr1, tmp1 to tmp4, pj_b.
apply_core:
    stx pj_b
    jsr _wpn_row                                    ; ptr1 = the row
    ldy #1
    lda (ptr1),y
    sta tmp3                                        ; damage
    iny
    lda (ptr1),y
    sta tmp4                                        ; Armor_Piercing_Level
    ldx pj_b
    lda _tgt_flags,x
    lsr a                                           ; TF_ACTIVE
    bcc @none
    lda _tgt_flags,x
    and #TF_INVULN
    bne @deflect                                    ; R26.11
    lda _tgt_flags,x
    and #TF_BOSS
    beq @armor
    lda _tgt_boss_vuln                              ; R32.8: the Boss_Vulnerable_Flag clear
    beq @deflect
@armor:
    lda tmp4
    cmp _tgt_armor,x
    bcc @deflect                                    ; R26.12: the piercing level is below the Armor_Level
    lda _tgt_health,x                               ; R26.13, R26.25: the full damage, at least 0
    sec
    sbc tmp3
    bcs :+
    lda #0
:   sta _tgt_health,x
    beq @kill
    inc _tgt_react,x                                ; stand-in Hit_Reaction (task 10.2): count it and keep the Hit_Source
    lda cb_srcx
    sta _tgt_srclo,x
    lda cb_srcx+1
    sta _tgt_srchi,x
    lda #HIT_DAMAGE
    rts
@kill:                                              ; stand-in death (task 10.2): no Hit_Reaction (R26.10)
    lda _tgt_flags,x
    and #<~TF_ACTIVE
    ora #TF_DEAD
    sta _tgt_flags,x
    lda #HIT_KILL
    rts
@deflect:
    inc _tgt_deflect,x
    lda #HIT_DEFLECT
    rts
@none:
    lda #HIT_NONE
    rts
; ---- unsigned char apply_player_damage_to_target(unsigned char target, unsigned char weapon, unsigned int hit_source_x): the C entry of apply_core. A = HIT_*.
_apply_player_damage_to_target:
    sta cb_srcx
    stx cb_srcx+1
    jsr popa
    sta tmp3                                        ; the Weapon id (apply_core reloads tmp3 after the row lookup)
    jsr popa
    tax
    lda tmp3
    jsr apply_core
    ldx #0
    rts
; ---- any_target: A = 1 when some target is active, else 0. Clobbers X.
any_target:
    ldx #TGT_COUNT - 1
    lda #0
:   ora _tgt_flags,x
    dex
    bpl :-
    and #TF_ACTIVE
    rts
; ---- hit_slot: the hit test of the live Player slot pj_i (X is not used); pj_ptr = its row (set_row); pj_n = some target is active. The x extent of the hitbox is built first (box_x), the y extent only when a target
; overlaps on x (box_y). The x extents are tested against every active target first; the y extent only for the targets whose x extent overlaps. The lowest-indexed target that overlaps is hit: the damage
; of the owning Weapon with the projectile's center as the Hit_Source, or, when the projectile defines a detonation, the detonation replaces the hit (R23.6). The slot is then freed. C set: the
; slot was consumed. Clobbers everything but pj_i, pj_ptr, pj_n.
hit_slot:
    lda pj_n
    and #1
    bne :+
    clc
    rts
:   ldx pj_i
    jsr box_x
    ldx #0
@loop:
    lda _tgt_flags,x
    lsr a
    bcc @next
    AXIS_INLINE cb_x0, cb_xs, _tgt_xlo, _tgt_xhi, _tgt_w, @next
    bit pj_n                                        ; the x extents overlap: the y extent of the hitbox is built once, when the first target gets here
    bmi :+
    stx pj_a
    ldx pj_i
    jsr box_y
    ldx pj_a
:   jsr ov_y
    bcc @next
    stx pj_a                                        ; the lowest-indexed target that overlaps on both axes is hit
    ldy #R_RADIUS
    lda (pj_ptr),y
    bne @detonate
    ldx pj_i
    lda _proj_owner,x
    ldx pj_a
    jsr apply_core
    ldx pj_i
    lda #0
    sta _proj_kind,x                                ; a projectile that hits is destroyed (R23.4, R23.37)
    sec
    rts
@detonate:
    jsr detonate_slot
    sec
    rts
@next:
    inx
    cpx #TGT_COUNT
    bne @loop
    clc
    rts
; ---- void proj_hit_targets(void): the hit pass alone, over every live Player slot (proj_update runs the same hit_slot for each slot before its wall test; this entry is for tests and for a caller
; that moved the projectiles itself).
_proj_hit_targets:
    jsr any_target
    sta pj_n
    bne :+
    rts
:   lda #0
    sta pj_i
@slot:
    ldx pj_i
    lda _proj_kind,x
    beq @next
    jsr set_row
    lda #1
    sta pj_n                                        ; no hitbox axis built yet
    jsr hit_slot
@next:
    inc pj_i
    lda pj_i
    cmp #PLAYER_SLOTS
    bcc @slot
    rts
; ---- detonate_slot: the live Player slot pj_i detonates at its center (R23.6, R23.26, R23.38): the area damage of the owning Weapon to every active target whose hitbox overlaps the square of side
; 2 x radius Metatiles centered on the projectile, or, with the radius screen, the Camera_View (cam_x, vcam_y, 256 x 208 pixels). The square covers the pixels center - 16 x radius to
; center + 16 x radius - 1 (the convention of the hitbox: first pixel center - half the size). Each target has its own armor test, Invulnerable_Flag and Boss_Vulnerable_Flag (apply_core), with
; the center of the projectile as the Hit_Source; the Player takes no damage. The slot is freed. Needs pj_ptr = the row of the slot. Clobbers everything but pj_i, pj_ptr, pj_n.
detonate_slot:
    ldx pj_i
    lda _proj_xlo,x                                 ; the center pixel: x in cb_srcx, y in ptr3
    LSR4
    sta tmp1
    lda _proj_xhi,x
    ASL4
    ora tmp1
    sta cb_srcx
    lda _proj_xhi,x
    LSR4
    sta cb_srcx+1
    lda _proj_ylo,x
    LSR4
    sta tmp1
    lda _proj_yhi,x
    ASL4
    ora tmp1
    sta ptr3
    lda _proj_yhi,x
    LSR4
    sta ptr3+1
    ldy #R_RADIUS
    lda (pj_ptr),y
    cmp #RADIUS_SCREEN
    beq @screen
    ASL4                                            ; half the side: 16 x radius pixels
    sta tmp1
    asl a
    sec
    sbc #1
    sta cb_xs                                       ; the side minus 1
    sta cb_ys
    lda cb_srcx
    sec
    sbc tmp1
    sta cb_x0
    lda cb_srcx+1
    sbc #0
    sta cb_x0+1
    lda ptr3
    sec
    sbc tmp1
    sta cb_y0
    lda ptr3+1
    sbc #0
    sta cb_y0+1
    jmp @scan
@screen:
    lda _cam_x
    sta cb_x0
    lda _cam_x+1
    sta cb_x0+1
    lda _vcam_y
    sta cb_y0
    lda _vcam_y+1
    sta cb_y0+1
    lda #255
    sta cb_xs
    lda #207
    sta cb_ys
@scan:
    lda #0
    sta pj_a
@target:
    ldx pj_a
    lda _tgt_flags,x
    lsr a
    bcc @next                                       ; not active
    jsr ov_x
    bcc @next
    jsr ov_y
    bcc @next
    ldx pj_i
    lda _proj_owner,x
    ldx pj_a
    jsr apply_core
@next:
    inc pj_a
    lda pj_a
    cmp #TGT_COUNT
    bcc @target
    ldx pj_i
    lda #0
    sta _proj_kind,x
    rts
bit_t: .byte 1, 2, 4, 8, 16, 32, 64, 128
; ---- The Camera_View against a target (homing): the same axis test with the box cam_x, 256 wide, and vcam_y, 208 high.
k255: .byte 255
k207: .byte 207
ov_viewx:
    AXIS _cam_x, k255, _tgt_xlo, _tgt_xhi, _tgt_w
ov_viewy:
    AXIS _vcam_y, k207, _tgt_ylo, _tgt_yhi, _tgt_h
; ---- The 64-step circle (R23.24, R23.34; design 5.5). Step k is the angle k x 360 / 64 degrees counterclockwise from the right with y up: 0 right, 16 up, 32 left, 48 down.
; heading_dir[k] = round(127 x sin(k x 2 pi / 64)); the cosine is heading_dir[(k + 16) & 63]. atan_t[q] = round(atan(q / 32) x 64 / 2 pi), q = 0 to 31 (the angle of a vector whose short side is
; q / 32 of the long side, in steps; 0 to 8).
_heading_dir:
    .byte 0, 12, 25, 37, 49, 60, 71, 81, 90, 98, 106, 112, 117, 122, 125, 126
    .byte 127, 126, 125, 122, 117, 112, 106, 98, 90, 81, 71, 60, 49, 37, 25, 12
    .byte 0, <-12, <-25, <-37, <-49, <-60, <-71, <-81, <-90, <-98, <-106, <-112, <-117, <-122, <-125, <-126
    .byte <-127, <-126, <-125, <-122, <-117, <-112, <-106, <-98, <-90, <-81, <-71, <-60, <-49, <-37, <-25, <-12
atan_t:
    .byte 0, 0, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 4, 4, 4, 4
    .byte 5, 5, 5, 5, 6, 6, 6, 6, 7, 7, 7, 7, 7, 7, 8, 8
.macro NEG16 v                                      ; v (16 bit) = -v
    lda #0
    sec
    sbc v
    sta v
    lda #0
    sbc v+1
    sta v+1
.endmacro
.macro ABSCLAMP v, dst                              ; dst = min(|v|, 255)
    lda v+1
    bpl :+
    NEG16 v
:   lda v+1
    beq :+
    lda #255
    bne :++
:   lda v
:   sta dst
.endmacro
; ---- bearing: ptr1 = ex, ptr2 = ey (signed 16 bit, y up). A = the heading of the vector in steps (0 to 63), C clear; C set when both are 0. Both are scaled down together (by 2) until they fit
; a byte, then the angle in the first octant is the atan table at 5 bits of the ratio short / long, mirrored into the quadrant. Clobbers A, X, Y, ptr1, ptr2, tmp1 to tmp4.
bearing:
    lda #0
    sta tmp3
    lda ptr1+1
    bpl @xa
    lda #$80
    sta tmp3                                        ; bit 7: ex negative, bit 6: ey negative, bit 0: ex short (swapped)
    NEG16 ptr1
@xa:
    lda ptr2+1
    bpl @ya
    lda tmp3
    ora #$40
    sta tmp3
    NEG16 ptr2
@ya:
    lda ptr1+1
    ora ptr2+1
    beq @fits
    lsr ptr1+1
    ror ptr1
    lsr ptr2+1
    ror ptr2
    jmp @ya
@fits:
    lda ptr1
    ora ptr2
    bne @nz
    sec
    rts
@nz:
    lda ptr1
    cmp ptr2
    bcc @swap
    sta tmp2                                        ; long = |ex|
    lda ptr2
    sta tmp1
    jmp @div
@swap:
    lda ptr2
    sta tmp2
    lda ptr1
    sta tmp1
    lda tmp3
    ora #1
    sta tmp3
@div:
    lda #0
    sta tmp4
    lda tmp1
    ldy #5                                          ; 5 bits of short / long
@d:
    asl a
    bcs @one
    cmp tmp2
    bcc @zero
@one:
    sbc tmp2
    sec
    rol tmp4
    dey
    bne @d
    jmp @q
@zero:
    clc
    rol tmp4
    dey
    bne @d
@q:
    ldy tmp4
    lda atan_t,y
    sta tmp1
    lda tmp3
    lsr a
    bcc @ns
    lda #16                                         ; |ey| is the long side: 16 minus the angle from the vertical
    sec
    sbc tmp1
    sta tmp1
@ns:
    lda tmp3
    and #$C0
    beq @q1
    cmp #$80
    beq @q2
    cmp #$C0
    beq @q3
    lda #0                                          ; ex >= 0, ey < 0: 64 - angle
    sec
    sbc tmp1
    and #63
    clc
    rts
@q1:
    lda tmp1
    clc
    rts
@q2:
    lda #32
    sec
    sbc tmp1
    clc
    rts
@q3:
    lda tmp1
    clc
    adc #32
    and #63
    clc
    rts
; ---- mul8: A x tmp1 -> A (high byte) and tmp1 (low byte), both factors at most 127: the quarter-square rule a x b = (sq[a + b] - sq[|a - b|]) / 4 with the table of squares below. Clobbers X, Y, tmp2.
mul8:
    sta tmp2
    clc
    adc tmp1
    tax
    lda tmp2
    sec
    sbc tmp1
    bcs :+
    eor #$FF
    adc #1
:   tay
    lda sq_lo,x
    sec
    sbc sq_lo,y
    sta tmp1
    lda sq_hi,x
    sbc sq_hi,y
    lsr a
    ror tmp1
    lsr a
    ror tmp1
    rts
; The squares of 0 to 255 (16 bit): the distance ranking of homing and the quarter-square multiplication.
sq_lo:
    .byte 0, 1, 4, 9, 16, 25, 36, 49, 64, 81, 100, 121, 144, 169, 196, 225
    .byte 0, 33, 68, 105, 144, 185, 228, 17, 64, 113, 164, 217, 16, 73, 132, 193
    .byte 0, 65, 132, 201, 16, 89, 164, 241, 64, 145, 228, 57, 144, 233, 68, 161
    .byte 0, 97, 196, 41, 144, 249, 100, 209, 64, 177, 36, 153, 16, 137, 4, 129
    .byte 0, 129, 4, 137, 16, 153, 36, 177, 64, 209, 100, 249, 144, 41, 196, 97
    .byte 0, 161, 68, 233, 144, 57, 228, 145, 64, 241, 164, 89, 16, 201, 132, 65
    .byte 0, 193, 132, 73, 16, 217, 164, 113, 64, 17, 228, 185, 144, 105, 68, 33
    .byte 0, 225, 196, 169, 144, 121, 100, 81, 64, 49, 36, 25, 16, 9, 4, 1
    .byte 0, 1, 4, 9, 16, 25, 36, 49, 64, 81, 100, 121, 144, 169, 196, 225
    .byte 0, 33, 68, 105, 144, 185, 228, 17, 64, 113, 164, 217, 16, 73, 132, 193
    .byte 0, 65, 132, 201, 16, 89, 164, 241, 64, 145, 228, 57, 144, 233, 68, 161
    .byte 0, 97, 196, 41, 144, 249, 100, 209, 64, 177, 36, 153, 16, 137, 4, 129
    .byte 0, 129, 4, 137, 16, 153, 36, 177, 64, 209, 100, 249, 144, 41, 196, 97
    .byte 0, 161, 68, 233, 144, 57, 228, 145, 64, 241, 164, 89, 16, 201, 132, 65
    .byte 0, 193, 132, 73, 16, 217, 164, 113, 64, 17, 228, 185, 144, 105, 68, 33
    .byte 0, 225, 196, 169, 144, 121, 100, 81, 64, 49, 36, 25, 16, 9, 4, 1
sq_hi:
    .byte 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
    .byte 1, 1, 1, 1, 1, 1, 1, 2, 2, 2, 2, 2, 3, 3, 3, 3
    .byte 4, 4, 4, 4, 5, 5, 5, 5, 6, 6, 6, 7, 7, 7, 8, 8
    .byte 9, 9, 9, 10, 10, 10, 11, 11, 12, 12, 13, 13, 14, 14, 15, 15
    .byte 16, 16, 17, 17, 18, 18, 19, 19, 20, 20, 21, 21, 22, 23, 23, 24
    .byte 25, 25, 26, 26, 27, 28, 28, 29, 30, 30, 31, 32, 33, 33, 34, 35
    .byte 36, 36, 37, 38, 39, 39, 40, 41, 42, 43, 43, 44, 45, 46, 47, 48
    .byte 49, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63
    .byte 64, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74, 75, 76, 77, 78, 79
    .byte 81, 82, 83, 84, 85, 86, 87, 89, 90, 91, 92, 93, 95, 96, 97, 98
    .byte 100, 101, 102, 103, 105, 106, 107, 108, 110, 111, 112, 114, 115, 116, 118, 119
    .byte 121, 122, 123, 125, 126, 127, 129, 130, 132, 133, 135, 136, 138, 139, 141, 142
    .byte 144, 145, 147, 148, 150, 151, 153, 154, 156, 157, 159, 160, 162, 164, 165, 167
    .byte 169, 170, 172, 173, 175, 177, 178, 180, 182, 183, 185, 187, 189, 190, 192, 194
    .byte 196, 197, 199, 201, 203, 204, 206, 208, 210, 212, 213, 215, 217, 219, 221, 223
    .byte 225, 226, 228, 230, 232, 234, 236, 238, 240, 242, 244, 246, 248, 250, 252, 254
; ---- mulspeed: A = a signed factor (-127 to 127), pj_f = the speed (0 to 127). A = round(speed x factor / 127), signed. Clobbers X, Y, tmp1 to tmp4.
mulspeed:
    sta tmp3
    bpl @p
    eor #$FF
    clc
    adc #1
@p:
    ldy pj_f
    sty tmp1
    jsr mul8                                        ; A:tmp1 = the product p
    sta tmp2
    lda tmp1
    asl a
    lda tmp2
    rol a
    sta tmp4                                        ; p >> 7
    lda tmp1                                        ; p + (p >> 7) + 64 (divides by 127 instead of 128 to within the rounding)
    clc
    adc tmp4
    sta tmp1
    lda tmp2
    adc #0
    sta tmp2
    lda tmp1
    clc
    adc #64
    sta tmp1
    lda tmp2
    adc #0
    sta tmp2
    asl tmp1
    lda tmp2
    rol a                                           ; (sum) >> 7
    ldy tmp3
    bpl @done
    eor #$FF
    clc
    adc #1
@done:
    rts
; ---- set_vel: the velocity of the slot pj_i from the heading in pj_g and the speed of its row (R23.24; homing). Clobbers A, X, Y, pj_f, tmp1 to tmp4.
set_vel:
    ldy #R_SPEED
    lda (pj_ptr),y
    sta pj_f
    lda pj_g
    clc
    adc #16
    and #63
    tay
    lda _heading_dir,y                              ; cos
    jsr mulspeed
    ldx pj_i
    sta _proj_vx,x
    ldy pj_g
    lda _heading_dir,y                              ; -sin (the screen's y points down)
    eor #$FF
    clc
    adc #1
    jsr mulspeed
    ldx pj_i
    sta _proj_vy,x
    rts
; ---- view_mask: cb_view = bit 7 and, in bit t, whether the active target t overlaps the Camera_View (cam_x, vcam_y, 256 x 208). Clobbers A, X, tmp1.
view_mask:
    lda #0
    sta cb_view
    ldx #TGT_COUNT - 1
@t:
    asl cb_view
    lda _tgt_flags,x
    lsr a
    bcc @n
    jsr ov_viewx
    bcc @n
    jsr ov_viewy
    bcc @n
    inc cb_view
@n:
    dex
    bpl @t
    lda cb_view
    ora #$80
    sta cb_view
    rts
; ---- homing_turn: the live homing slot pj_i (pj_ptr = its row): on its first update (age 0) the heading is taken from the velocity; then it turns toward the center of the hitbox of the nearest active
; target that overlaps the Camera_View (nearest by distance between the centers, the lowest index on a tie, R23.34) by at most the turn rate of the row, the short way round, and the velocity is
; set from the new heading. With no target the heading is kept. Distances are ranked with each axis clamped to 255 pixels. One homing projectile a frame does this search (in turn over the live homing
; slots, choose_searcher, design 5.5; bit 7 of its _proj_tgt) and keeps the index in _proj_tgt; the others steer toward the target they found last, and drop it (keeping the heading) when it is
; not in cb_view any more (it died or left the view).
; Clobbers everything but pj_i, pj_ptr, pj_n.
homing_turn:
    ldx pj_i
    lda _proj_age,x
    bne @have
    lda _proj_vx,x                                  ; the first update: the heading of the velocity (ex = vx, ey = -vy)
    sta ptr1
    asl a
    lda #0
    bcc :+
    lda #$FF
:   sta ptr1+1
    lda _proj_vy,x
    asl a
    lda #0
    bcc :+
    lda #$FF
:   sta tmp1
    lda #0
    sec
    sbc _proj_vy,x
    sta ptr2
    lda #0
    sbc tmp1
    sta ptr2+1
    jsr bearing
    bcc :+
    lda #0
:   ldx pj_i
    sta _proj_head,x
    lda _proj_tgt,x
    ora #$7F
    sta _proj_tgt,x                                 ; no target found yet (bit 7, the last searcher, is kept)
@have:
    lda pj_n
    and #$20
    bne :+
    jsr choose_searcher                             ; the first homing projectile of this proj_update picks the one that searches
:   ldx pj_i
    lda _proj_xlo,x                                 ; the center pixel: x in cb_srcx, y in cb_y0
    LSR4
    sta tmp1
    lda _proj_xhi,x
    ASL4
    ora tmp1
    sta cb_srcx
    lda _proj_xhi,x
    LSR4
    sta cb_srcx+1
    lda _proj_ylo,x
    LSR4
    sta tmp1
    lda _proj_yhi,x
    ASL4
    ora tmp1
    sta cb_y0
    lda _proj_yhi,x
    LSR4
    sta cb_y0+1
    lda cb_view
    bmi :+
    jsr view_mask                                   ; once per proj_update: the targets that overlap the Camera_View
:   ldx pj_i
    ldy _proj_tgt,x
    bmi @search                                     ; bit 7: this one searches in this update
    cpy #$7F                                        ; not the searcher: the target found last, if it is still in the Camera_View
    bne :+
    rts
:   lda cb_view
    and bit_t,y
    bne :+
    lda #$7F
    sta _proj_tgt,x                                 ; gone or out of the view: the heading is kept until the next search
    rts
:   sty cb_xs
    jmp @steer
@search:
    lda cb_view
    sta cb_ys                                       ; a copy that is shifted out, target by target
    lda #0
    sta pj_f                                        ; the target being looked at
    sta pj_f+1                                      ; 1 once a best target is known: cb_xs its index, cb_mask:pj_g+1:pj_g its squared distance
@t:
    lsr cb_ys
    bcs :+
    jmp @nt
:   ldx pj_f
    lda _tgt_w,x                                    ; dx = the target's center x - ours
    lsr a
    clc
    adc _tgt_xlo,x
    sta ptr1
    lda _tgt_xhi,x
    adc #0
    sta ptr1+1
    lda ptr1
    sec
    sbc cb_srcx
    sta ptr1
    lda ptr1+1
    sbc cb_srcx+1
    sta ptr1+1
    lda _tgt_h,x                                    ; dy
    lsr a
    clc
    adc _tgt_ylo,x
    sta ptr2
    lda _tgt_yhi,x
    adc #0
    sta ptr2+1
    lda ptr2
    sec
    sbc cb_y0
    sta ptr2
    lda ptr2+1
    sbc cb_y0+1
    sta ptr2+1
    ABSCLAMP ptr1, ptr3
    ABSCLAMP ptr2, ptr3+1
    ldy ptr3
    lda sq_lo,y
    sta ptr1                                        ; dx squared
    lda sq_hi,y
    sta ptr1+1
    ldy ptr3+1
    lda sq_lo,y
    sta ptr2                                        ; dy squared
    lda sq_hi,y
    sta ptr2+1
    lda ptr1
    clc
    adc ptr2
    sta ptr1
    lda ptr1+1
    adc ptr2+1
    sta ptr1+1
    lda #0
    rol a
    sta tmp3                                        ; bit 16 of the sum
    lda pj_f+1
    beq @take
    lda tmp3
    cmp cb_mask
    bcc @take
    bne @nt
    lda ptr1+1
    cmp pj_g+1
    bcc @take
    bne @nt
    lda ptr1
    cmp pj_g
    bcc @take                                       ; strictly nearer: the lowest index keeps a tie
    jmp @nt
@take:
    lda ptr1
    sta pj_g
    lda ptr1+1
    sta pj_g+1
    lda tmp3
    sta cb_mask
    lda pj_f
    sta cb_xs
    lda #1
    sta pj_f+1
@nt:
    inc pj_f
    lda pj_f
    cmp #TGT_COUNT
    bcs :+
    jmp @t
:   ldx pj_i
    lda pj_f+1
    bne :+
    lda #$FF
    sta _proj_tgt,x
    rts                                             ; no target: the heading is kept
:   lda cb_xs
    ora #$80
    sta _proj_tgt,x
@steer:
    ldx cb_xs                                       ; ex = the best target's center x - ours, ey = ours - its center y
    lda _tgt_w,x
    lsr a
    clc
    adc _tgt_xlo,x
    sta ptr1
    lda _tgt_xhi,x
    adc #0
    sta ptr1+1
    lda ptr1
    sec
    sbc cb_srcx
    sta ptr1
    lda ptr1+1
    sbc cb_srcx+1
    sta ptr1+1
    lda _tgt_h,x
    lsr a
    clc
    adc _tgt_ylo,x
    sta ptr3
    lda _tgt_yhi,x
    adc #0
    sta ptr3+1
    lda cb_y0
    sec
    sbc ptr3
    sta ptr2
    lda cb_y0+1
    sbc ptr3+1
    sta ptr2+1
    jsr bearing
    bcc :+
    rts                                             ; the target is at our center: keep the heading
:   sta pj_f                                        ; the wanted heading
    ldx pj_i
    lda _proj_head,x
    sta pj_g
    lda pj_f
    sec
    sbc pj_g
    and #63
    bne :+
    rts                                             ; already on it
:   sta pj_f                                        ; the counterclockwise distance, 1 to 63
    ldy #R_TURN
    lda (pj_ptr),y
    sta tmp1
    lda pj_f
    cmp #33
    bcs @cw
    cmp tmp1
    bcc :+
    lda tmp1
:   clc
    adc pj_g
    and #63
    jmp @set
@cw:
    lda #64
    sec
    sbc pj_f
    cmp tmp1
    bcc :+
    lda tmp1
:   sta tmp2
    lda pj_g
    sec
    sbc tmp2
    and #63
@set:
    sta pj_g
    ldx pj_i
    sta _proj_head,x
    jmp set_vel
; ---- unsigned int combat_frame(unsigned char pad, unsigned char press): the whole combat frame of the main loop, in one call (design 3.1: one trampoline call per frame), once in each frame in which
; a Physics_Step ran (R23.30). The fixed order: wpn_frame (the timers and the Swing phases); when press is not 0 the attack press: wpn_try_fire(pad) and, for a shot, proj_spawn(wpn_fire_id, the
; Aim_Direction); swing_step (the Melee_Hitbox and the swing projectile); proj_update (every Player projectile: homing, move, targets, wall, fuse, lifetime, detonation). Returns what
; wpn_try_fire returned (WF_NONE with no press): the caller plays the Ammo_Warning sound on WF_WARNING (R23.14) and starts a utility on WF_UTILITY. SELECT (wpn_select) and proj_draw are the
; caller's own calls.
_combat_frame:
    pha
    jsr popa
    pha
    jsr _wpn_frame
    pla
    tay
    pla
    bne @press
    lda #0
    pha
    pha
    beq @swing
@press:
    tya
    jsr _wpn_try_fire
    pha                                             ; the result: the WF_* value, then the Aim_Direction on top
    txa
    pha
    tsx
    lda $0102,x
    cmp #WF_SHOT
    bne @swing
    lda _wpn_fire_id
    jsr pusha
    tsx
    lda $0101,x
    jsr _proj_spawn
@swing:
    jsr _swing_step
    jsr _proj_update
    pla
    tax
    pla
    rts
; ---- The Melee_Hitbox of the weapon row in ptr1: cb_x0, cb_xs, cb_y0, cb_ys, or the carry set when it lies entirely before the Room. Clobbers A, Y, tmp1 to tmp4.
; One axis: the box is [p0, p1] with p0 = cen + off, p1 = p0 + size - 1 (the vertical axis and facing right); mirrored (facing left): p1 = cen - off - 1, p0 = p1 - (size - 1), where cen is
; the center of the Player_Hitbox on the axis and off the s8 offset. The values are signed 16 bit (the Room is below 4,096 pixels): p1 < 0 is a miss, p0 < 0 is clamped to 0. p1 is held
; in cb_srcx while the axis is built, and the extent p1 - p0 is stored.
.macro SEXT_TMP2 v                                  ; tmp2 = $FF when the s8 v is negative, else 0
    lda v
    cmp #$80
    lda #0
    bcc :+
    lda #$FF
:   sta tmp2
.endmacro
.macro CLAMP p0, psz, miss                          ; with p1 in cb_srcx
    lda cb_srcx+1
    bpl :+
    jmp miss
:   lda p0+1
    bpl :+
    lda #0
    sta p0
    sta p0+1
:   lda cb_srcx
    sec
    sbc p0
    sta psz
.endmacro
build_melee_box:
    lda _ph_x+1                                     ; cx = x + hitbox offset + width / 2
    sta cb_x0
    lda _ph_x+2
    sta cb_x0+1
    lda _ph_hbx
    ADDW cb_x0
    lda _ph_hbw
    lsr a
    ADDW cb_x0
    lda _ph_y+1                                     ; cy
    sta cb_y0
    lda _ph_y+2
    sta cb_y0+1
    lda _ph_hby
    ADDW cb_y0
    lda _ph_hbh
    lsr a
    ADDW cb_y0
    ldy #9                                          ; the vertical axis: p0 = cy + oy, p1 = p0 + h - 1
    lda (ptr1),y
    sec
    sbc #1
    sta tmp4                                        ; h - 1
    ldy #11
    lda (ptr1),y
    sta tmp3
    SEXT_TMP2 tmp3
    lda cb_y0
    clc
    adc tmp3
    sta cb_y0
    lda cb_y0+1
    adc tmp2
    sta cb_y0+1
    lda cb_y0
    clc
    adc tmp4
    sta cb_srcx
    lda cb_y0+1
    adc #0
    sta cb_srcx+1
    CLAMP cb_y0, cb_ys, @miss
    ldy #8                                          ; the horizontal axis
    lda (ptr1),y
    sec
    sbc #1
    sta tmp4                                        ; w - 1
    ldy #10
    lda (ptr1),y
    sta tmp3
    SEXT_TMP2 tmp3
    lda _ph_flags
    and #FACING_LEFT
    bne @left
    lda cb_x0
    clc
    adc tmp3
    sta cb_x0
    lda cb_x0+1
    adc tmp2
    sta cb_x0+1
    lda cb_x0
    clc
    adc tmp4
    sta cb_srcx
    lda cb_x0+1
    adc #0
    sta cb_srcx+1
    jmp @xdone
@left:
    lda cb_x0
    sec
    sbc tmp3
    sta cb_srcx
    lda cb_x0+1
    sbc tmp2
    sta cb_srcx+1                                   ; cx - off
    lda cb_srcx
    sec
    sbc #1
    sta cb_srcx
    lda cb_srcx+1
    sbc #0
    sta cb_srcx+1                                   ; p1 = the last pixel
    lda cb_srcx
    sec
    sbc tmp4
    sta cb_x0
    lda cb_srcx+1
    sbc #0
    sta cb_x0+1
@xdone:
    CLAMP cb_x0, cb_xs, @miss
    clc
    rts
@miss:
    sec
    rts
; ---- void swing_step(void): the Melee_Hitbox of the Swing in progress (see the top of the file). Call once per frame after wpn_frame and the attack press.
_swing_step:
    lda _wpn_swing_phase
    cmp #SW_ACTIVE
    beq :+
    rts
:   lda _wpn_fire_id
    jsr _wpn_row                                    ; ptr1 = the row
    ldy #C_ACTIVE
    lda (ptr1),y
    cmp _wpn_swing_timer
    bne @box                                        ; not the first active frame
    ldx #TGT_COUNT - 1                              ; a new Swing: nobody is hit yet
:   lda _tgt_flags,x
    and #<~TF_SWUNG
    sta _tgt_flags,x
    dex
    bpl :-
    lda _wpn_fire_id                                ; the swing projectile of a hybrid Weapon, once (R23.36)
    jsr _proj_spawn_swing
    lda _wpn_fire_id
    jsr _wpn_row
@box:
    jsr build_melee_box
    bcc :+
    rts
:   lda #0
    sta pj_a
@target:
    ldx pj_a
    lda _tgt_flags,x
    and #TF_ACTIVE | TF_SWUNG
    cmp #TF_ACTIVE
    bne @nexttarget                                 ; not in play, or already hit by this Swing (R23.12, R23.19)
    jsr ov_x
    bcc @nexttarget
    jsr ov_y
    bcc @nexttarget
    lda _tgt_flags,x
    ora #TF_SWUNG
    sta _tgt_flags,x
    lda cb_xs                                       ; the Hit_Source: the center of the Melee_Hitbox, x0 + (width >> 1) = x0 + ((xs + 1) >> 1)
    clc
    adc #1
    lsr a
    clc
    adc cb_x0
    sta cb_srcx
    lda cb_x0+1
    adc #0
    sta cb_srcx+1
    lda _wpn_fire_id
    ldx pj_a
    jsr apply_core
@nexttarget:
    inc pj_a
    lda pj_a
    cmp #TGT_COUNT
    bcc @target
    rts
