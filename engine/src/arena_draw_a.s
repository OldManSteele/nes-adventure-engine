; The arena's assembler draws and status line (task 10.7 part D3, lever 1; task 10.8 part 4). Built only with -D ARENA, code bank 6 (the $8000 window, like arena_draw.c and spawn.s), no RAM of its own.
; Task 13.3 part F1: the Enemy stand-ins (enemy_draw) and the Player's stand-in box are gone; part F2: the Swing's tiles (swing_draw), the Grapple_Point rings (grapple_draw) and the pickups' draw are gone too:
; oam_build.s draws them. What stays here: the Swing's state and Melee_Hitbox (swing_draw, which leaves the box in ob_swing) and the status line.
.ifdef GAME
.export _swing_draw                  ; task 14.1 part B: the game ROM links the Swing's Melee_Hitbox only (code bank 9, with the OAM builder), not the status line
.else
.export _hud_send, _hud_state, _hud_hp, _hud_velocity, _hud_digits3, _pt_draw_hud, _swing_draw
.endif
.import _ob_swing
.import _ph_hbx, _ph_hby, _ph_hbw, _ph_hbh, _ph_flags, _ph_state, _ph_inv, _playtest_frames, incsp4
.importzp sp
.import popax, popa
.import _hud_line, _state_names, _hud_cfg, _hud_first, _hud_all, _hud_next, _hud_sent_state, _hud_sent_hp, _hud_sent_vy
.import _ph_paused, _ph_state, _ph_health, _ph_vy, _weapon_table
.import _temp_weapon_table, _wpn_swing_phase, _wpn_fire_id, _ph_x, _ph_y
.importzp _ppu_head, _ppu_tail
.import _ppu_buf
.import _enemy_state, _enemy_def, _enemy_xl, _enemy_xyhi, _enemy_yl, _enemy_flags, _enemy_row_lo, _enemy_row_hi, _enemy_pool_size, _rl_type, _rl_cam, _oam_buf, _rl_blob
.importzp ptr1, ptr2, ptr3, ptr4, tmp1, tmp2, tmp3, tmp4, sreg, regsave
ER_W         = 4
ER_OX        = 6
ER_OY        = 7
EF_LEFT      = $01
RL_VERTICAL  = 2
.if .defined(ARENA) .or .defined(GAME)
.ifdef GAME
.segment "BANK9"
.else
.segment "BANK6"
.endif
; (task 13.3 part F1: enemy_draw, the Enemy stand-ins of OAM entries 24 to 39, is gone: the OAM builder, oam_build.s, draws the Enemies from the enemy_table Sprite_Definitions.)
; unsigned char __fastcall__ swing_draw(unsigned char after) (task 10.8 part 4: the C function of arena_draw.c in one assembler routine; task 13.3 part F2: the Tiles are drawn by oam_build.s). After pickup_frame:
; while the Swing is in its active phase, and for as many frames again afterwards (`after`, the frames still to draw after the active phase, kept by tour_run and returned), the Melee_Hitbox is to be drawn.
; Not in the active phase: nothing (and 0 returned) when after is 0, a new Swing starts (SW_STARTUP) or the Player is dead; else after counts down unless paused. In the active
; phase after = the row's active frames. The box (the weapon row through row_ptr's rule, weapon.s: weapon_table + 1 + 20 id, or temp_weapon_table + 1 + 21 (id - count)): its center x is the
; Player_Hitbox's center plus the row's s8 x offset (facing right), or minus the offset and the width (facing left); y is the hitbox center plus the s8 y offset. All 16 bit, wrapping. The box minus the Camera (rl_cam
; along the Scroll_Axis) and its width and height are left in ob_swing (oam_build.s; the width is 0 when there is nothing to draw), which draws it with 8 by 8 Tiles as an entity of the Player projectiles and weapons.
; Zero page: tmp4 after; tmp1 w, tmp2 h; ptr1 the box x minus the Camera x, ptr2 its y minus the Camera y (16 bit); ptr4 the sign extension; sreg the s8 y offset, sreg+1 the s8 x offset.
AD_SW_STARTUP = 1
AD_SW_ACTIVE  = 2
AD_PH_DEAD    = 6                                   ; physics.h PH_ST_DEAD
AD_FACING_LEFT = $02                                ; physics.h PH_FACING_LEFT
AD_ROW_W      = 8                                   ; weapon row: Melee_Hitbox width, height, s8 x and y offsets, active frames (weapons.py)
AD_ROW_ACTIVE = 13
; arow: ptr1 = the table row of Weapon id A (weapon.s row_ptr). Clobbers A, Y, tmp1, tmp2.
arow:
    cmp _weapon_table
    bcs @temp
    jsr amul20
    lda ptr1
    clc
    adc #<(_weapon_table + 1)
    sta ptr1
    lda ptr1+1
    adc #>(_weapon_table + 1)
    sta ptr1+1
    rts
@temp:
    sbc _weapon_table                               ; C set
    sta tmp2
    jsr amul20
    lda ptr1
    clc
    adc tmp2
    sta ptr1
    bcc :+
    inc ptr1+1
:   lda ptr1                                        ; 21 n
    clc
    adc #<(_temp_weapon_table + 1)
    sta ptr1
    lda ptr1+1
    adc #>(_temp_weapon_table + 1)
    sta ptr1+1
    rts
; amul20: ptr1 = 20 A (16 bit). Clobbers A, Y, tmp1.
amul20:
    ldy #0
    sty ptr1+1
    asl a
    rol ptr1+1
    asl a
    rol ptr1+1                                      ; 4 n
    sta ptr1
    ldy ptr1+1
    sty tmp1
    asl a
    rol ptr1+1
    asl a
    rol ptr1+1                                      ; 16 n
    clc
    adc ptr1
    sta ptr1
    lda ptr1+1
    adc tmp1
    sta ptr1+1
    rts
sw_none:
    lda #0
    sta _ob_swing + 4                               ; no Swing to draw
    tax
    rts
_swing_draw:
    sta tmp4
    lda _wpn_swing_phase
    cmp #AD_SW_ACTIVE
    beq @row
    ldx tmp4
    beq sw_none                                     ; nothing to draw (the common case, kept short)
    cmp #AD_SW_STARTUP
    beq sw_none                                     ; a new Swing starts
    lda _ph_state
    cmp #AD_PH_DEAD
    beq sw_none
    lda _ph_paused
    bne @row                                        ; a pause holds the frame count
    dec tmp4
@row:
    lda _wpn_fire_id
    jsr arow
    lda _wpn_swing_phase
    cmp #AD_SW_ACTIVE
    bne :+
    ldy #AD_ROW_ACTIVE
    lda (ptr1),y
    sta tmp4                                        ; drawn as many frames again after the active phase
:   ldy #AD_ROW_W
    lda (ptr1),y
    sta tmp1
    iny
    lda (ptr1),y
    sta tmp2
    iny
    lda (ptr1),y
    sta sreg+1                                      ; s8 x offset
    iny
    lda (ptr1),y
    sta sreg                                        ; s8 y offset
    lda _ph_hbw                                     ; x: the Player_Position + ph_hbx + ph_hbw / 2
    lsr a
    clc
    adc _ph_hbx
    sta ptr1
    lda #0
    rol a
    sta ptr1+1
    lda ptr1
    clc
    adc _ph_x+1
    sta ptr1
    lda ptr1+1
    adc _ph_x+2
    sta ptr1+1
    lda sreg+1                                      ; X = the sign extension of the x offset
    asl a
    ldx #0
    bcc :+
    dex
:   lda _ph_flags
    and #AD_FACING_LEFT
    beq @right
    lda ptr1                                        ; facing left: - offset - w
    sec
    sbc sreg+1
    sta ptr1
    stx ptr4
    lda ptr1+1
    sbc ptr4
    sta ptr1+1
    lda ptr1
    sec
    sbc tmp1
    sta ptr1
    bcs @xdone
    dec ptr1+1
    jmp @xdone
@right:
    lda ptr1
    clc
    adc sreg+1
    sta ptr1
    txa
    adc ptr1+1
    sta ptr1+1
@xdone:
    lda _ph_hbh                                     ; y: the Player_Position + ph_hby + ph_hbh / 2 + the y offset
    lsr a
    clc
    adc _ph_hby
    sta ptr2
    lda #0
    rol a
    sta ptr2+1
    lda ptr2
    clc
    adc _ph_y+1
    sta ptr2
    lda ptr2+1
    adc _ph_y+2
    sta ptr2+1
    lda sreg
    asl a
    ldx #0
    bcc :+
    dex
:   lda sreg
    clc
    adc ptr2
    sta ptr2
    txa
    adc ptr2+1
    sta ptr2+1
    lda _rl_type                                    ; minus the Camera along the Scroll_Axis
    cmp #RL_VERTICAL
    beq @vert
    lda ptr1
    sec
    sbc _rl_cam
    sta ptr1
    lda ptr1+1
    sbc _rl_cam+1
    sta ptr1+1
    jmp @tile
@vert:
    lda ptr2
    sec
    sbc _rl_cam
    sta ptr2
    lda ptr2+1
    sbc _rl_cam+1
    sta ptr2+1
@tile:
    lda ptr1
    sta _ob_swing
    lda ptr1+1
    sta _ob_swing+1
    lda ptr2
    sta _ob_swing+2
    lda ptr2+1
    sta _ob_swing+3
    lda tmp1
    sta _ob_swing+4
    lda tmp2
    sta _ob_swing+5
    lda tmp4
    ldx #0
    rts
; (task 13.3 part F1: the Player's stand-in box, box_oam, box_style_oam and pt_draw_box_at, is gone: the OAM builder draws the Player from its sprite_table entry.)
; (task 13.3 part F2: grapple_draw, the Grapple_Point rings of OAM entries 48 to 55, is gone: oam_build.s draws them from the Room blob as effects.)
.ifndef GAME
; ---- The status line (playtest.c, ARENA only; task 10.8 part 4: the C versions cost 3,000 to 6,500 cycles on a pass that queues a field). The text is the same, byte for byte.
HUD_LINE_ADDR = $2042                               ; PPU address of hud_line[0] (playtest.c)
HUD_HP_AT     = 8                                   ; offsets in hud_line (playtest.c ARENA layout)
HUD_V_AT      = 13
HUD_FONT_0    = 16
HUD_U         = 'U' - 32                            ; the font Tile of a character is its ASCII code minus 32
HUD_D         = 'D' - 32
; unsigned char __fastcall__ hud_send(unsigned char off, unsigned char len): ppu_queue(HUD_LINE_ADDR + off, hud_line + off, len) for 1 <= len <= 32 and off <= 26 (so the address low byte does not carry); 1 when
; queued, 0 when the buffer has no room (the same test as ppu_queue: len + 3 free bytes behind one that stays empty). The ring is 128 bytes (frame.h PPU_BUF_SIZE), so `inx; bpl` wraps the index.
.assert 128 = $80, error
_hud_send:
    sta tmp1                                        ; len
    jsr popa
    sta tmp2                                        ; off
; hud_sendt: the same with tmp1 = len and tmp2 = off (the callers in this file); Z is set when nothing was queued.
hud_sendt:
    lda _ppu_head
    clc
    sbc _ppu_tail                                   ; head - tail - 1
    and #$7F
    sec
    sbc #3
    bcc @full
    cmp tmp1
    bcc @full                                       ; free - 3 < len
    ldx _ppu_tail
    lda tmp1
    sta _ppu_buf,x
    inx
    bpl :+
    ldx #0
:   lda #>HUD_LINE_ADDR
    sta _ppu_buf,x
    inx
    bpl :+
    ldx #0
:   lda tmp2
    clc
    adc #<HUD_LINE_ADDR
    sta _ppu_buf,x
    inx
    bpl :+
    ldx #0
:   ldy tmp2
@byte:
    lda _hud_line,y
    sta _ppu_buf,x
    inx
    bpl :+
    ldx #0
:   iny
    dec tmp1
    bne @byte
    stx _ppu_tail                                   ; publish the whole entry with one byte store
    ldx #0
    lda #1
    rts
@full:
    lda #0
    tax
    rts
; hud_digits3: A = v (0 to 255) -> X = Tile of the hundreds, Y = of the tens, A = of the units. Clobbers tmp3.
_hud_digits3:
    ldx #HUD_FONT_0
:   cmp #100
    bcc :+
    sbc #100                                        ; C set
    inx
    bne :-
:   ldy #HUD_FONT_0
:   cmp #10
    bcc :+
    sbc #10
    iny
    bne :-
:   clc
    adc #HUD_FONT_0
    rts
; void __fastcall__ hud_hp(unsigned char v): the three digits of v at hud_line + HUD_HP_AT.
_hud_hp:
    jsr _hud_digits3
    sta _hud_line + HUD_HP_AT + 2
    sty _hud_line + HUD_HP_AT + 1
    stx _hud_line + HUD_HP_AT
    rts
; void __fastcall__ hud_state(unsigned char st): the 6 Tiles of state_names[st] at hud_line + 0.
_hud_state:
    asl
    sta tmp1                                        ; 2 st
    asl
    clc
    adc tmp1                                        ; 6 st
    tax
    lda _state_names,x
    sta _hud_line
    lda _state_names+1,x
    sta _hud_line+1
    lda _state_names+2,x
    sta _hud_line+2
    lda _state_names+3,x
    sta _hud_line+3
    lda _state_names+4,x
    sta _hud_line+4
    lda _state_names+5,x
    sta _hud_line+5
    rts
; void __fastcall__ hud_velocity(int vy): the sign Tile (U, D or the space) and two digits of tenths of a pixel a frame at hud_line + HUD_V_AT: a = |vy|, tenths = ((a * 8 + a * 2) mod 65536) >> 8 (as the C
; version), at most 99.
_hud_velocity:
    sta ptr1                                        ; lo
    stx ptr1+1                                      ; hi
    txa
    bmi @neg
    ora ptr1
    beq @zero
    lda #HUD_D
    bne @sign
@zero:
    lda #0
    beq @sign
@neg:
    sec
    lda #0
    sbc ptr1
    sta ptr1
    lda #0
    sbc ptr1+1
    sta ptr1+1
    lda #HUD_U
@sign:
    sta _hud_line + HUD_V_AT
    lda ptr1                                        ; ptr2 = a * 2, ptr3 = a * 8
    asl
    sta ptr2
    lda ptr1+1
    rol
    sta ptr2+1
    lda ptr2
    asl
    sta ptr3
    lda ptr2+1
    rol
    sta ptr3+1
    asl ptr3
    rol ptr3+1
    lda ptr2
    clc
    adc ptr3
    lda ptr2+1
    adc ptr3+1                                      ; the high byte of the sum (16 bit wrap as in C)
    cmp #100
    bcc :+
    lda #99
:   jsr _hud_digits3
    sta _hud_line + HUD_V_AT + 2
    sty _hud_line + HUD_V_AT + 1
    rts
; The status line's look of every frame (playtest.c, ARENA): pt_draw_hud, the fields and the weapon field, in assembler (task 10.8 part 4). The rules are the C ones that they replace:
; the first full line (hud_all above 0) is hud_first in C (three frames after a start); then, when playtest_frames & 3 is not 0 and the state, the Health and the velocity are the ones that were
; sent, nothing; else up to 5 fields from hud_next round robin (0 the state name, 1 the Health, 2 and 3 nothing, 4 the velocity) until one is queued. The weapon field is gone since task 13.1 part H:
; the Weapon_Meter of hud_a.s (hud_update, called by tour.c after this routine) draws the weapon state at the right of the line.
; hud_cfg (playtest.c): PH_ST_COUNT.
; hud_st: A = the state shown (PH_ST_COUNT, the PAUSE name, while paused).
hud_st:
    lda _ph_paused
    beq :+
    lda _hud_cfg
    rts
:   lda _ph_state
    rts
_pt_draw_hud:
    lda _hud_all
    beq @run
    jsr hud_st
    jmp _hud_first
@run:
    lda _playtest_frames
    and #3
    beq @look
    jsr hud_st
    cmp _hud_sent_state
    bne @look
    lda _ph_health
    cmp _hud_sent_hp
    bne @look
    lda _ph_vy
    cmp _hud_sent_vy
    bne @look
    lda _ph_vy+1
    cmp _hud_sent_vy+1
    bne @look
    rts
@look:
    ldy #5                                          ; at most 5 fields, the count on the stack (the fields clobber the zero page scratch)
@loop:
    tya
    pha
    ldx _hud_next
    jsr hud_field
    tay                                             ; 1 when queued
    ldx _hud_next
    inx
    cpx #5
    bcc :+
    ldx #0
:   stx _hud_next
    pla
    cpy #0
    bne @ret
    tay
    dey
    bne @loop
@ret:
    rts
; hud_field: field X; A = 1 when an entry was queued, else 0.
hud_field:
    txa
    bne @f1
    jsr hud_st
    cmp _hud_sent_state
    beq @zero
    pha
    jsr _hud_state
    lda #6
    sta tmp1
    lda #0
    sta tmp2
    jsr hud_sendt
    tay
    pla
    cpy #0
    beq @zero
    sta _hud_sent_state
    lda #1
    rts
@zero:
    lda #0
    rts
@f1:
    dex
    bne @f2
    lda _ph_health
    cmp _hud_sent_hp
    beq @zero
    jsr _hud_hp
    lda #3
    sta tmp1
    lda #HUD_HP_AT
    sta tmp2
    jsr hud_sendt
    beq @zero
    lda _ph_health
    sta _hud_sent_hp
    lda #1
    rts
@f2:
    dex
    bne @f3
    beq @zero                                       ; field 2 was the weapon field (task 13.1 part H: the Weapon_Meter replaced it)
@f3:
    dex
    beq @zero
    lda _ph_vy                                      ; field 4
    ldx _ph_vy+1
    cmp _hud_sent_vy
    bne :+
    cpx _hud_sent_vy+1
    beq @zero
:   jsr _hud_velocity
    lda #3
    sta tmp1
    lda #HUD_V_AT
    sta tmp2
    jsr hud_sendt
    beq @zero
    lda _ph_vy
    sta _hud_sent_vy
    lda _ph_vy+1
    sta _hud_sent_vy+1
    lda #1
    rts
.endif
.endif
