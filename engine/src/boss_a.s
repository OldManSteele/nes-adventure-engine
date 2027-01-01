; The Phase_Runner's phase change and movement (task 11.2 part B; R33.7, R34.1 to R34.4; design 5.7). Built and linked only with -D BOSS (the --boss-probe ROMs), code bank 4 with boss.c,
; which calls both from boss_frame (active only) and boss_phase_update from boss_on_hit, through call_bank: the code is in code bank 6 ($8000 window), because code bank 4 has no room left
; for it in the --combat-world --boss-probe ROM (plan section 5; bank 6 holds only spawn.s there and nothing in the other Boss ROMs). In assembler for size.
;   void boss_phase_update(void)   enters every phase whose threshold the Health has reached, in this call: a drop across several thresholds lands on the last crossed phase. The phase
;                                  index never goes down (R34.4): a Health above the threshold of the current phase changes nothing. A phase change sets the phase speed and nothing else
;                                  (no invulnerability, no animation; part C resets the building-block state here).
;   void boss_walk(void)           one frame of the horizontal patrol at the phase speed (1/16 px per frame; 0 stands still): like the Patrol Archetype, a step into a wall (a solid Metatile
;                                  in the leading column of the hitbox) or onto a cell with no support (not solid and not a platform) under the leading foot is not taken and the
;                                  direction flips. A cell outside the Room is empty (props_at), so the Room's sides turn the Boss as well.
; The boss_reserve bytes are the BRS_* of boss.h; boss_spawn (boss_init) fills the phase pointer, the count, the hitbox and the speed of phase 0.
;   unsigned int boss_touch(void)  task 29.4 (R33.1): when the Boss's hitbox (boss_x, boss_y, BRS_W x BRS_H) overlaps the Player_Hitbox by at least one pixel and the Player can be hurt (ph_inv 0, not dead):
;                                  the center x of the box, and the contact damage of the table row (BR_CONTACT) in boss_reserve[BRS_TOUCH]; else 0. boss_frame calls damage_player (code bank 0, not mapped here) with them. The overlap test is done on differences mod 65536.
;   void boss_active(void)         one active frame (boss_frame): boss_phase_update, then the phase's building-block attack (boss_block, combat ROMs only), then boss_walk at a phase speed above 0.
; The building-block attack (task 11.2 part C; R33.8, R33.11): the Enemy Archetype update of enemy_a.s (enemy_arch_update, code bank 4, through call_bank) runs on the scratch entry
; ENEMY_COUNT of the pool arrays (enemy.h ENEMY_SLOTS; enemy_pool_size is that index), with the Boss standing in: each active frame boss_block copies the Boss's x, y, Lifecycle_State, Health
; and direction into the entry, runs the update with Enemy definition BRS_BDEF (a block row of the Build_Tool, bosses.py emit_boss_blocks: the Boss hitbox with offsets 0, no gravity, no
; solid collision, speed 0; the parameter row is the phase's boss_param_pool bytes) and copies x, y and the direction back. The entry's origin is the center of the Boss's box (x + width / 2)
; and the block row's box is centered on it (width rounded down to even, x offset -width / 2), so the box the Archetype code mirrors about the origin has the Boss's center whichever way
; it faces: the center (range test, shot start) is x + width / 2 as for the Boss's own box. The Archetype_State is the entry's 8 enemy_astate bytes.
; Shots are Enemy projectiles (eproj_spawn) with the block's Enemy_Weapon. block_init, at the first update of a new Boss and at each phase change: BRS_BDEF from boss_block_table, the entry
; cleared (Archetype_State, timers, Spawn_Grace 0: the title card is the Boss's grace) and the Archetype init of enemy_spawn for the block: Shooter, the fire timer at the fire interval
; (enemy_spawn adds 7 per pool index; the scratch entry has none) and no facing (the Boss's direction is copied in each frame). Only Shooter blocks have rows (BLOCK_ARCHETYPES).
.ifdef BOSS
.export _boss_phase_update, _boss_walk, _boss_knock, _boss_active
.ifdef GAME
.include "config_generated.inc"     ; BOSS_DEF_COUNT (task 29.4: boss_touch only in a game ROM with a Boss, so the others keep their bytes)
.if BOSS_DEF_COUNT > 0
.export _boss_touch
.endif
.endif
.import _boss_reserve, _boss_health, _boss_x, _boss_y, _props_at, pushax
.importzp ptr1, tmp1, tmp2, tmp3
.import _ph_x, _ph_y, _ph_hbx, _ph_hby, _ph_hbw, _ph_hbh, _ph_inv, _ph_state, _boss_def, _boss_table, _boss_state
.ifdef COMBAT
.import _boss_state, _boss_def, _boss_table, _boss_block_table, _enemy_param_table, _enemy_pool_size, _enemy_arch_update, _call_bank
.import _enemy_def, _enemy_state, _enemy_timer, _enemy_xf, _enemy_xl, _enemy_xyhi, _enemy_yf, _enemy_yl, _enemy_vyl, _enemy_vyh, _enemy_health, _enemy_flags
.import _enemy_place, _enemy_hit, _enemy_aphase, _enemy_atimer, _enemy_grace, _enemy_astate
.importzp ptr4, tmp4
BRS_BDEF    = 15        ; the Enemy definition of the phase's block row, $FF none
BRS_BINIT   = 16        ; 1 once block_init ran for this Boss (boss_spawn clears the reserve)
BR_SIZE     = 16
BR_PHASE0   = 15
EF_LEFT     = $01
.endif
BRS_PHASE   = 1
BRS_DIR     = 2
BRS_FRAC    = 3
BRS_SPEED   = 4
BRS_PTR     = 5         ; 2 bytes: the Boss's first entry of boss_phase_table
BRS_COUNT   = 7
BRS_W       = 8
BRS_H       = 9
BRS_LEAD    = 10        ; 2 bytes: the x of the leading column (scratch)
BRS_OFF     = 12        ; the row offset in the hitbox (scratch)
BRS_STEPS   = 13        ; pixels left in this frame (scratch)
BRS_KBDIR   = 14        ; the Knockback direction set by apply_boss_t (combat.s): 0 right, 1 left
KB_PX       = 2         ; the Knockback speed: the Enemy default knockback_speed 32 (1/16 px per frame, enemies.py and bosses.py) = 2 px per frame
BP_SIZE     = 4
BP_SPEED    = 2
COL_SOLID   = 1
COL_PLATFORM = 2
COL_TYPE_MASK = 7
.segment "BANK6"
_boss_active:
    jsr _boss_phase_update
.ifdef COMBAT
    jsr boss_block
.endif
    lda _boss_reserve+BRS_SPEED
    beq :+
    jmp _boss_walk
:   rts
_boss_phase_update:
.ifdef COMBAT
    lda _boss_reserve+BRS_PHASE
    pha                                 ; the phase before
.endif
    lda _boss_reserve+BRS_PTR
    sta ptr1
    lda _boss_reserve+BRS_PTR+1
    sta ptr1+1
    ldx _boss_reserve+BRS_PHASE
@next:
    inx
    cpx _boss_reserve+BRS_COUNT
    bcs @done
    txa
    asl a
    asl a
    tay                                 ; BP_THRESHOLD = 0
    lda _boss_health
    cmp (ptr1),y
    beq :+
    bcs @done                           ; Health above the threshold of the next phase
:   stx _boss_reserve+BRS_PHASE
    iny
    iny                                 ; BP_SPEED
    lda (ptr1),y
    sta _boss_reserve+BRS_SPEED
    jmp @next
@done:
.ifdef COMBAT
    pla
    cmp _boss_reserve+BRS_PHASE
    bne block_init                      ; a phase change: the new phase's block starts from its init
    lda _boss_reserve+BRS_BINIT
    beq block_init                      ; the first update of this Boss: phase 0's block
.endif
    rts
.ifdef COMBAT
; block_init: BRS_BDEF = boss_block_table[1 + the Boss's first phase entry + the phase]; the scratch entry cleared and the block's Archetype init.
block_init:
    lda #1
    sta _boss_reserve+BRS_BINIT
    lda _boss_def                       ; at most 16 Bosses: def * 16 + 15 fits a byte
    asl a
    asl a
    asl a
    asl a
    tay
    lda _boss_table+1+BR_PHASE0,y
    clc
    adc _boss_reserve+BRS_PHASE
    tay
    lda _boss_block_table+1,y
    sta _boss_reserve+BRS_BDEF
    cmp #$FF
    beq @out                            ; no attack: the entry is not used
    ldx _enemy_pool_size                ; the scratch entry
    sta _enemy_def,x
    lda #0
    sta _enemy_state,x
    sta _enemy_timer,x
    sta _enemy_xf,x
    sta _enemy_yf,x
    sta _enemy_vyl,x
    sta _enemy_vyh,x
    sta _enemy_flags,x
    sta _enemy_place,x
    sta _enemy_hit,x
    sta _enemy_aphase,x
    sta _enemy_grace,x
    txa
    asl a
    asl a
    asl a
    tax                                 ; the entry's Archetype_State
    lda #0
    ldy #8
:   sta _enemy_astate,x
    inx
    dey
    bne :-
    ldx _enemy_pool_size
    lda _boss_reserve+BRS_BDEF          ; a block row number is below 32: def * 8 fits a byte
    asl a
    asl a
    asl a
    tay
    lda _enemy_param_table+2,y          ; the Shooter init (enemy_spawn): the fire timer at the fire interval
    sta _enemy_atimer,x
@out:
    rts
; boss_block: one frame of the phase's block (the Enemy Archetype update) with the Boss standing in (see the top of the file).
boss_block:
    lda _boss_reserve+BRS_BDEF
    cmp #$FF
    bne :+
    rts
:   ldx _enemy_pool_size
    sta _enemy_def,x
    lda _boss_state
    sta _enemy_state,x
    lda _boss_health
    sta _enemy_health,x
    lda _enemy_flags,x
    and #<~EF_LEFT
    ora _boss_reserve+BRS_DIR           ; 1 left = EF_LEFT
    sta _enemy_flags,x
    lda _boss_reserve+BRS_W             ; the entry's origin is the center of the Boss's box: x + width / 2
    lsr a
    clc
    adc _boss_x
    sta _enemy_xl,x
    lda _boss_x+1
    adc #0
    and #$0F
    sta tmp4
    lda _boss_y+1
    asl a
    asl a
    asl a
    asl a
    ora tmp4
    sta _enemy_xyhi,x
    lda _boss_y
    sta _enemy_yl,x
    lda #4                              ; enemy_arch_update(i), code bank 4
    sta tmp4
    lda #<_enemy_arch_update
    sta ptr4
    lda #>_enemy_arch_update
    sta ptr4+1
    txa
    ldx #0
    jsr _call_bank
    ldx _enemy_pool_size                ; back: the direction, x and y
    lda _enemy_flags,x
    and #EF_LEFT
    sta _boss_reserve+BRS_DIR
    lda _enemy_xyhi,x
    and #$0F
    sta _boss_x+1
    lda _boss_reserve+BRS_W
    lsr a
    sta tmp4
    lda _enemy_xl,x
    sec
    sbc tmp4
    sta _boss_x
    bcs :+
    dec _boss_x+1
:   lda _enemy_yl,x
    sta _boss_y
    lda _enemy_xyhi,x
    lsr a
    lsr a
    lsr a
    lsr a
    sta _boss_y+1
    rts
.endif
_boss_walk:
    lda _boss_reserve+BRS_FRAC
    clc
    adc _boss_reserve+BRS_SPEED
    tax
    and #15
    sta _boss_reserve+BRS_FRAC
    txa
    lsr a
    lsr a
    lsr a
    lsr a
    sta _boss_reserve+BRS_STEPS
@step:
    lda _boss_reserve+BRS_STEPS
    bne :+
    rts
:   dec _boss_reserve+BRS_STEPS
    lda _boss_reserve+BRS_DIR
    jsr set_lead
    lda _boss_reserve+BRS_H             ; the row under the hitbox: support
    sta _boss_reserve+BRS_OFF
    jsr lead_type
    cmp #COL_SOLID
    beq :+
    cmp #COL_PLATFORM
    bne @turn                           ; an edge
:   ldx _boss_reserve+BRS_H             ; the leading column, rows h - 1, h - 17, ... and 0
    dex
@wall:
    stx _boss_reserve+BRS_OFF
    jsr lead_type
    cmp #COL_SOLID
    beq @turn                           ; a wall
    lda _boss_reserve+BRS_OFF
    beq @move
    sec
    sbc #16
    bcs :+
    lda #0
:   tax
    jmp @wall
@move:
    lda _boss_reserve+BRS_DIR
    jsr step_x
    jmp @step
@turn:
    lda _boss_reserve+BRS_DIR
    eor #1
    sta _boss_reserve+BRS_DIR
    rts
; set_lead: A = the direction (0 right, 1 left). BRS_LEAD = the x of the leading column (x - 1 left, x + width right).
set_lead:
    tax
    beq @right
    lda _boss_x
    sec
    sbc #1
    sta _boss_reserve+BRS_LEAD
    lda _boss_x+1
    sbc #0
    jmp @lead
@right:
    lda _boss_x
    clc
    adc _boss_reserve+BRS_W
    sta _boss_reserve+BRS_LEAD
    lda _boss_x+1
    adc #0
@lead:
    sta _boss_reserve+BRS_LEAD+1
    rts
; step_x: A = the direction (0 right, 1 left). boss_x moves one pixel.
step_x:
    tax
    beq @inc
    lda _boss_x
    bne :+
    dec _boss_x+1
:   dec _boss_x
    rts
@inc:
    inc _boss_x
    bne :+
    inc _boss_x+1
:   rts
; boss_knock: the Knockback motion of a knocked_back Boss, one frame (R26.3, R26.4): KB_PX pixels away from the Hit_Source (BRS_KBDIR), stopping at a solid Metatile in the leading
; column of the hitbox (no support test: a Knockback may leave an edge) and at x = 0.
_boss_knock:
    lda #KB_PX
    sta _boss_reserve+BRS_STEPS
@k:
    lda _boss_reserve+BRS_STEPS
    beq @out
    dec _boss_reserve+BRS_STEPS
    lda _boss_reserve+BRS_KBDIR
    beq @probe
    lda _boss_x
    ora _boss_x+1
    beq @out                            ; x = 0
@probe:
    lda _boss_reserve+BRS_KBDIR
    jsr set_lead
    ldx _boss_reserve+BRS_H
    dex
@kw:
    stx _boss_reserve+BRS_OFF
    jsr lead_type
    cmp #COL_SOLID
    beq @out                            ; a wall
    lda _boss_reserve+BRS_OFF
    beq @kmove
    sec
    sbc #16
    bcs :+
    lda #0
:   tax
    jmp @kw
@kmove:
    lda _boss_reserve+BRS_KBDIR
    jsr step_x
    jmp @k
@out:
    rts
; lead_type: A = the Collision_Type at (BRS_LEAD, boss_y + BRS_OFF).
lead_type:
    lda _boss_reserve+BRS_LEAD
    ldx _boss_reserve+BRS_LEAD+1
    jsr pushax
    lda _boss_y
    clc
    adc _boss_reserve+BRS_OFF
    pha
    lda _boss_y+1
    adc #0
    tax
    pla
    jsr _props_at
    and #COL_TYPE_MASK
    rts
; ---- boss_touch (task 29.4): see the header. Out: A = the contact damage, or 0.
.ifdef GAME                             ; the game ROM of a project with a Boss only (game.c calls it in code bank 7: banks 4 and 6 are full); no other ROM changes
.if BOSS_DEF_COUNT > 0
PH_ST_DEAD  = 6
BR_CONTACT  = 1
BRS_TOUCH   = 50
.segment "BANK7"
_boss_touch:
    lda _boss_state                     ; active, stunned or knocked_back (Lifecycle_State 2 to 4) only
    lsr a
    lsr a
    lsr a
    lsr a
    lsr a
    cmp #2
    bcs :+
    jmp @no
:   cmp #5
    bcc :+
    jmp @no
:
    lda _ph_inv
    beq :+
    jmp @no
:
    lda _ph_state
    cmp #PH_ST_DEAD
    bne :+
    jmp @no
:
    lda _boss_def                       ; the table row: 1 + def * 16 (at most 16 Bosses), the contact damage at BR_CONTACT
    asl a
    asl a
    asl a
    asl a
    clc
    adc #(1 + BR_CONTACT)
    tay
    lda _boss_table,y
    bne :+
    jmp @no
:
    pha
    lda _boss_x
    sta ptr1
    lda _boss_x+1
    sta ptr1+1
    lda _ph_x+1
    clc
    adc _ph_hbx
    sta tmp1
    lda _ph_x+2
    adc #0
    sta tmp2
    lda _ph_hbw
    sta tmp3
    ldx _boss_reserve+BRS_W
    jsr bt_axis
    bcc @miss
    lda _boss_y
    sta ptr1
    lda _boss_y+1
    sta ptr1+1
    lda _ph_y+1
    clc
    adc _ph_hby
    sta tmp1
    lda _ph_y+2
    adc #0
    sta tmp2
    lda _ph_hbh
    sta tmp3
    ldx _boss_reserve+BRS_H
    jsr bt_axis
    bcc @miss
    pla
    sta _boss_reserve+BRS_TOUCH
    lda _boss_reserve+BRS_W             ; the center x of the Boss's box, the source of the Knockback
    lsr a
    clc
    adc _boss_x
    tay
    lda _boss_x+1
    adc #0
    tax
    tya
    rts
@miss:
    pla
@no:
    lda #0
    tax
    rts
; Overlap of two intervals on one axis. ptr1 = the Boss's start, tmp1/tmp2 = the Player's start, tmp3 = the Player's size, X = the Boss's size. Out: carry set when they overlap.
bt_axis:
    lda ptr1
    sec
    sbc tmp1
    tay
    lda ptr1+1
    sbc tmp2
    bne @second
    cpy tmp3                            ; Boss start - Player start below the Player's size
    bcc @yes
@second:
    lda tmp1
    sec
    sbc ptr1
    tay
    lda tmp2
    sbc ptr1+1
    bne @none
    stx tmp3
    cpy tmp3                            ; Player start - Boss start below the Boss's size
    bcc @yes
@none:
    clc
    rts
@yes:
    sec
    rts
.endif                                  ; BOSS_DEF_COUNT
.endif                                  ; GAME
.endif
