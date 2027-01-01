; Targets, the shared damage function and the melee Swing (task 10.1 part D; R23.4, R23.11, R23.12, R23.19, R23.36, R23.37, R26.11 to R26.13, R26.24, R26.25, R32.8; design 5.5, 5.17).
; Built only with -D COMBAT (the combat test ROM of task 10.1); no other ROM links it. The C interface is in combat.h. Guide: docs/engineering-notes/task-10/10.1-weapons.md, part D.
;
; Code bank 0 with the Physics_Step, weapon.s and proj.s: plain jsr into them.
;
; The targets (task 10.2 part C) are the Enemy_Pool entries of enemy.h, read directly: no mirror. The hitbox of target t is built when it is tested (ld_x, ld_y: the origin of the pool entry plus the
; s8 offset of its enemy_table row, mirrored about the origin when it faces left, R3.15; the width and height of the row). A target can be hit while its Lifecycle_State is active, stunned or
; knocked_back (R31.12); the Armor_Level, Invulnerable_Flag, Health, Hit_Reaction and deflect sound come from the pool entry and its row. EF_SWUNG of enemy_flags is the hit-by-this-Swing bit
; (R23.12, R23.19) and EF_BOSS marks an Enemy that the Boss_Vulnerable_Flag (_tgt_boss_vuln, a stand-in of the Boss_Slot) guards (R32.8). Target index TGT_COUNT is reserved for the
; Boss_Slot (task 11.1).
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
; Scratch: ptr1, tmp1 to tmp4 of the cc65 runtime and pj_i, pj_a, pj_b of proj.s's zero page pool (no routine of either file runs inside the other), plus the 8 bytes of BSS below.
.export _apply_player_damage_to_target, _swing_step, _proj_hit_targets, _combat_frame
.export deflect_done, apply_hit_reaction            ; test hooks: the harness counts the deflected hits at deflect_done (pj_b = the target) and reads the Hit_Source (cb_srcx) at apply_hit_reaction
.export cache_alloc, cache_free
.export hit_slot, detonate_slot, any_target, cb_x0, cb_xs, cb_y0, cb_ys, cb_srcx
.ifdef SPLASH
.import sp_hit
.export sp_dmg, sp_dir                              ; task 30 part B2 (R62): test hooks
.endif
.ifdef WEAK
.import weak_hit                                    ; task 29 part C3 (R63): weak_a.s, code bank 8
.endif
.ifdef FREEZE
.export frz_try                                     ; task 29.2 part B: a symbol of the .lbl file: the build tests look for it (it exists only with -D FREEZE)
.endif
.export _enemy_row_lo, _enemy_row_hi                ; the row address table (enemy_a.s reads it too, task 10.2 part F1b)
.import _wpn_row, _wpn_swing_phase, _wpn_swing_timer, _wpn_fire_id, _proj_spawn_swing, _proj_spawn, _proj_update, _wpn_frame, _wpn_try_fire, popa, pusha
.import _proj_kind, _proj_age, _proj_xlo, _proj_xhi, _proj_ylo, _proj_yhi, _proj_vx, _proj_vy, _proj_owner, set_row, box_x, box_y
.import _grapple_entry, _ph_state
.import _ph_x, _ph_y, _ph_flags, _ph_hbx, _ph_hby, _ph_hbw, _ph_hbh
.ifdef GAME
.import _hit_stop                                   ; game.c: the frames of hit-stop left (2026-12)
HIT_STOP_FRAMES = 3
.endif
.import _enemy_astate, _enemy_table, _enemy_def, _enemy_state, _enemy_timer, _enemy_xl, _enemy_xyhi, _enemy_yl, _enemy_health, _enemy_flags, _enemy_hit
.import _enemy_pool_size, _enemy_pool_last
.ifdef FREEZE
.import _enemy_freeze_table, _enemy_frz_lo, _enemy_frz_hi
.endif
.import _enemy_on_hit, _call_bank, _audio_sfx_req, _audio_sfx_stream
.import _tgt_boss_vuln
.ifdef GAME_SOUNDS
.import gs_det, gs_hit_defl, gs_dmg, gs_kill, gs_bhit, gs_bkill     ; task 29.2 sounds (R46.13): sound.inc (fixed bank), each one a jsr or jmp that ends like the code it replaces
.export cb_wid                                      ; read by gs_dmg and gs_hit_defl
.endif
.include "hook_asm.inc"                             ; HOOK_ASM (task 13.6): empty without -D HOOKS
.ifdef ITEMS
.import _drop_roll
.endif
.ifdef BOSS
.import _boss_state, _boss_flags, _boss_health, _boss_bar_value, _boss_armor, _boss_def, _boss_x, _boss_y, _boss_hit, _boss_table, _boss_on_hit, _boss_reserve
BF_VULNERABLE = $01                                 ; boss.h
BF_SWUNG     = $02                                  ; hit by this Swing (boss_flags; cleared on the first active frame)
BR_DEFLECT   = 5
BR_HB_W      = 9                                    ; boss.h: the hitbox and the Hit_Reaction of the table row (task 11.2 part D)
BR_HB_H      = 10
BR_HIT_MODE  = 11
BR_HIT_FRAMES = 12
BRS_DIR      = 2                                    ; boss.h: the Boss's facing, and BRS_KBDIR the Knockback direction
BRS_KBDIR    = 14
.endif
.import _cam_x, _vcam_y
.ifndef GAME                                        ; task 14.1: the game ROM has no mt_pal_ram and no probe
.import _mt_pal_ram
.export _cp_map                                     ; test alias (task 10.2 part B): the probe's 16 x 6 Room map shares the 256 bytes of mt_pal_ram, which only a loaded Room uses (the combat ROM loads none)
_cp_map = _mt_pal_ram
.endif
.ifdef SPLASH
.import ph_damage, _ph_inv
.endif
.importzp ptr1, ptr2, ptr3, ptr4, tmp1, tmp2, tmp3, tmp4, pj_i, pj_a, pj_b, pj_f, pj_g, pj_ptr, pj_n, sp
; TGT_COUNT is the runtime pool size _enemy_pool_size (Max_Active_Enemies; enemy.c, fixed bank): a constant 5 here ran the loops past a smaller pool into the next array (task 10.8)
PLAYER_SLOTS = 4
EF_LEFT      = $01                                  ; enemy.h: enemy_flags
EF_KB_RIGHT  = $02
EF_SWUNG     = $04
EF_BOSS      = $10
EF_HIDDEN    = $40                                  ; task 29.2 (-D FIREBALL): a waiting Fireball
EF_FROZEN    = $80                                  ; task 29.2 part B (-D FREEZE): a frozen Enemy
ER_W         = 4                                    ; enemy.h: the enemy_table row
ER_H         = 5
ER_OX        = 6
ER_OY        = 7
ER_ARMOR     = 14
ER_INVULN    = 15
ER_REACT     = 16
ER_KB_FRAMES = 17
ER_STUN      = 20
ER_SOUND     = 21
ER_DYING     = 22
ER_ARCH      = 23
CACHE_SIZE   = 40                                   ; the hit pass cache: 5 targets x 8 bytes on the cc65 software stack (see cache_alloc)
LC_ACTIVE_S  = $40                                  ; Lifecycle_State << 5
LC_KNOCK_S   = $80
LC_STUN_S    = $60
LC_DYING_S   = $A0
HIT_NONE     = 0
HIT_DAMAGE   = 1
HIT_DEFLECT  = 2
HIT_KILL     = 3
C_ACTIVE     = 13                                   ; weapon row fields (weapons.py)
FACING_LEFT  = $02
SW_ACTIVE    = 2
WF_SHOT      = 1                                    ; weapon.h
WF_UTILITY   = 4
ST_GRAPPLING = 9                                    ; physics.s
R_SPEED      = 9                                    ; projectile_box_table row (proj.s)
R_TURN       = 13
R_RADIUS     = 15
R_MOTION     = 8
RADIUS_SCREEN = 255
.segment "BSS"
cb_x0:   .res 2                                     ; the box of the attacker (a projectile hitbox or the Melee_Hitbox): its first pixel, x and y (16 bit, inclusive)
cb_y0:   .res 2
cb_xs:   .res 1                                     ; its extent minus 1 (last pixel minus first), at most 255
cb_ys:   .res 1
cb_srcx: .res 2                                     ; the Hit_Source x: the center pixel of the projectile (also a scratch of build_melee_box)
.ifdef GAME_SOUNDS
cb_wid:  .res 1                                     ; task 29.2 sounds (R46.13): the Weapon id of the hit that apply_core is working on (for the Weapon's hit sound)
.endif
.ifdef SPLASH
sp_dmg:  .res 1                                     ; task 30 part B2 (R62): the damage that apply_core and apply_boss use instead of the Weapon's (0: the Weapon's); set per target by sp_set, 0 outside a detonation
sp_dir:  .res 1                                     ; the target that the detonating projectile hit directly, as the target index + 1 (0: none, a wall, the floor or the fuse); detonate_slot clears it
.endif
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
; One axis of the overlap test, in 8 bit arithmetic: d = the target's first pixel (tmp3, tmp4; ld_x or ld_y) - box first pixel (16 bit). The box covers 0 to asz after its first pixel, the
; target covers d to d + size - 1 (size in tmp2), so they overlap when 0 <= d <= asz, or when d < 0 and d + size - 1 >= 0 (then d is $FFxx and d.lo + size - 1 reaches 256). C set when they overlap.
; Clobbers A, tmp1.
.macro AXIS a0, asz
    lda tmp3
    sec
    sbc a0
    sta tmp1
    lda tmp4
    sbc a0+1
    beq @pos
    cmp #$FF
    bne @miss
    lda tmp2                                        ; d < 0: the target's last pixel must reach the box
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
.macro AXIS_INLINE a0, asz, miss
    lda tmp3
    sec
    sbc a0
    sta tmp1
    lda tmp4
    sbc a0+1
    beq :+                                          ; d in 0 to 255
    cmp #$FF
    bne miss
    lda tmp2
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
; The target seam (task 10.2 part C): the targets are the Enemy_Pool entries 0 to TGT_COUNT - 1 (enemy.h). Target index TGT_COUNT is reserved for the Boss_Slot (task 11.1 adds it to the
; loops, to TGT_LIVE and to ld_x and ld_y); until then EF_BOSS in enemy_flags marks a pool Enemy that the Boss_Vulnerable_Flag (_tgt_boss_vuln) guards (R32.8).
; TGT_LIVE: X = the target; C clear when a hit can land: the Lifecycle_State is active, stunned or knocked_back (R31.12, R31.15). Clobbers A.
.macro TGT_LIVE
    lda _enemy_state,x                              ; the state bits 7 to 5 are 2 to 4 exactly when state - $40 is below $60 (unsigned): no mask needed
    sec
    sbc #LC_ACTIVE_S
    cmp #$60
.ifdef FIREBALL
    bcs *+9                                         ; task 29.2: a waiting Fireball (EF_HIDDEN) is no target either: C set (no label here: it would end the @ scope of the caller)
    lda _enemy_flags,x                              ; (3 bytes)
    and #EF_HIDDEN                                  ; (2)
    cmp #EF_HIDDEN                                  ; (2)
.endif
.endmacro
; ROW_PTR: X = the target; ptr2 = its enemy_table row, from the row address table below. Clobbers A, Y.
.macro ROW_PTR
    ldy _enemy_def,x
    lda _enemy_row_lo,y
    sta ptr2
    lda _enemy_row_hi,y
    sta ptr2+1
.endmacro
; ld_x: X = the target; tmp3:tmp4 = the first pixel of its hitbox on x (16 bit, signed), tmp2 = the width. Facing right the box starts at the origin + the s8 offset; facing left it is
; mirrored about the origin: it starts at origin - offset - width (R3.15, enemy.h). Clobbers A, Y, ptr2, tmp2 to tmp4. X is kept.
ld_x:
    ROW_PTR
    ldy #ER_W
    lda (ptr2),y
    sta tmp2
    ldy #ER_OX
    lda (ptr2),y
    sta tmp3                                        ; the s8 offset
    lda _enemy_xyhi,x
    and #15
    sta tmp4                                        ; the origin's high byte
    lda _enemy_flags,x
    lsr a                                           ; C = EF_LEFT
    bcs @left
    lda tmp3
    bpl :+
    dec tmp4                                        ; a negative offset: its high byte is $FF
:   clc
    adc _enemy_xl,x
    sta tmp3
    bcc :+
    inc tmp4
:   rts
@left:                                              ; origin - offset - width
    lda tmp3
    bpl :+
    inc tmp4                                        ; minus a negative offset: plus 256 - its low byte below
:   lda _enemy_xl,x
    sec
    sbc tmp3
    bcs :+
    dec tmp4
:   sec
    sbc tmp2
    sta tmp3
    bcs :+
    dec tmp4
:   rts
; ld_y: the same on y: tmp3:tmp4 = the first pixel of the hitbox, tmp2 = the height (no mirror). Clobbers A, Y, ptr2, tmp2 to tmp4. X is kept.
ld_y:
    ROW_PTR
    ldy #ER_H
    lda (ptr2),y
    sta tmp2
    lda _enemy_xyhi,x
    LSR4
    sta tmp4
    ldy #ER_OY
    lda (ptr2),y
    bpl :+
    dec tmp4
:   clc
    adc _enemy_yl,x
    sta tmp3
    bcc :+
    inc tmp4
:   rts
; The address of each enemy_table row (MAX_ENEMY_DEFS = 32 rows of limits.py): enemy_row_lo/hi[d] = enemy_table + 1 + 24 x d, in the fixed bank.
.segment "FIXTBL"
_enemy_row_lo:
.repeat 32, I
    .byte <(_enemy_table + 1 + 24 * I)
.endrepeat
_enemy_row_hi:
.repeat 32, I
    .byte >(_enemy_table + 1 + 24 * I)
.endrepeat
.segment "BANK0"
ov_x:
    jsr ld_x
    AXIS cb_x0, cb_xs
ov_y:
    jsr ld_y
    AXIS cb_y0, cb_ys
; ---- The target box cache of a hit pass (task 10.2 part F). The hit tests of one pass (a Swing, the projectiles of one proj_update, one detonation) build the hitbox of an Enemy once and reuse it for
; every projectile. The cache is a 40 byte frame on the cc65 software stack (cache_alloc, cache_free: no Engine RAM; the harness checks the stack depth), 8 bytes a target: 0, 1 the first pixel
; of the hitbox on x (16 bit), 2 its width, 3, 4 the first pixel on y, 5 its height, 6 the state: 0 not built, 1 x built, 2 x and y built, $80 out of play (not active, stunned or knocked_back when
; the entry was built, or defeated by a hit of this pass). The x part is built the first time a test needs the target, the y part the first time its x extent overlaps. The pool does not change
; during a pass but by hits: a Hit_Reaction moves nothing in this frame (the Knockback is enemy_frame's) and a kill sets the state $80 (after_hit).
cbase_x: .byte 0, 8, 16, 24, 32
cbase_y: .byte 3, 11, 19, 27, 35
cbase_s: .byte 6, 14, 22, 30, 38
; cache_alloc: sp -= CACHE_SIZE and every target not built. Clobbers A, Y.
cache_alloc:
    lda sp
    sec
    sbc #CACHE_SIZE
    sta sp
    bcs :+
    dec sp+1
:   lda #0
    ldy #6
    sta (sp),y
    ldy #14
    sta (sp),y
    ldy #22
    sta (sp),y
    ldy #30
    sta (sp),y
    ldy #38
    sta (sp),y
    rts
; cache_free: sp += CACHE_SIZE. Clobbers A.
cache_free:
    lda sp
    clc
    adc #CACHE_SIZE
    sta sp
    bcc :+
    inc sp+1
:   rts
; build_x: X = a target whose state byte is 0. C set: it is out of play (state $80). C clear: its x extent is stored (state 1). Keeps X. Clobbers A, Y, ptr2, tmp2 to tmp4.
build_x:
    TGT_LIVE
    bcs @dead
    jsr ld_x
    ldy cbase_x,x
    lda tmp3
    sta (sp),y
    iny
    lda tmp4
    sta (sp),y
    iny
    lda tmp2
    sta (sp),y
    ldy cbase_s,x
    lda #1
    sta (sp),y
    clc
    rts
@dead:
    ldy cbase_s,x
    lda #$80
    sta (sp),y
    rts                                             ; C is set
; build_y: X = a target of state 1. Stores its y extent (state 2). Keeps X. Clobbers A, Y, ptr2, tmp2 to tmp4.
build_y:
    jsr ld_y
    ldy cbase_y,x
    lda tmp3
    sta (sp),y
    iny
    lda tmp4
    sta (sp),y
    iny
    lda tmp2
    sta (sp),y
    ldy cbase_s,x
    lda #2
    sta (sp),y
    rts
; One axis of the overlap test against the cache: the entry of target X at `base` (cbase_x or cbase_y) is tested against the box a0 (16 bit first pixel) and asz (its extent minus 1).
; Falls through when they overlap and jumps to `miss` when not. The same arithmetic as AXIS_INLINE. Clobbers A, Y, tmp1.
.macro CBOX base, a0, asz, miss
    ldy base,x
    lda (sp),y
    sec
    sbc a0
    sta tmp1
    iny
    lda (sp),y
    sbc a0+1
    beq :+                                          ; d in 0 to 255
    cmp #$FF
    bne miss
    iny
    lda (sp),y                                      ; d < 0: the target's last pixel must reach the box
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
.ifdef STUN
.segment "CODE"                                     ; task 29.2 spell 4 (R64): in the $C000 code area, because code bank 0 is 98 percent full; the callers are in code bank 0 (apply_core, proj_spawn)
; stun_side: the amount that proj_spawn adds to the start x of a forward shot, which starts at the Player_Hitbox x + offset (its left edge): the width when the Player faces right and 0 facing left, the front
; edge. A burst projectile (motion 2, R64.2) starts at the horizontal center instead, half the width, whichever way the Player faces, so that the Player is at the center of the area. pj_ptr = the
; projectile_table entry. Clobbers A, Y.
.export stun_side
stun_side:
    ldy #0                                          ; E_MOTION
    lda (pj_ptr),y
    cmp #2                                          ; MOTION_BURST
    bne @front
    lda _ph_hbw
    lsr a
    rts
@front:
    lda _ph_flags
    and #2                                          ; FACING_LEFT
    bne @left
    lda _ph_hbw
    rts
@left:
    lda #0
    rts
; stun_try: apply_core's seam for a live pool Enemy (R64.3), X = the target, ptr1 = the Weapon's row, tmp3 = the damage. With -D FREEZE the freezing hit goes first (frz_try). A ranged Weapon with `stuns`
; (row byte 9, the frames; a melee row holds its height there, so the kind is read first) stuns an Enemy whose Hit_Reaction is not none (enemy row ER_REACT) and that is not frozen: active or stunned becomes
; stunned for exactly that many frames (restarting a stun that runs). A knocked_back Enemy is left alone. A Weapon with damage 0 ends the hit here (C set, A = HIT_DEFLECT, no sound);
; otherwise C clear and the damage goes on as usual (the Enemy is stunned already, so apply_hit_reaction starts nothing). Keeps X, ptr1. Clobbers A, Y, tmp1, ptr2.
.export stun_try                                    ; a symbol of the .lbl file: the build tests look for it
stun_try:
.ifdef FREEZE
    jsr frz_try
    bcc :+
    rts
:
.endif
    ldy #0
    lda (ptr1),y
    bne @no
    ldy #9
    lda (ptr1),y
    beq @no
    sta tmp1                                        ; the stun frames
    ROW_PTR
    ldy #ER_INVULN
    lda (ptr2),y
    bne @none                                       ; an invulnerable Enemy (the lava fireball, R61.4) is part of the Room: not stunned
    ldy #ER_REACT
    lda (ptr2),y
    beq @none                                       ; Hit_Reaction none: not stunned
    lda _enemy_flags,x
    and #EF_FROZEN
    bne @none
    lda _enemy_state,x
    and #$E0
    cmp #LC_ACTIVE_S
    beq @set
    cmp #LC_STUN_S
    bne @none                                       ; knocked_back: unchanged
@set:
    lda tmp1
    sta _enemy_hit,x
    lda #$FF                                        ; the spell-stun mark: enemy_timer is unused while stunned (spawning and dying only); enemy_a.s knock gives such a stun no Knockback motion, so the Enemy stays in place
    sta _enemy_timer,x
    lda _enemy_state,x
    and #$1F
    ora #LC_STUN_S
    sta _enemy_state,x
@none:
    lda tmp3
    bne @no                                         ; damage above 0: it goes on as usual
    lda #HIT_DEFLECT
    sec
    rts
@no:
    clc
    rts
.ifdef BOSS
; stun_boss: apply_core's seam for the Boss_Slot (R64.4), ptr1 = the Weapon's row, tmp3 = the damage, tmp4 = the piercing level, X = the target. A ranged Weapon with `stuns` and `stuns_bosses` (bit 0 of
; row byte 10) stuns an active Boss for the stun frames (boss_hit, state stunned). A Weapon with `stuns` and damage 0 ends the hit here (A = HIT_NONE: a Boss takes no stun and no damage from it
; otherwise); every other hit goes on to apply_boss_t as before. Keeps X.
.export stun_boss
stun_boss:
    ldy #0
    lda (ptr1),y
    bne @go
    ldy #9
    lda (ptr1),y
    beq @go
    sta tmp1
    ldy #10
    lda (ptr1),y
    and #1
    beq @damage                                     ; stuns Enemies only
    lda _boss_state
    and #$E0
    cmp #LC_ACTIVE_S
    bne @damage
    lda tmp1
    sta _boss_hit
    lda _boss_state
    and #$1F
    ora #LC_STUN_S
    sta _boss_state
@damage:
    lda tmp3
    bne @go
    lda #HIT_NONE
    rts
@go:
    jmp apply_boss_t
.endif
.segment "BANK0"
.endif
.ifdef WEAK
.segment "CODE"                                     ; task 29 part C4: the game ROM with weak walls: code bank 0 is 98 percent full, so cov_x, cov_y and the weak_hit call go to the $C000 code area
.endif                                              ; (their only callers are in code bank 0, so its build_x, build_y and cbase tables are mapped when they run)
; cov_x, cov_y: X = the target; C set when it is in play and its extent on the axis overlaps the box (cb_x0, cb_xs or cb_y0, cb_ys). cov_y needs the target's x extent built (state 1 or 2).
; Clobbers A, Y, ptr2, tmp1 to tmp4. Keep X.
cov_x:
    ldy cbase_s,x
    lda (sp),y
    bmi cov_no
    bne :+
    jsr build_x
    bcs cov_no
:   CBOX cbase_x, cb_x0, cb_xs, cov_no
    sec
    rts
cov_y:
    ldy cbase_s,x
    lda (sp),y
    cmp #2
    beq :+
    jsr build_y
:   CBOX cbase_y, cb_y0, cb_ys, cov_no
    sec
    rts
cov_no:
    clc
    rts
.ifdef WEAK
; weak_call: weak_hit of weak_a.s (code bank 8) for the Weapon of projectile pj_i (task 29 part C3, R63); called from detonate_slot. Clobbers A, X, Y and the scratch of weak_hit and _call_bank.
weak_call:
    ldx pj_i
    lda _proj_owner,x
    ldx #8
    stx tmp4
    ldx #<weak_hit
    stx ptr4
    ldx #>weak_hit
    stx ptr4+1
    ldx #0
    jmp _call_bank
.segment "BANK0"
.endif
.ifdef HOOKS
; hk_enemy_defeated (task 13.6): enemy_defeated(slot, Archetype index) of the Enemy pj_b that was just killed (slot < the pool size, bit 7 of the Archetype index clear; the Boss gives the Boss_Slot and bit 7 set, boss.c). Before the drop's
; item_collected, which comes when the Player takes the drop. Clobbers A, X, Y, tmp1, the C scratch of the hook call; apply_core's caller keeps pj_i and pj_a, which the hook does not touch.
hk_enemy_defeated:
    ldx pj_b
    lda _enemy_def,x
    sta tmp1
    HOOK_ASM 4, pj_b, tmp1
    rts
.ifdef BOSS
; hk_boss_defeated (task 14.1): enemy_defeated(Boss_Slot, 0x80 | Boss id) at the Boss's killing hit, from apply_boss @kill; the Boss_Slot is the index after the pool. Before the reward's item_collected (boss_defeat creates the reward later).
; Every caller of apply_boss reloads pj_i. Clobbers A, X, Y, tmp1, the C scratch of the hook call.
hk_boss_defeated:
    lda _boss_def
    ora #$80
    sta tmp1
    HOOK_ASM 4, _enemy_pool_size, tmp1
    rts
.endif
.endif
; after_hit: A = the result of apply_core for the target pj_a. A defeated target is out of play for the rest of the pass. Clobbers X, Y; keeps A.
after_hit:
    cmp #HIT_KILL
    bne :+
    ldx pj_a
    ldy cbase_s,x
    lda #$80
    sta (sp),y
    lda #HIT_KILL
:   rts
; ---- apply_core: A = the Weapon id, X = the target, cb_srcx = the Hit_Source x. Result in A (HIT_*), X clobbered. Keeps pj_i and pj_a. Clobbers ptr1, ptr2, ptr4, tmp1 to tmp4, sreg, pj_b (the
; on-hit function of the Archetype is C code of bank 4 and runs last, through the bank trampoline).
apply_core:
.ifdef GAME_SOUNDS
    sta cb_wid
.endif
    stx pj_b
    jsr _wpn_row                                    ; ptr1 = the row
    ldy #1
    lda (ptr1),y
    sta tmp3                                        ; damage
.ifdef SPLASH
    lda sp_dmg
    beq :+
    sta tmp3                                        ; R62: the splash damage of a detonation for a target that was not hit directly
:
.endif
    iny
    lda (ptr1),y
    sta tmp4                                        ; Armor_Piercing_Level
    ldx pj_b
.ifdef BOSS
    cpx _enemy_pool_size                            ; target TGT_BOSS: the Boss_Slot
    bcc :+
.ifdef STUN
    jmp stun_boss                                   ; task 29.2 spell 4 (R64.4): the stun of a Boss, then apply_boss_t
.else
    jmp apply_boss_t
.endif
:
.endif
    TGT_LIVE
    bcs @none                                       ; R31.12: spawning, dying and free entries take no damage
.if .defined(FREEZE) .or .defined(STUN)
.ifdef STUN
    jsr stun_try                                    ; task 29.2 spell 4 (R64.3): frz_try first (with -D FREEZE), then the stun of a Weapon with `stuns`; C set = the hit ends here (A = HIT_DEFLECT)
.else
    jsr frz_try                                     ; task 29.2 part B (R60.2, R60.6): C set = a freezing hit: no damage, A = HIT_DEFLECT (hit_slot destroys the projectile in every case)
.endif
    bcc :+
.ifdef GAME_SOUNDS
    jmp gs_hit_defl                                 ; task 29.2 sounds: the Weapon's hit sound for a freezing or stunning hit (none: silence); A = HIT_DEFLECT, rts
.else
    rts
.endif
:
.endif
    ROW_PTR                                         ; ptr2 = the Enemy's row (kept to the end)
    ldy #ER_INVULN
    lda (ptr2),y
    bne @deflect                                    ; R26.11
    lda _enemy_flags,x
    and #EF_BOSS
    beq @armor
.ifdef BOSS
    lda _boss_flags                                 ; the Boss_Slot's bit replaces the stand-in
    and #BF_VULNERABLE
.else
    lda _tgt_boss_vuln                              ; R32.8: the Boss_Vulnerable_Flag clear
.endif
    beq @deflect
@armor:
    ldy #ER_ARMOR
    lda tmp4
    cmp (ptr2),y
    bcc @deflect                                    ; R26.12: the piercing level is below the Armor_Level
    lda _enemy_health,x                             ; R26.13, R26.25: the full damage, at least 0
    sec
    sbc tmp3
    bcs :+
    lda #0
:   sta _enemy_health,x
    beq @kill
.ifdef GAME
    ldy #HIT_STOP_FRAMES                            ; 2026-12: a damaging hit that does not kill holds the game for a few frames (game.c game_run skips game_play while hit_stop runs); a kill
    sty _hit_stop                                   ; has no hit-stop and no flash (the dying Enemy plays its death Animation, the user's order)
.endif
    jsr apply_hit_reaction                          ; R26.3 to R26.9, R31.8, R31.10
.ifdef GAME_SOUNDS
    jmp gs_dmg                                      ; task 29.2 sounds: the Weapon's hit sound, else the event enemy_hit; A = HIT_DAMAGE, rts
.else
    lda #HIT_DAMAGE
    rts
.endif
@kill:                                              ; R26.10, R31.11: dying with no Hit_Reaction and no on-hit call
    ldy #ER_DYING
    lda (ptr2),y
    bne :+
    lda #1
:   sta _enemy_timer,x
    lda #0
    sta _enemy_hit,x
    lda _enemy_state,x
    and #$1F
    ora #LC_DYING_S
    sta _enemy_state,x
.ifdef ITEMS
    txa                                             ; task 11.3 part E (R42.1, R42.21): drop_roll(entry), item.c in bank 6, through the bank trampoline; the clobbers of the on-hit call
    ldx #0
    ldy #6
    sty tmp4
    ldy #<_drop_roll
    sty ptr4
    ldy #>_drop_roll
    sty ptr4+1
    jsr _call_bank
.endif
.ifdef HOOKS
    jsr hk_enemy_defeated                           ; task 13.6: enemy_defeated for an Enemy (the Boss fires from boss_defeat); a subroutine so that the branches over @kill stay in range
.endif
.ifdef GAME_SOUNDS
    jmp gs_kill                                     ; task 29.2 sounds: the event enemy_death; A = HIT_KILL, rts
.else
    lda #HIT_KILL
    rts
.endif
@none:
    lda #HIT_NONE
    rts
@deflect:                                           ; R26.11, R26.12: nothing changes but the deflect sound request, when the Enemy defines one ($FF in the row is none)
    ldy #ER_SOUND
    lda (ptr2),y
    cmp #$FF
    beq deflect_done
    clc
    adc #1                                          ; the effect index + 1
    sta _audio_sfx_req
    lda #0
    sta _audio_sfx_stream
deflect_done:
    lda #HIT_DEFLECT
    rts
.ifdef FREEZE
; ---- frz_try (task 29.2 part B; R60.2, R60.6): X = the live target (a pool Enemy), ptr1 = the Weapon's row. A ranged Weapon with `freezes` (row byte 8; a melee row holds its width there, so the kind is read first) that
; hits an Enemy with a `freeze` entry (bit 7 of byte 1 of its enemy_freeze_table entry) sets EF_FROZEN and the time (the entry's low byte and bits 0 to 3 of byte 1: seconds x 60 frames), deals no damage and answers
; C set with A = HIT_DEFLECT without the deflect sound. An Enemy that is frozen already is not frozen again: C clear, and the hit deals its damage as usual. C clear: nothing happened (the damage goes on as usual). Keeps X, ptr1. Clobbers A, Y, tmp1.
frz_try:
    ldy #0
    lda (ptr1),y
    bne @no                                         ; not ranged
    ldy #8
    lda (ptr1),y
    beq @no
    lda _enemy_def,x
    asl a
    tay
    lda _enemy_freeze_table+1,y
    bpl @no                                         ; no `freeze` entry: the damage as usual
    lda _enemy_flags,x
    bmi @no                                         ; frozen already (EF_FROZEN is bit 7): the hit deals its damage as usual and the freeze runs on (the mage game, 2026-12: the first hit only freezes)
    lda _enemy_freeze_table+1,y
    and #$0F
    sta _enemy_frz_hi,x
    lda _enemy_freeze_table,y
    sta _enemy_frz_lo,x
    lda _enemy_flags,x
    ora #EF_FROZEN
    sta _enemy_flags,x
    lda #HIT_DEFLECT
    sec
    rts
@no:
    clc
    rts
.endif
; ---- apply_hit_reaction: X = the target (it survived a damaging hit), ptr2 = its row, cb_srcx = the Hit_Source x. Applies the Hit_Reaction (R26.3, R26.5, R26.7, R26.8), then calls the Archetype's
; on-hit function once (R31.8). Only an active Enemy starts a reaction: a stunned or knocked_back one keeps its running Stun or Knockback (R26.9, R31.10) but still takes the hook. The Lifecycle_State and
; enemy_hit (the frames of the reaction left) are set; the Behavior_State is kept. A Hit_Reaction of both is the lifecycle state stunned for the whole stun duration (lifecycle.md): the
; Knockback moves the Enemy during the first ER_KB_FRAMES of them (R26.8: Knockback first, the suspension lasts exactly the stun duration; enemy.c). Clobbers A, Y, ptr1, ptr4, tmp1 to tmp4, sreg.
apply_hit_reaction:
    lda _enemy_state,x
    and #$E0
    cmp #LC_ACTIVE_S
    beq :+
    jmp @hook                                       ; R26.9: no restart, no extension
:   ldy #ER_REACT
    lda (ptr2),y
    bne :+
    jmp @hook                                       ; none
:
    cmp #2
    beq @stun
    ldy #ER_KB_FRAMES
    lda (ptr2),y
    beq @nokb                                       ; a Knockback of 0 frames applies none
    sta _enemy_hit,x                                ; kind 1: knocked_back for the Knockback frames
    lda #LC_KNOCK_S
    sta tmp1
    ldy #ER_REACT
    lda (ptr2),y
    cmp #3
    bne :+
    ldy #ER_STUN
    lda (ptr2),y                                    ; kind 3: stunned for the stun duration (lifecycle.md), the Knockback moves it in the first frames
    sta _enemy_hit,x
    lda #LC_STUN_S
    sta tmp1
:   lda _enemy_state,x
    and #$1F
    ora tmp1
    sta _enemy_state,x
    jsr ld_x                                        ; the direction: away from the Hit_Source, from the center of the hitbox (R26.3)
    lda tmp2
    lsr a
    clc
    adc tmp3
    sta tmp3
    lda tmp4
    adc #0
    sta tmp4
    lda tmp3
    sec
    sbc cb_srcx
    sta tmp1
    lda tmp4
    sbc cb_srcx+1
    bmi @kbleft
    ora tmp1
    bne @kbright
    lda _enemy_flags,x                              ; equal centers: to the right when the Enemy faces left, else to the left
    and #EF_LEFT
    beq @kbleft
@kbright:
    lda _enemy_flags,x
    ora #EF_KB_RIGHT
    bne @kbstore
@kbleft:
    lda _enemy_flags,x
    and #<~EF_KB_RIGHT
@kbstore:
    sta _enemy_flags,x
    jmp @hook
@nokb:
    ldy #ER_REACT
    lda (ptr2),y
    cmp #3
    bne @hook                                       ; kind 1 with no frames: no reaction
@stun:
    ldy #ER_STUN
    lda (ptr2),y
    beq @hook
    sta _enemy_hit,x
    lda _enemy_state,x
    and #$1F
    ora #LC_STUN_S
    sta _enemy_state,x
@hook:
    ldy #ER_ARCH
    lda (ptr2),y
    bne @call
    txa                                             ; the test Archetype NONE (index 0): the on-hit function only counts (enemy.c), done here with no banked call
    asl a
    asl a
    asl a
    tax
    inc _enemy_astate,x
    rts
@call:
    txa
    ldx #0
    ldy #4
    sty tmp4                                        ; what the C compiler emits for a wrapped call (enemy.h: bank 4)
    ldy #<_enemy_on_hit
    sty ptr4
    ldy #>_enemy_on_hit
    sty ptr4+1
    jmp _call_bank                                  ; returns to the caller of apply_hit_reaction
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
    ldx _enemy_pool_last
:   TGT_LIVE
    bcc @yes
    dex
    bpl :-
.ifdef BOSS
    lda _boss_state
    sec
    sbc #LC_ACTIVE_S
    cmp #$60
    bcs :+
    lda #1
    rts
:
.endif
    lda #0
    rts
@yes:
    lda #1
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
    ldy cbase_s,x
    lda (sp),y
    bmi @next                                       ; out of play
    bne :+
    jsr build_x                                     ; not built yet
    bcs @next
:   CBOX cbase_x, cb_x0, cb_xs, @next
    bit pj_n                                        ; the x extents overlap: the y extent of the hitbox is built once, when the first target gets here
    bmi :+
    stx pj_a
    ldx pj_i
    jsr box_y
    ldx pj_a
:   jsr cov_y
    bcc @next
    stx pj_a                                        ; the lowest-indexed target that overlaps on both axes is hit
.ifdef SPLASH
    inx
    stx sp_dir                                      ; R62: the direct target of a detonation
.endif
    ldy #R_RADIUS
    lda (pj_ptr),y
    bne @detonate
    ldx pj_i
    lda _proj_owner,x
    ldx pj_a
    jsr apply_core
    jsr after_hit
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
    cpx _enemy_pool_size
    bne @loop
.ifdef BOSS
    jmp boss_hit_slot
.else
    clc
    rts
.endif
; ---- void proj_hit_targets(void): the hit pass alone, over every live Player slot (proj_update runs the same hit_slot for each slot before its wall test; this entry is for tests and for a caller
; that moved the projectiles itself).
_proj_hit_targets:
    jsr any_target
    sta pj_n
    bne :+
    rts
:   jsr cache_alloc
    lda #0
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
    jmp cache_free
; ---- detonate_slot: the live Player slot pj_i detonates at its center (R23.6, R23.26, R23.38): the area damage of the owning Weapon to every active target whose hitbox overlaps the square of side
; 2 x radius Metatiles centered on the projectile, or, with the radius screen, the Camera_View (cam_x, vcam_y, 256 x 192 pixels). The square covers the pixels center - 16 x radius to
; center + 16 x radius - 1 (the convention of the hitbox: first pixel center - half the size). Each target has its own armor test, Invulnerable_Flag and Boss_Vulnerable_Flag (apply_core), with
; the center of the projectile as the Hit_Source; the Player takes no damage. The slot is freed. Needs pj_ptr = the row of the slot. Clobbers everything but pj_i, pj_ptr, pj_n.
detonate_slot:
.ifdef GAME_SOUNDS
    jsr gs_det                                      ; task 29.2 sounds: the hit sound of the Weapon of slot pj_i once for the detonation (an explosion on a wall too); none for a Weapon without one
.endif
    lda pj_n
    and #1
    bne :+
.ifdef SPLASH
    ldy #R_MOTION                                   ; R62: no target in play, but a projectile that hurts the Player goes on
    lda (pj_ptr),y
    bmi :+
.endif
.ifdef WEAK
    jmp :+                                          ; R63: a wall or floor impact breaks a weak wall even with no Enemy in play: the box is built, the scan of the targets is skipped
.endif
    ldx pj_i                                        ; no target in play (and no cache): the projectile just goes
    lda #0
    sta _proj_kind,x
    rts
:   ldx pj_i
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
    lda #191
    sta cb_ys
@scan:
.if .defined(SPLASH) || .defined(WEAK)
    lda pj_n
    and #1
    beq @player                                     ; no target in play: no cache to scan
.endif
    lda #0
    sta pj_a
@target:
    ldx pj_a
    jsr cov_x                                       ; not in play, or no overlap on x
    bcc @next
    jsr cov_y
    bcc @next
.ifdef SPLASH
    ldx pj_a
    jsr sp_set
.endif
    ldx pj_i
    lda _proj_owner,x
    ldx pj_a
    jsr apply_core
    jsr after_hit
@next:
    inc pj_a
    lda pj_a
    cmp _enemy_pool_size
    bcc @target
.ifdef BOSS
    jsr boss_detonate
.endif
.if .defined(SPLASH) || .defined(WEAK)
@player:
.endif
.ifdef WEAK
    jsr weak_call                                   ; R63: weak_hit of weak_a.s (code bank 8): the weak walls that this Weapon's box reaches break
.endif
.ifdef SPLASH
    jsr sp_player
    lda #0
    sta sp_dir
    sta sp_dmg
.endif
    ldx pj_i
    lda #0
    sta _proj_kind,x
    rts
.ifdef SPLASH
; sp_set: X = the target (TGT_COUNT = the Boss_Slot): sp_dmg = 0 (the Weapon's damage) for the direct target, else the splash_damage of the row (0: the Weapon's). Clobbers A, X.
sp_set:
    inx
    cpx sp_dir
    beq @w
    ldy #R_TURN
    lda (pj_ptr),y
    sta sp_dmg
    rts
@w: lda #0
    sta sp_dmg
    rts
; sp_player: R62.b, the Player against the box of the detonation (cb_x0 to cb_ys), when the projectile hurts the Player: sp_hit of splash_a.s (code bank 7: the tests and the damage, splash_damage or the Weapon's), then damage_player (ph_damage, same bank), DMG_HIT,
; the center of the projectile as the source.
sp_player:
.ifdef SPLASH_FIXED
    jsr sp_hit                                      ; task 29.3: sp_hit is in the fixed bank (splash_a.s), no trampoline
.else
    ldx #0                                          ; the overlap test is sp_hit of splash_a.s (code bank 7), through the bank trampoline
    ldy #7
    sty tmp4
    ldy #<sp_hit
    sty ptr4
    ldy #>sp_hit
    sty ptr4+1
    jsr _call_bank
.endif
    lsr
    bcc @rts
    stx tmp2                                        ; the damage
    lda cb_srcx
    sta ptr1
    lda cb_srcx+1
    sta ptr1+1
    lda #0                                          ; DMG_HIT
    sta tmp3
    jmp ph_damage
@rts:
    rts
.endif
bit_t: .byte 1, 2, 4, 8, 16, 32, 64, 128
; ---- unsigned int combat_frame(unsigned char pad, unsigned char press): the whole combat frame of the main loop, in one call (design 3.1: one trampoline call per frame), once in each frame in which
; a Physics_Step ran (R23.30). The fixed order: wpn_frame (the timers and the Swing phases); when press is not 0 the attack press: wpn_try_fire(pad) and, for a shot, proj_spawn(wpn_fire_id, the
; Aim_Direction); swing_step (the Melee_Hitbox and the swing projectile); proj_update (every Player projectile: move, targets, wall, fuse, lifetime, detonation). Returns what
; wpn_try_fire returned (WF_NONE with no press): the caller plays the Ammo_Warning sound on WF_WARNING (R23.14) and combat_frame itself starts a utility on WF_UTILITY (grapple_start) and steps the pull each frame (grapple_step). SELECT (wpn_select) and proj_draw are the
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
    bne @util
    lda _wpn_fire_id
    jsr pusha
    tsx
    lda $0101,x
    jsr _proj_spawn
@swing:
    lda _ph_state                                   ; the pull of the grapple (task 10.6, grapple.s in bank 4): one call a frame while GRAPPLING
    cmp #ST_GRAPPLING
    bne @sw
    lda #1
    jsr gp_call
@sw:
    jsr _swing_step
    jsr _proj_update
    pla
    tax
    pla
    rts
@util:
    cmp #WF_UTILITY                                 ; a utility Weapon: grapple_start (ptr1 is still the weapon row that wpn_try_fire read)
    bne @swing
    lda #0
    jsr gp_call
    jmp @swing
; A = 0 grapple_start, 1 grapple_step: the banked call of grapple.s _grapple_entry (bank 4), the hand written `#pragma wrapped-call(push, call_bank, 4)`.
gp_call:
.ifdef GAME
    ldy #9                                          ; task 14.1: grapple.s is in code bank 9 in the game ROM
.else
    ldy #4
.endif
    sty tmp4
    ldy #<_grapple_entry
    sty ptr4
    ldy #>_grapple_entry
    sty ptr4+1
    ldx #0
    jmp _call_bank
.ifdef NOMELEE
; -D NOMELEE: the --game ROM of a project with a slide and no melee Weapon (the mage): no Swing can start (weapon.s starts one only for a melee row), so the Melee_Hitbox and swing_step are left out
; to make room in code bank 0 for the slide; swing_step is a bare rts so combat_frame keeps its order.
_swing_step:
    rts
.else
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
    ldx _enemy_pool_last                              ; a new Swing: nobody is hit yet
:   lda _enemy_flags,x
    and #<~EF_SWUNG
    sta _enemy_flags,x
    dex
    bpl :-
.ifdef BOSS
    lda _boss_flags
    and #<~BF_SWUNG
    sta _boss_flags
.endif
    lda _wpn_fire_id                                ; the swing projectile of a hybrid Weapon, once (R23.36)
    jsr _proj_spawn_swing
    lda _wpn_fire_id
    jsr _wpn_row
@box:
    jsr build_melee_box
    bcc :+
    rts
:   jsr cache_alloc
    lda #0
    sta pj_a
@target:
    ldx pj_a
    lda _enemy_flags,x
    and #EF_SWUNG
    bne @nexttarget                                 ; already hit by this Swing (R23.12, R23.19)
    jsr cov_x                                       ; not in play, or no overlap on x
    bcc @nexttarget
    jsr cov_y
    bcc @nexttarget
    lda _enemy_flags,x
    ora #EF_SWUNG
    sta _enemy_flags,x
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
    jsr after_hit
@nexttarget:
    inc pj_a
    lda pj_a
    cmp _enemy_pool_size
    bcc @target
.ifdef BOSS
    jsr boss_swing
.endif
    jmp cache_free
.endif
.ifdef BOSS
; ---- The Boss_Slot as target TGT_BOSS (task 11.1 part C; R31.11, R31.12, R31.15, R33.1 to R33.4). The hitbox is the Sprite_Definition origin (boss_x, boss_y) with the hb_w x hb_h of its table row (BR_HB_W, BR_HB_H). The Boss is the
; last target: a pool target that overlaps is hit first. The Boss takes no cache entry (it is tested directly). Everything here links only with -D BOSS.
; boss_live: C clear when the Boss_Slot is active, stunned or knocked_back. Clobbers A.
.macro BOSS_LIVE
    lda _boss_state
    sec
    sbc #LC_ACTIVE_S
    cmp #$60
.ifdef FIREBALL
    bcs *+9                                         ; task 29.2: a waiting Fireball (EF_HIDDEN) is no target either: C set (no label here: it would end the @ scope of the caller)
    lda _enemy_flags,x                              ; (3 bytes)
    and #EF_HIDDEN                                  ; (2)
    cmp #EF_HIDDEN                                  ; (2)
.endif
.endmacro
; boss_kb_dir: the Knockback direction of the Boss (BRS_KBDIR). Clobbers A, Y, tmp1, tmp2.
boss_kb_dir:
    jsr boss_row                                    ; the Knockback direction: away from the Hit_Source, from the center of the hitbox (as the Enemy's, apply_hit_reaction)
    lda _boss_table+1+BR_HB_W,y
    lsr a
    clc
    adc _boss_x
    sta tmp1
    lda _boss_x+1
    adc #0
    sta tmp2
    lda tmp1
    sec
    sbc cb_srcx
    sta tmp1
    lda tmp2
    sbc cb_srcx+1
    bmi @bkleft
    ora tmp1
    bne @bkright
    lda _boss_reserve+BRS_DIR                       ; equal centers: to the right when the Boss faces left, else to the left
    bne @bkright
@bkleft:
    lda #1
    bne @bkset
@bkright:
    lda #0
@bkset:
    sta _boss_reserve+BRS_KBDIR
    rts
; boss_row: Y = 16 x boss_def, the offset of the Boss's table row (BR_SIZE). Clobbers A.
boss_row:
    lda _boss_def
    asl a
    asl a
    asl a
    asl a
    tay
    rts
bov_x:
    jsr boss_row
    lda _boss_x
    sta tmp3
    lda _boss_x+1
    sta tmp4
    lda _boss_table+1+BR_HB_W,y                     ; the hitbox width of the table row (task 11.2 part D)
    sta tmp2
    AXIS cb_x0, cb_xs
bov_y:
    jsr boss_row
    lda _boss_y
    sta tmp3
    lda _boss_y+1
    sta tmp4
    lda _boss_table+1+BR_HB_H,y
    sta tmp2
    AXIS cb_y0, cb_ys
; boss_hit_slot: the end of hit_slot's pool loop: the box on x (box_x) is built. C set: the slot was consumed.
boss_hit_slot:
    BOSS_LIVE
    bcs @no
    jsr bov_x
    bcc @no
    bit pj_n
    bmi :+
    ldx pj_i
    jsr box_y
:   jsr bov_y
    bcc @no
    ldy #R_RADIUS
    lda (pj_ptr),y
    bne @det
    ldx pj_i
    lda _proj_owner,x
    jsr apply_boss
    ldx pj_i
    lda #0
    sta _proj_kind,x                                ; a projectile that hits is destroyed, also when the hit is deflected (R23.4, R23.37)
    sec
    rts
@det:
.ifdef SPLASH
    lda _enemy_pool_size
    clc
    adc #1
    sta sp_dir                                      ; R62: the Boss is the direct target
.endif
    jsr detonate_slot
    sec
    rts
@no:
    clc
    rts
; boss_detonate: the Boss against the box of a detonation (cb_x0 to cb_ys), the Hit_Source in cb_srcx; pj_i = the slot.
boss_detonate:
    BOSS_LIVE
    bcs @no
    jsr bov_x
    bcc @no
    jsr bov_y
    bcc @no
.ifdef SPLASH
    ldx _enemy_pool_size
    jsr sp_set
.endif
    ldx pj_i
    lda _proj_owner,x
    jmp apply_boss
@no:
    rts
; boss_swing: the Boss against the Melee_Hitbox (cb_*), once per Swing (BF_SWUNG).
boss_swing:
    lda _boss_flags
    and #BF_SWUNG
    bne @no
    BOSS_LIVE
    bcs @no
    jsr bov_x
    bcc @no
    jsr bov_y
    bcc @no
    lda _boss_flags
    ora #BF_SWUNG
    sta _boss_flags
    lda _wpn_fire_id
    jmp apply_boss
@no:
    rts
; apply_boss: A = the Weapon id. Result in A (HIT_*). apply_boss_t: tmp3 = the damage, tmp4 = the Armor_Piercing_Level (apply_core read the row). Not live (spawning, dying, free): HIT_NONE, nothing
; changes (R31.12). Boss_Vulnerable_Flag clear, or the Armor_Level above the piercing level: HIT_DEFLECT, Health unchanged, no reaction, the deflect sound of the Boss table (R31.15, R33.1, R33.2).
; Health reaching 0: dying with no on-hit call and no Hit_Reaction (R26.10, R31.11); otherwise the Hit_Reaction of the table row (BR_HIT_MODE, BR_HIT_FRAMES; task 11.2 part D): only an active Boss
; starts one (R26.9: no restart, no extension), knockback (1) is knocked_back, stun (2) and both (3) are stunned, for BR_HIT_FRAMES frames in boss_hit (0 frames or mode 0: none). The Boss_Slot has
; the Knockback motion is boss_knock's (boss_a.s). Then the on-hit function (boss_on_hit: the Phase_Runner re-checks the phase).
apply_boss:
    jsr _wpn_row
    ldy #1
    lda (ptr1),y
    sta tmp3
.ifdef SPLASH
    lda sp_dmg
    beq :+
    sta tmp3
:
.endif
    iny
    lda (ptr1),y
    sta tmp4
.ifdef STUN
    jmp stun_boss                                   ; task 29.2 spell 4 (R64.4): the stun of a Boss (a hit by a projectile, a detonation or a Swing), then apply_boss_t
.endif
apply_boss_t:
    BOSS_LIVE
    bcs @none
    lda _boss_flags
    and #BF_VULNERABLE
    beq @deflect
    lda tmp4
    cmp _boss_armor
    bcc @deflect
    lda _boss_health
    sec
    sbc tmp3
    bcs :+
    lda #0
:   sta _boss_health
    sta _boss_bar_value                             ; the Boss bar reads this byte (task 11.1 part F); Segmented fills it with the part sum from 11.2 on
    beq @kill
    lda _boss_state                                 ; the Hit_Reaction of the table row (R26.3 to R26.9): only an active Boss starts one (no restart, no extension)
    and #$E0
    cmp #LC_ACTIVE_S
    bne @hook
    jsr boss_row
    lda _boss_table+1+BR_HIT_MODE,y
    beq @hook                                       ; none
    lda _boss_table+1+BR_HIT_FRAMES,y
    beq @hook                                       ; no frames: no reaction
    sta _boss_hit
    lda _boss_table+1+BR_HIT_MODE,y
    ldy #LC_STUN_S
    cmp #1
    bne :+
    ldy #LC_KNOCK_S                                 ; kind 1: knocked_back; 2 and 3: stunned
:   sty tmp1
    lda _boss_state
    and #$1F
    ora tmp1
    sta _boss_state
    lda tmp1
    cmp #LC_KNOCK_S
    bne @hook
    jsr boss_kb_dir
@hook:
    ldy #4                                          ; the on-hit function (bank 4), as apply_hit_reaction calls the Enemy's
    sty tmp4
    ldy #<_boss_on_hit
    sty ptr4
    ldy #>_boss_on_hit
    sty ptr4+1
    ldx #0
    jsr _call_bank
.ifdef GAME_SOUNDS
    jmp gs_bhit                                     ; task 29.2 sounds: the event boss_hit; A = HIT_DAMAGE, rts
.else
    lda #HIT_DAMAGE
    rts
.endif
.ifdef HOOKS
@none:
    lda #HIT_NONE
    rts
@kill:                                              ; HOOKS: @none comes first so that `bcs @none` of apply_boss_t stays in range; without -D HOOKS the order is the old one (every pinned ROM keeps its bytes)
    lda #0
    sta _boss_hit
    lda _boss_state
    and #$1F
    ora #LC_DYING_S
    sta _boss_state
    jsr hk_boss_defeated                            ; task 14.1: enemy_defeated for the Boss at the killing hit (R8.1); boss.c fires it at the despawn only in a ROM without -D COMBAT
.ifdef GAME_SOUNDS
    jmp gs_bkill                                    ; task 29.2 sounds: the event boss_death; A = HIT_KILL, rts
.else
    lda #HIT_KILL
    rts
.endif
.else
@kill:
    lda #0
    sta _boss_hit
    lda _boss_state
    and #$1F
    ora #LC_DYING_S
    sta _boss_state
.ifdef GAME_SOUNDS
    jmp gs_bkill                                    ; task 29.2 sounds: the event boss_death; A = HIT_KILL, rts
.else
    lda #HIT_KILL
    rts
.endif
@none:
    lda #HIT_NONE
    rts
.endif
@deflect:
    lda _enemy_pool_size                            ; the target for the harness hook at deflect_done (pj_b)
    sta pj_b
    lda _boss_def                                   ; the table row: boss_table + 1 + 16 x def (BR_SIZE)
    asl a
    asl a
    asl a
    asl a
    tay
    lda _boss_table+1+BR_DEFLECT,y
    cmp #$FF
    beq :+
    clc
    adc #1
    sta _audio_sfx_req
    lda #0
    sta _audio_sfx_stream
:   jmp deflect_done
.endif
