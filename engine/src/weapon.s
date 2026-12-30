; The weapon runtime state (task 10.1 part B; R23.2, R23.3, R23.8, R23.9, R23.13 to R23.17, R23.20 to R23.23, R23.27 to R23.33, R23.41; design 5.5). Built only with -D COMBAT
; (the combat test ROM of task 10.1); no other ROM links it. The C interface and the call order are in weapon.h. Guide: docs/engineering-notes/task-10/10.1-weapons.md, part B.
;
; The code is in code bank 0 (the $8000 window, DR5) with the Physics_Step, so the combat code of parts C to E reaches ph_* and these routines with a plain jsr; C code of the
; fixed bank calls them through the bank trampoline (weapon.h).
;
; Weapon ids. A Weapon id is one byte: a row of weapon_table (Main_Weapons by name, then Special_Items in file order) when below its row count n, else n plus a row of
; temp_weapon_table. Both tables share the first 18 bytes of a row (weapons.py). Main_Weapon rows have the Ability index $FF and every Special_Item row has one (R23.1), so
; the k-th Special_Item (k from 1) is row m + k - 1, where m is the number of Main_Weapon rows.
;
; Swing timing (R23.10, R23.11). The press frame F starts the Swing. With S startup, A active and R recovery frames the phase of frame F + n (after that frame's wpn_frame) is:
; startup for n < S, active for S <= n < S + A, recovery for S + A <= n < S + A + R, idle from S + A + R on, where a press is accepted again. With S = 0 the press frame is the
; first active frame. The phase lengths are read from the row of wpn_fire_id, so a Temporary_Weapon that expires during its Swing does not change the Swing.
; Fire timer (R23.3, R23.23). A shot sets wpn_since_shot to 0; wpn_frame adds 1 (saturating at 255) before the next press is looked at, so a press is accepted when
; wpn_since_shot has reached the interval of the Weapon being fired: shots are at least that interval apart, and one timer serves every Weapon.
; Order of the attack gate (wpn_try_fire): climbing or a Swing in progress ignores the press; a utility Special_Item is handed back; a selected Special_Item at 0 Item_Ammo
; gives the Ammo_Warning; a ranged Weapon is ignored while the fire timer or its projectile maximum says so; only then is a use or
; an Item_Ammo spent (R23.3, R23.13, R23.15, R23.17, R23.20).
;
; Scratch: ptr1, ptr2, ptr3, tmp1 to tmp4 (cc65 runtime zero page). The routines are never called from the NMI or the IRQ.
.export _ability_mask, _wpn_sel, _wpn_tmp_type, _wpn_tmp_val, _wpn_ammo, _wpn_since_shot, _wpn_swing_phase, _wpn_swing_timer, _wpn_warn, _wpn_fire_id
.export _ability_has, _ability_grant, _wpn_new_game, _wpn_death, _wpn_pickup_temp, _wpn_pickup_special, _wpn_select, _wpn_aim, _wpn_try_fire, _wpn_frame
.export _wpn_seconds, _wpn_row, _wpn_timed
.ifdef MANA
.export _wpn_mana, _wpn_mana_max, _wpn_mana_t       ; task 28.6 (R56): the Mana pool: the value, its maximum (an Item raises it) and the regeneration counter
.include "config_generated.inc"                     ; MANA_MAX, MANA_START, MANA_REGEN (a project with a `mana` entry in game.yaml; the --game ROM only)
.endif
.import _weapon_table, _temp_weapon_table, _ph_flags, _ph_state, _proj_active, _proj_full
.include "sound_hook.inc"                           ; SOUND_EVENT (task 13.4 part D1): empty without -D SOUND_EVENTS
.ifdef GAME_SOUNDS
.import gs_wfire                                    ; task 29.2 sounds: sound.inc (fixed bank)
.endif
.ifdef ARENA
.include "config_generated.inc"                     ; START_MAIN_WEAPON: the Starting_State's Main_Weapon row, a constant of the Build_Tool (task 10.7 part B2, decision 8); no RAM byte
.else
.import _wpn_main
.endif
.ifdef HUD
.import _hud_dirty, _hud_warn_hook                  ; the --hud ROM only (task 13.1 part E): the icon redraw and the Weapon_Meter flash hooks of hud_a.s
.endif
.ifdef ARENA
.import _hud_warn_hook                              ; the arena (task 13.1 part H): the Weapon_Meter flash hook of hud_a.s (fixed bank)
.endif
.import popa
.importzp ptr1, ptr2, ptr3, tmp1, tmp2, tmp3, tmp4

W_ROW        = 20                                   ; weapon_table row size (weapons.py)
W_AMMO_MAX   = 18
W_AMMO_START = 19
T_ROW        = 21                                   ; temp_weapon_table row size
C_KIND       = 0                                    ; the shared core of both tables
C_ABILITY    = 3
C_MAXPROJ    = 6
C_INTERVAL   = 7
C_STARTUP    = 12
C_ACTIVE     = 13
C_RECOVERY   = 14
T_LIMIT      = 18                                   ; 0 uses, 1 seconds
T_MAX        = 20
KIND_MELEE   = 1
KIND_UTILITY = 2
NONE         = $FF
.ifdef MANA
SPECIAL_MAX  = 8                                    ; task 28.7 (D5): up to 8 spells with a Mana pool; every other ROM keeps 6 and its bytes
.else
SPECIAL_MAX  = 6
.endif
WARN_FRAMES  = 30
PAD_RIGHT    = $01                                  ; physics.h
PAD_LEFT     = $02
PAD_DOWN     = $04
PAD_UP       = $08
FACING_LEFT  = $02
ATTACKING    = $04
ST_CLIMBING  = 3
.ifdef SLIDE
ST_SLIDING   = 10                                   ; task 13A.9 (physics.s): no attack and no item during a slide
.endif
WF_NONE      = 0                                    ; weapon.h
WF_SHOT      = 1
WF_SWING     = 2
WF_WARNING   = 3
WF_UTILITY   = 4
AIM_FORWARD      = 0                                ; task 13A.2: two Aim_Directions (R4.8, R4.21)
AIM_UP           = 1
SW_IDLE      = 0
SW_STARTUP   = 1
SW_ACTIVE    = 2
SW_RECOVERY  = 3

.segment "BSS"
.ifdef WEAK
.include "save_record.inc"                          ; WEAK_COUNT (task 29 part C3, R63): the weak wall flags ride the Ability_Mask as the ids 16 to 16 + WEAK_COUNT - 1
ABILITY_IDS = 16 + WEAK_COUNT
ABILITY_BYTES = (ABILITY_IDS + 7) / 8
.else
ABILITY_IDS = 16
ABILITY_BYTES = 2
.endif
_ability_mask:    .res ABILITY_BYTES                            ; the stand-in Ability_Mask: bit (id & 7) of byte (id >> 3) (design 5.5; task 11.4 replaces it)
_wpn_sel:         .res 1                            ; the SELECT cycle position: 0 the Main_Weapon (or the Temporary_Weapon), k the k-th Special_Item
_wpn_tmp_type:    .res 1                            ; temp_weapon_table row of the Temporary_Weapon, NONE for none
_wpn_tmp_val:     .res 2                            ; its remaining uses, or frames for a time limit (R23.27); bit 15 set marks a time limit (at most 99 x 60 = 5,940 frames,
                                                    ; so the count fits in bits 0 to 14), so wpn_frame needs no table lookup; 0 with no Temporary_Weapon
_wpn_ammo:        .res SPECIAL_MAX                  ; Item_Ammo of the k-th Special_Item at index k - 1
_wpn_since_shot:  .res 1                            ; frames since the previous shot of any ranged Weapon, 255 at most: the shared fire timer (R23.3)
_wpn_swing_phase: .res 1                            ; SW_*
_wpn_swing_timer: .res 1                            ; frames left in the phase
_wpn_warn:        .res 1                            ; frames left of the Ammo_Warning flash (R23.14)
_wpn_fire_id:     .res 1                            ; the Weapon of the last shot or Swing (the Swing in progress reads its phases from it)
.ifdef MANA
_wpn_mana:        .res 1                            ; the Mana, 0 to _wpn_mana_max at all times (R56.2, R56.9)
_wpn_mana_max:    .res 1                            ; the Mana maximum: MANA_MAX at a New Game, raised by an Item (item.c), kept in the Save_Record
_wpn_mana_t:      .res 1                            ; frames counted towards the next Mana of the regeneration (MANA_REGEN)
.endif

.segment "BANK0"
bit_of: .byte $01, $02, $04, $08, $10, $20, $40, $80

; ---- unsigned char ability_has(unsigned char id): A = 1 when the bit of Ability id is set, 0 for a clear bit or an id above 15. X = 0.
_ability_has:
    cmp #ABILITY_IDS                                ; 16 without WEAK; the weak wall flags of the --game ROM with weak walls are the ids 16 and up
    bcs @no
    tay
    and #7
    tax
    lda bit_of,x
    sta tmp1
    tya
    lsr a
    lsr a
    lsr a
    tax
    lda _ability_mask,x
    and tmp1
    beq @no
    lda #1
    ldx #0
    rts
@no:
    lda #0
    tax
    rts

; ---- void ability_grant(unsigned char id): sets the bit (ids above 15 set nothing).
_ability_grant:
    cmp #16
    bcs @done
    tay
    and #7
    tax
    lda bit_of,x
    sta tmp1
    tya
    lsr a
    lsr a
    lsr a
    tax
    lda _ability_mask,x
    ora tmp1
    sta _ability_mask,x
.ifdef HUD
    lda _hud_dirty                                  ; the --hud ROM only (task 13.1 part E, R45.22): the item icons are redrawn
    ora #$10                                        ; HUD_D_ICONS
    sta _hud_dirty
.endif
@done:
    rts

; ---- ptr1 = 20 x A. Clobbers A, Y, tmp1. Keeps X.
mul20:
    ldy #0
    sty ptr1+1
    asl a
    rol ptr1+1
    asl a
    rol ptr1+1                                      ; 4n
    sta ptr1
    ldy ptr1+1
    sty tmp1
    asl a
    rol ptr1+1
    asl a
    rol ptr1+1                                      ; 16n
    clc
    adc ptr1
    sta ptr1
    lda ptr1+1
    adc tmp1
    sta ptr1+1                                      ; 20n
    rts

; ---- ptr1 = the row of Weapon id A (weapon_table or temp_weapon_table). Clobbers A, Y, tmp1, tmp2. Keeps X.
; Task 10.8 part 3d (the arena build): a row index of 12 or less (20 x 12 = 240, 21 x 12 = 252) is multiplied in 8 bits, without mul20; it leaves A, Y, tmp1 and tmp2 as the 16 bit way does (Y = tmp1 = 0, the
; high byte of 4 n).
row_ptr:
    cmp _weapon_table
    bcs @temp
.ifdef ARENA                                        ; the arena only: code bank 0 of the combat ROMs has no room for it (task 10.8 part 3d)
    cmp #13
    bcs @wide
    asl a
    asl a                                           ; 4 n (C clear)
    sta tmp1
    asl a
    asl a                                           ; 16 n (C clear)
    adc tmp1                                        ; 20 n, at most 240 (C clear)
    adc #<(_weapon_table + 1)
    sta ptr1
    lda #>(_weapon_table + 1)
    adc #0
    sta ptr1+1
    ldy #0
    sty tmp1
    rts
@wide:
.endif
    jsr mul20
    lda ptr1
    clc
    adc #<(_weapon_table + 1)
    sta ptr1
    lda ptr1+1
    adc #>(_weapon_table + 1)
    sta ptr1+1
    rts
@temp:
    sbc _weapon_table                               ; carry is set
; ---- ptr1 = the row of temp_weapon_table row A. Clobbers A, Y, tmp1, tmp2. Keeps X.
trow_ptr:
    sta tmp2
.ifdef ARENA
    cmp #13
    bcs @wide
    asl a
    asl a                                           ; 4 n (C clear)
    sta tmp1
    asl a
    asl a                                           ; 16 n (C clear)
    adc tmp1                                        ; 20 n
    adc tmp2                                        ; 21 n, at most 252 (C clear)
    adc #<(_temp_weapon_table + 1)
    sta ptr1
    lda #>(_temp_weapon_table + 1)
    adc #0
    sta ptr1+1
    ldy #0
    sty tmp1
    rts
@wide:
.endif
    jsr mul20
    lda ptr1
    clc
    adc tmp2
    sta ptr1
    bcc :+
    inc ptr1+1
:   lda ptr1                                        ; 21n
    clc
    adc #<(_temp_weapon_table + 1)
    sta ptr1
    lda ptr1+1
    adc #>(_temp_weapon_table + 1)
    sta ptr1+1
    rts

; ---- A = m, the number of Main_Weapon rows (rows from the start whose Ability index is NONE). Clobbers X, Y, ptr2.
first_special:
    lda #<(_weapon_table + 1 + C_ABILITY)
    sta ptr2
    lda #>(_weapon_table + 1 + C_ABILITY)
    sta ptr2+1
    ldx #0
    ldy #0
@loop:
    cpx _weapon_table
    bcs @end
    lda (ptr2),y
    cmp #NONE
    bne @end
    inx
    lda ptr2
    clc
    adc #W_ROW
    sta ptr2
    bcc @loop
    inc ptr2+1
    bne @loop                                       ; always
@end:
    txa
    rts

; ---- A = the weapon_table row of the k-th Special_Item, k = A (1 to 6), or NONE when there is none. Clobbers X, Y, ptr2, tmp3.
special_row:
    sta tmp3
    jsr first_special
    clc
    adc tmp3
    bcs @none
    sbc #0                                          ; carry clear: m + k - 1
    cmp _weapon_table
    bcs @none
    rts
@none:
    lda #NONE
    rts

; ---- A = the id of the equipped Weapon (R23.2): the selected Special_Item, else the Temporary_Weapon, else the Main_Weapon. Clobbers X, Y, ptr2, tmp3.
equipped:
    lda _wpn_sel
    beq @not_sel
    jsr special_row
    cmp #NONE
    bne @done
@not_sel:
    lda _wpn_tmp_type
    cmp #NONE
    beq @main
    clc
    adc _weapon_table
    rts
@main:
.ifdef ARENA
    lda #START_MAIN_WEAPON
.else
    lda _wpn_main
.endif
@done:
    rts

; ---- unsigned char wpn_timed(void): A = 1 when a Temporary_Weapon with a time limit is active (bit 15 of wpn_tmp_val), else 0. X = 0.
_wpn_timed:
    ldx #0
    lda _wpn_tmp_val+1
    asl a                                           ; bit 15 into the carry
    txa
    rol a                                           ; A = 1 or 0, Z set for 0
    rts

; ---- void wpn_new_game(unsigned char main_row): R23.22, R23.31. The Main_Weapon, no Temporary_Weapon, every Item_Ammo at its start value, no Swing, no warning.
_wpn_new_game:
.ifndef ARENA
    sta _wpn_main                                   ; the arena has the Main_Weapon as a constant and ignores the argument
.endif
    lda #0
    sta _wpn_sel
    sta _wpn_tmp_val
    sta _wpn_tmp_val+1
    sta _wpn_swing_phase
    sta _wpn_swing_timer
    sta _wpn_warn
.ifdef MANA
    sta _wpn_mana_t
    lda #MANA_MAX                                   ; a New Game: the Mana at its start with its first maximum (a load writes the saved pair after this call)
    sta _wpn_mana_max
    lda #MANA_START
    sta _wpn_mana
.endif
    lda #NONE
    sta _wpn_tmp_type
    sta _wpn_since_shot                             ; 255: the first press may fire
    lda #1
    sta tmp4
@ammo:
    lda tmp4
    jsr special_row
    cmp #NONE
    beq @zero
    jsr row_ptr
    ldy #W_AMMO_START
    lda (ptr1),y
    .byte $2C                                       ; bit abs: skips the lda #0
@zero:
    lda #0
    ldx tmp4
    sta _wpn_ammo-1,x
    inx
    stx tmp4
    cpx #SPECIAL_MAX + 1
    bcc @ammo
    ; fall through: no Swing, so the attacking qualifier is clear
clear_attacking:
    lda _ph_flags
    and #<~ATTACKING
    sta _ph_flags
    rts

; ---- void wpn_death(void): R23.31. The Temporary_Weapon is removed; the Special_Items and their Item_Ammo stay; a Swing ends.
_wpn_death:
    lda #NONE
    sta _wpn_tmp_type
    lda #0
    sta _wpn_tmp_val
    sta _wpn_tmp_val+1
    sta _wpn_swing_phase
    sta _wpn_swing_timer
    beq clear_attacking                             ; always

; ---- 16 bit ptr2 = 60 x A. Clobbers A, tmp1, tmp2.
mul60:
    ldy #0
    sty ptr2+1
    asl a
    rol ptr2+1
    asl a
    rol ptr2+1                                      ; 4n
    sta tmp1
    ldy ptr2+1
    sty tmp2
    asl a
    rol ptr2+1
    asl a
    rol ptr2+1
    asl a
    rol ptr2+1
    asl a
    rol ptr2+1                                      ; 64n
    sec
    sbc tmp1
    sta ptr2
    lda ptr2+1
    sbc tmp2
    sta ptr2+1                                      ; 60n
    rts

; ---- void wpn_pickup_temp(unsigned char type, unsigned char amount): R23.28, R23.41. The same type adds the amount (uses, or seconds as frames), capped at its
; maximum; another type replaces the Temporary_Weapon with the amount, capped. The Temporary_Weapon is equipped (cycle position 0). An unknown type or an amount of 0 does nothing.
_wpn_pickup_temp:
    sta tmp4                                        ; amount
    jsr popa                                        ; type
    cmp _temp_weapon_table
    bcs @out_far
    ldx tmp4
    bne :+
@out_far:
    rts
:   sta tmp3
    jsr trow_ptr
    ldy #T_LIMIT
    lda (ptr1),y
    beq @uses
    ldy #T_MAX                                      ; seconds: cap and amount in frames
    lda (ptr1),y
    jsr mul60
    lda ptr2
    sta ptr3
    lda ptr2+1
    sta ptr3+1
    lda tmp4
    jsr mul60
    jmp @combine
@uses:
    ldy #T_MAX
    lda (ptr1),y
    sta ptr3
    lda #0
    sta ptr3+1
    sta ptr2+1
    lda tmp4
    sta ptr2
@combine:
    lda tmp3
    cmp _wpn_tmp_type
    bne @replace
    lda _wpn_tmp_val+1                              ; the same type: add the remaining value (without the time-limit bit)
    and #$7F
    sta tmp1
    lda ptr2
    clc
    adc _wpn_tmp_val
    sta ptr2
    lda ptr2+1
    adc tmp1
    sta ptr2+1
    jmp @cap
@replace:
    sta _wpn_tmp_type
@cap:
    lda ptr3                                        ; ptr3 >= ptr2: keep ptr2
    cmp ptr2
    lda ptr3+1
    sbc ptr2+1
    bcs @keep
    lda ptr3
    sta ptr2
    lda ptr3+1
    sta ptr2+1
@keep:
    lda ptr2
    sta _wpn_tmp_val
    ldy #T_LIMIT
    lda (ptr1),y
    beq :+
    lda #$80                                        ; a time limit: bit 15
:   ora ptr2+1
    sta _wpn_tmp_val+1
    lda #0
    sta _wpn_sel
@out:
    rts

; ---- void wpn_pickup_special(unsigned char row): R23.32. The Item_Ammo of the Special_Item in weapon_table row `row` is set to its start value. Any other row does nothing.
_wpn_pickup_special:
    sta tmp4
    jsr first_special
    sta tmp3
    lda tmp4
    cmp _weapon_table
    bcs @out
    sec
    sbc tmp3
    bcc @out                                        ; a Main_Weapon row
    cmp #SPECIAL_MAX
    bcs @out
    tax
    lda tmp4
    jsr row_ptr
    ldy #W_AMMO_START
    lda (ptr1),y
    sta _wpn_ammo,x
@out:
    rts

; ---- unsigned char wpn_select(void): R23.9, R23.16. The next held Special_Item after the current position, else back to position 0. 1 when the position changed.
; Ignored during a Swing.
_wpn_select:
    lda _wpn_swing_phase
    bne @none
    jsr first_special
    sta tmp4                                        ; m
    ldx _wpn_sel
@next:
    inx
    cpx #SPECIAL_MAX + 1
    bcs @wrap
    txa
    clc
    adc tmp4
    bcs @wrap
    sbc #0                                          ; row m + k - 1
    cmp _weapon_table
    bcs @wrap
    stx tmp3
    jsr row_ptr
    ldy #C_ABILITY
    lda (ptr1),y
    jsr _ability_has
    ldx tmp3
    cmp #0
    beq @next                                       ; its Ability is not held: left out of the cycle (R23.9)
    stx _wpn_sel
    bne @changed                                    ; always (k >= 1)
@wrap:
    lda _wpn_sel
    beq @none
    lda #0
    sta _wpn_sel
@changed:
    lda #1
    ldx #0
    rts
@none:
    lda #0
    tax
    rts

; ---- unsigned char wpn_aim(unsigned char pad): R4.8, R4.21 (task 13A.2). The facing is first set to the held horizontal side (neither or both: kept); then up held (alone or with
; a side) is AIM_UP, anything else (including down, alone or with a side) is AIM_FORWARD. No diagonal, no downward. X = 0.
_wpn_aim:
    sta tmp1
    and #PAD_LEFT | PAD_RIGHT
    cmp #PAD_RIGHT
    bne @not_right
    lda _ph_flags
    and #<~FACING_LEFT
    sta _ph_flags
    jmp @vertical
@not_right:
    cmp #PAD_LEFT
    bne @vertical
    lda _ph_flags
    ora #FACING_LEFT
    sta _ph_flags
@vertical:
    ldx #0
    lda tmp1
    and #PAD_UP
    beq @forward
    lda #AIM_UP
    rts
@forward:
    lda #AIM_FORWARD
    rts
; ---- Spend one fire event of Weapon tmp4, whose row is at ptr1 (R23.15, R23.29): one Item_Ammo of the selected Special_Item when it has a maximum, else one use of a
; Temporary_Weapon with a use limit (removed at 0). The Main_Weapon, a timed Temporary_Weapon and a Special_Item without Item_Ammo spend nothing. The caller has checked
; that the Item_Ammo is above 0.
spend:
    lda _wpn_sel
    beq @not_sel
    ldy #W_AMMO_MAX
    lda (ptr1),y
.ifdef MANA
    bne @own
    ldy #W_AMMO_START                               ; task 28.6 (R56.3): the cost of a spell of the Mana pool (the gate checked Mana >= cost, so no borrow); 0 = a Special_Item with infinite ammo
    lda _wpn_mana
    sec
    sbc (ptr1),y
    bcc @done                                       ; (not reached: the gate refused it)
    sta _wpn_mana
    rts
@own:
.else
    beq @done
.endif
    ldx _wpn_sel
    dec _wpn_ammo-1,x
    rts
@not_sel:
    lda tmp4
    cmp _weapon_table
    bcc @done                                       ; the Main_Weapon
    bit _wpn_tmp_val+1
    bmi @done                                       ; a time limit
    lda _wpn_tmp_val
    bne :+
    dec _wpn_tmp_val+1
:   dec _wpn_tmp_val
    lda _wpn_tmp_val
    ora _wpn_tmp_val+1
    bne @done
    lda #NONE                                       ; the last use is spent: the Main_Weapon is equipped again
    sta _wpn_tmp_type
@done:
    rts

; ---- unsigned int wpn_try_fire(unsigned char pad): the attack gate (see the top of the file). Low byte (A) a WF_* value, high byte (X) the Aim_Direction of a shot.
_wpn_try_fire:
    pha                                             ; the pad, for the aim
    lda _ph_state
    cmp #ST_CLIMBING
    beq @none_far
.ifdef SLIDE
    cmp #ST_SLIDING
    beq @none_far
.endif
    lda _wpn_swing_phase
    beq :+
@none_far:
    jmp @none
:   jsr equipped
    sta tmp4                                        ; id
    jsr row_ptr
    ldy #C_KIND
    lda (ptr1),y
    cmp #KIND_UTILITY
    bne :+
    pla
    lda #WF_UTILITY
    ldx #0
    rts
:   sta tmp3                                        ; kind
    ldx _wpn_sel
    beq @has_ammo
    ldy #W_AMMO_MAX
    lda (ptr1),y
.ifdef MANA
    bne @own_ammo
    ldy #W_AMMO_START                               ; task 28.6 (R56.3, R56.4): a spell of the Mana pool has no Item_Ammo of its own and its cost in byte 19 (0 for any other Special_Item: nothing to spend)
    lda (ptr1),y
    beq @has_ammo
    cmp _wpn_mana
    beq @has_ammo                                   ; cost = Mana: enough
    bcc @has_ammo                                   ; cost < Mana: enough
    bcs @warn                                       ; too little Mana: the refusal of R23.13 (always)
@own_ammo:
    lda _wpn_ammo-1,x
    bne @has_ammo
@warn:
.else
    beq @has_ammo
    lda _wpn_ammo-1,x
    bne @has_ammo
.endif
    lda #0                                          ; Ammo_Warning (R23.13, R23.14, R23.20)
    sta _wpn_sel
    lda #WARN_FRAMES
    sta _wpn_warn
.if .defined(HUD) .or .defined(ARENA)
    jsr _hud_warn_hook                              ; the --hud ROM and the arena only (task 13.1 parts E and H, R45.15): the Weapon_Meter flash starts or restarts
.endif
    SOUND_EVENT AEV_INSUFFICIENT_AMMO               ; R23.14: the Ammo_Warning sound
    pla
    lda #WF_WARNING
    ldx #0
    rts
@has_ammo:
    lda tmp3
    cmp #KIND_MELEE
    bne @ranged
    lda tmp4
    sta _wpn_fire_id
    ldy #C_STARTUP
    lda (ptr1),y
    beq @no_startup
    sta _wpn_swing_timer
    lda #SW_STARTUP
    bne @swing                                      ; always
@no_startup:
    ldy #C_ACTIVE
    lda (ptr1),y
    sta _wpn_swing_timer
    lda #SW_ACTIVE
@swing:
    sta _wpn_swing_phase
    lda _ph_flags
    ora #ATTACKING
    sta _ph_flags
    jsr spend
    SOUND_EVENT AEV_MELEE_SWING
    pla
    lda #WF_SWING
    ldx #0
    rts
@ranged:
    ldy #C_INTERVAL
    lda _wpn_since_shot
    cmp (ptr1),y
    bcc @none
    lda ptr1                                        ; proj_active (C code) may clobber the zero page scratch: keep the row and the id
    pha
    lda ptr1+1
    pha
    lda tmp4
    pha
    ldy #C_MAXPROJ
    lda (ptr1),y
    pha
    lda tmp4
    jsr _proj_active
    sta tmp1
    pla                                             ; the maximum
    cmp tmp1
    beq @full
    bcc @full
    tsx                                             ; a press whose whole pattern does not fit the 4 Player slots is refused like the maximum
    lda $0101,x                                     ; (the Weapon id is on top of the stack)
    jsr _proj_full
    bne @full
    pla
    sta tmp4
    sta _wpn_fire_id
    pla
    sta ptr1+1
    pla
    sta ptr1
    lda #0
    sta _wpn_since_shot
    jsr spend
.ifdef GAME_SOUNDS
    jsr gs_wfire                                    ; task 29.2 sounds (R46.13): the fire sound of the Weapon wpn_fire_id (the table holds the event weapon_fire for a Weapon without its own); X and Y are not needed after it
.else
    SOUND_EVENT AEV_WEAPON_FIRE
.endif
    pla
    jsr _wpn_aim
    tax
    lda #WF_SHOT
    rts
@full:
    pla
    pla
    pla
@none:
    pla
    lda #WF_NONE
    tax
    rts

; ---- void wpn_frame(void): one frame of the timers. The fire timer, the Ammo_Warning flash, the time of a timed Temporary_Weapon (removed at 0, R23.29, R23.30) and
; the Swing phases.
_wpn_frame:
.ifdef MANA
.if MANA_REGEN > 0
    lda _wpn_mana                                   ; task 28.6 (R56.5): 1 Mana every MANA_REGEN gameplay frames while below the maximum (wpn_frame runs only in a gameplay frame that is not paused: combat.s)
    cmp _wpn_mana_max
    bcs @mana_full
    inc _wpn_mana_t
    lda _wpn_mana_t
    cmp #MANA_REGEN
    bcc @mana_done
    inc _wpn_mana                                   ; (below the maximum here: never above it)
@mana_full:
    lda #0
    sta _wpn_mana_t
@mana_done:
.endif
.endif
    lda _wpn_since_shot
    cmp #255
    beq :+
    inc _wpn_since_shot
:   lda _wpn_warn
    beq :+
    dec _wpn_warn
:   bit _wpn_tmp_val+1
    bpl @swing                                      ; no time limit running
    lda _wpn_tmp_val
    bne :+
    dec _wpn_tmp_val+1
:   dec _wpn_tmp_val
    bne @swing
    lda _wpn_tmp_val+1
    cmp #$80
    bne @swing
    lda #0                                          ; the time is up (R23.29)
    sta _wpn_tmp_val+1
    lda #NONE
    sta _wpn_tmp_type
@swing:
    lda _wpn_swing_phase
    beq @done
    dec _wpn_swing_timer
    bne @done
    cmp #SW_STARTUP
    bne @not_startup
    lda _wpn_fire_id
    jsr row_ptr
    ldy #C_ACTIVE
    lda (ptr1),y
    sta _wpn_swing_timer
    lda #SW_ACTIVE
    sta _wpn_swing_phase
    rts
@not_startup:
    cmp #SW_ACTIVE
    bne @idle
    lda _wpn_fire_id
    jsr row_ptr
    ldy #C_RECOVERY
    lda (ptr1),y
    beq @idle
    sta _wpn_swing_timer
    lda #SW_RECOVERY
    sta _wpn_swing_phase
    rts
@idle:
    lda #SW_IDLE
    sta _wpn_swing_phase
    jmp clear_attacking
@done:
    rts

; ---- unsigned char wpn_seconds(void): the remaining time of a timed Temporary_Weapon in whole seconds, rounded up (R23.30); 0 for none or a use limit. At most 99 x 60
; frames, so the quotient is found by subtracting 600 (tens) and then 60 (ones).
_wpn_seconds:
    jsr _wpn_timed
    beq @zero
    lda _wpn_tmp_val
    clc
    adc #59
    sta ptr2
    lda _wpn_tmp_val+1
    and #$7F
    adc #0
    sta ptr2+1                                      ; frames + 59
    ldx #0
@tens:
    lda ptr2
    sec
    sbc #<600
    tay
    lda ptr2+1
    sbc #>600
    bcc @ones
    sta ptr2+1
    sty ptr2
    txa
    clc
    adc #10
    tax
    bne @tens                                       ; always
@ones:
    lda ptr2
    sec
    sbc #60
    sta ptr2
    lda ptr2+1
    sbc #0
    sta ptr2+1
    bcc @done
    inx
    bne @ones                                       ; always
@done:
    txa
    ldx #0
    rts
@zero:
    rts                                             ; A = X = 0

; ---- const unsigned char *wpn_row(unsigned char id): A/X = the table row of Weapon id.
_wpn_row:
    jsr row_ptr
    lda ptr1
    ldx ptr1+1
    rts
